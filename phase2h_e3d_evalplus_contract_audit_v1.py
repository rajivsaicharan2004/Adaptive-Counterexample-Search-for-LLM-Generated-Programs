#!/usr/bin/env python3
"""Phase 2H-E3D offline EvalPlus MBPP+ compatibility/provenance audit.

This program does NOT import the evalplus package, load or execute candidate code,
invoke evaluators/oracles, run Docker, download assets, or authorize execution.
Only reads pinned local snapshot data, installed package source text and an optional
explicitly supplied official-dataset JSONL(.gz) file.
"""
from __future__ import annotations
import argparse
import ast
import gzip
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path
import re

import phase2h_e2_unified_v1 as V1
import phase2h_e3c_mbpp_evalplus_export_v1 as E3C
import phase2h_e3b_offline_bridge_v1_1 as E3B

ROOT = Path(__file__).resolve().parent
RUNNER = 'phase2h_e3d_evalplus_contract_audit_v1.py'
WORK = ROOT / 'results/phase2h/e3d_evalplus_contract_audit_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3d_evalplus_contract_audit_v1'
KIND = 'PHASE2H_E3D_EVALPLUS_CONTRACT_AUDIT_SNAPSHOT_V1'
E3C_SNAPSHOT_SHA = '60467182178b059afa31dbceb1eb133120081a40acba5968eae26433f8fe2b0b'
EXPECTED_VERSION = 'v0.2.0'
OFFICIAL_TASK_COUNT = 378
MAX_DATA_BYTES = 45_000_000
MAX_SOURCE_BYTES = 600_000


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_audit(files: dict[str, bytes], version: str) -> dict:
    """AST/text structural checks only, never import or execute installed evaluator."""
    result = {'evalplus_distribution_version': version,
              'source_sha256': {k:sha(v) for k,v in sorted(files.items())},
              'source_files_available': sorted(files),
              'parsed_python_files': [],
              'dataset_default_version_literal': None,
              'selected_subset_direct_cli_supported': 'NOT_ESTABLISHED',
              'checks': {}}
    trees = {}
    for name, content in files.items():
        try:
            src = content.decode('utf-8')
            trees[name] = ast.parse(src, filename=name)
            result['parsed_python_files'].append(name)
        except (UnicodeError, SyntaxError):
            result['checks'][name+'_parse'] = False
    data_tree = trees.get('evalplus/data/mbpp.py')
    if data_tree:
        for stmt in data_tree.body:
            if isinstance(stmt, ast.Assign):
                if any(isinstance(t, ast.Name) and t.id == 'MBPP_PLUS_VERSION' for t in stmt.targets):
                    if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                        result['dataset_default_version_literal'] = stmt.value.value
    evaluate_tree = trees.get('evalplus/evaluate.py')
    if evaluate_tree:
        funcs={node.name for node in ast.walk(evaluate_tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        names={node.id for node in ast.walk(evaluate_tree) if isinstance(node,ast.Name)}
        result['checks']['evaluate_function_found'] = 'evaluate' in funcs
        result['checks']['get_groundtruth_found'] = 'get_groundtruth' in funcs
        result['checks']['official_task_coverage_assert_present'] = any(
            isinstance(node,ast.Assert) and
            any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id == 'len'
                for n in ast.walk(node.test)) and
            any(isinstance(n,ast.Name) and n.id == 'problems' for n in ast.walk(node.test))
            for node in ast.walk(evaluate_tree))
        result['checks']['dataset_selector_present'] = 'get_mbpp_plus' in names
        result['checks']['evaluation_worker_present'] = 'untrusted_check' in names
        if result['checks']['official_task_coverage_assert_present']:
            result['selected_subset_direct_cli_supported'] = 'BLOCKED_BY_FULL_TASK_COVERAGE_ASSERT'
    if data_tree:
        funcs={node.name for node in ast.walk(data_tree) if isinstance(node,ast.FunctionDef)}
        result['checks']['get_mbpp_plus_found'] = 'get_mbpp_plus' in funcs
    result['checks']['default_version_matches_frozen_release'] = result['dataset_default_version_literal'] == EXPECTED_VERSION
    return result


def installed_source():
    """Read installed module text without importing evalplus or triggering data downloads."""
    try:
        distribution = importlib.metadata.distribution('evalplus')
    except importlib.metadata.PackageNotFoundError:
        return {}, 'NOT_INSTALLED'
    version=distribution.version
    content={}
    for rel in ('evalplus/evaluate.py','evalplus/data/mbpp.py','evalplus/eval/_special_oracle.py'):
        try:
            p=Path(distribution.locate_file(rel))
            if p.is_file() and not p.is_symlink() and p.stat().st_size <= MAX_SOURCE_BYTES:
                content[rel]=p.read_bytes()
        except (OSError,ValueError):
            pass
    return content,version


def inspect_official_jsonl(path: Path, expected_sha: str | None, selected: dict[str, dict]) -> dict:
    """Parse a local supplied JSONL(.gz) corpus as DATA, never execute values."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_DATA_BYTES:
        raise ValueError('Dataset path missing, symlinked or oversized')
    raw=path.read_bytes()
    actual_sha=sha(raw)
    if expected_sha is not None and actual_sha != expected_sha.lower():
        raise ValueError('Explicit official dataset SHA-256 mismatch')
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            data=f.read(MAX_DATA_BYTES+1)
    else:
        data=raw
    if len(data)>MAX_DATA_BYTES:
        raise ValueError('Decompressed dataset too large')
    count=0
    seen=set()
    rows={}
    for line in data.splitlines():
        if not line.strip():
            continue
        count+=1
        if count>1500 or len(line)>300_000:
            raise ValueError('Dataset row count or line size out of bounds')
        record=json.loads(line)
        if not isinstance(record,dict) or not isinstance(record.get('task_id'),str):
            raise ValueError('Dataset row missing task ID')
        tid=record['task_id']
        if tid in seen:
            raise ValueError('Duplicate original benchmark task ID')
        seen.add(tid)
        if tid in selected:
            if any(not isinstance(record.get(k),list) for k in ('base_input','plus_input')):
                raise ValueError('Selected official dataset row lacks original inputs')
            prompt=record.get('prompt')
            entry=record.get('entry_point')
            rows[tid]={'task_id':tid,'prompt_sha256_matches_frozen':isinstance(prompt,str) and sha(prompt.encode())==selected[tid]['task_prompt_sha256'],
                      'entry_point_matches_frozen':entry==selected[tid]['entry_point'],
                      'raw_base_input_count':len(record['base_input']),
                      'raw_plus_input_count':len(record['plus_input']),
                      'frozen_export_plus_case_count':selected[tid]['plus_case_count'],
                      'has_nonempty_original_test_inputs':bool(record['base_input'] or record['plus_input']),
                      'original_input_decoding_or_compatibility_verified':False}
    missing=sorted(set(selected)-set(rows))
    mismatches=sorted(tid for tid,row in rows.items() if not(row['prompt_sha256_matches_frozen'] and row['entry_point_matches_frozen']))
    return {'file_sha256':actual_sha,'explicit_expected_hash_matched':expected_sha is not None,
            'release_provenance_independently_verified':False, # matching user-entered digest alone is not independent proof
            'file_name':path.name,'raw_record_count':count,
            'selected_task_count':len(selected),'matched_task_count':len(rows),'missing_selected_task_ids':missing,
            'prompt_or_entry_point_mismatches':mismatches,
            'task_input_comparison': [rows[k] for k in sorted(rows)],
            'official_original_data_was_executed':False}


def build_report(exported: dict[str,bytes], bridge: dict[str,bytes], source: dict[str,bytes], version: str,
                 dataset_report: dict | None=None) -> dict:
    plan=json.loads(exported['plan_v1.json'])
    provenance=json.loads(exported['mbpp_sample_provenance_v1.json'])
    cross=json.loads(bridge['benchmark_test_contract_crosswalk_v1_1.json'])
    tasks=cross['benchmarks']['mbpp_plus']
    if (plan.get('samples')!=39 or plan.get('selected_mbpp_tasks')!=20 or len(provenance)!=39 or len(tasks)!=20):
        raise ValueError('Frozen exported candidate inventory changed')
    if len({row['task_id'] for row in tasks})!=20:
        raise ValueError('Task crosswalk duplicate')
    if sum(x['zero_case_in_frozen_json_export'] for x in provenance) < 1:
        raise ValueError('Expected zero-export-case evidence absent')
    audit=source_audit(source,version)
    blocked=['CANDIDATE_EXECUTION_NOT_AUTHORIZED','OFFICIAL_GROUND_TRUTH_CANARY_NOT_RUN',
             'RESTRICTED_DOCKER_RUNTIME_NOT_PINNED_OR_APPROVED',
             'OFFICIAL_COMPARATOR_BEHAVIOR_NOT_CANARY_VERIFIED',
             'SELECTED_20_OF_FULL_BENCHMARK_REQUIRES_VALIDATED_SUBSET_ADAPTER']
    if not audit['checks'].get('default_version_matches_frozen_release'):
        blocked.append('INSTALLED_EVALPLUS_DEFAULT_MBPP_VERSION_UNVERIFIED')
    if dataset_report is None:
        blocked.append('OFFICIAL_MBPP_V0_2_0_ORIGINAL_DATASET_FILE_NOT_PROVIDED')
    else:
        if dataset_report['missing_selected_task_ids'] or dataset_report['prompt_or_entry_point_mismatches']:
            blocked.append('OFFICIAL_DATASET_TASK_IDENTITY_MISMATCH')
        if dataset_report['raw_record_count'] != OFFICIAL_TASK_COUNT:
            blocked.append('OFFICIAL_DATASET_FULL_378_TASK_INVENTORY_NOT_ESTABLISHED')
        if not dataset_report['explicit_expected_hash_matched']:
            blocked.append('OFFICIAL_DATASET_HASH_NOT_EXTERNALLY_PINNED')
        blocked.append('OFFICIAL_DATASET_RELEASE_PROVENANCE_NOT_INDEPENDENTLY_VERIFIED')
    return {'record_type':'PHASE2H_E3D_EVALPLUS_OFFLINE_CONTRACT_AUDIT_V1',
            'frozen_e3c_snapshot_sha256':E3C_SNAPSHOT_SHA,'frozen_e3c_sample_plan_sha256':sha(exported['plan_v1.json']),
            'frozen_e3c_sample_sha256':sha(exported['mbpp_evalplus_samples_v1.jsonl']),
            'official_dataset_required':'MbppPlus-v0.2.0',
            'official_dataset_expected_task_count':OFFICIAL_TASK_COUNT,
            'selected_development_tasks':20,'candidate_sample_rows':39,
            'installed_evaluator_source_audit':audit,
            'supplied_official_dataset_audit':dataset_report,
            'direct_full_benchmark_cli_run_on_39_samples_authorized':False,
            'selected_subset_adapter_authorized':False,
            'semantic_tests_performed':0,'semantic_fault_yield':None,
            'execution_blockers':blocked,
            'no_candidate_or_reference_or_oracle_or_model_or_docker_or_network_execution':True}


def evidence(dataset_path=None,expected_sha=None):
    e3c=E3C.verify()
    manifest=V1.verify_snapshot(E3C.SNAPSHOT,E3C.KIND,sha(e3c['plan_v1.json']))
    if manifest!=E3C_SNAPSHOT_SHA:
        raise ValueError('Actual E3C snapshot SHA-256 mismatch')
    bridge=E3B.verify()
    files,version=installed_source()
    dataset=None
    if dataset_path:
        cross=json.loads(bridge['benchmark_test_contract_crosswalk_v1_1.json'])
        case_rows=json.loads(bridge['mbpp_selected_plus_input_bridge_v1_1.json'])['cases']
        cases={x['task_id']:x for x in case_rows}
        selected={x['task_id']: {**x,**{'entry_point':cases[x['task_id']]['entry_point'],'plus_case_count':cases[x['task_id']]['plus_case_count']}}
                  for x in cross['benchmarks']['mbpp_plus']}
        dataset=inspect_official_jsonl(Path(dataset_path),expected_sha,selected)
    return build_report(e3c,bridge,files,version,dataset)


def data_bytes(report):
    return V1.canonical(report)


def print_summary(report):
    a=report['installed_evaluator_source_audit']
    print('PHASE 2H-E3D READ-ONLY EVALPLUS CONTRACT AUDIT: PASS')
    print('E3C snapshot SHA256:',report['frozen_e3c_snapshot_sha256'])
    print('EvalPlus installed distribution:',a['evalplus_distribution_version'])
    print('EvalPlus source default MBPP+ release:',a['dataset_default_version_literal'])
    print('Direct full-benchmark CLI support for 20 selected tasks:',a['selected_subset_direct_cli_supported'])
    if report['supplied_official_dataset_audit']:
        d=report['supplied_official_dataset_audit']
        print('Supplied original dataset SHA256:',d['file_sha256'])
        print('Original dataset rows:',d['raw_record_count'],'(expected 378)')
        print('Selected original tasks matched:',d['matched_task_count'],'/',d['selected_task_count'])
        print('Missing selected:',d['missing_selected_task_ids'])
        print('Prompt/entry mismatches:',d['prompt_or_entry_point_mismatches'])
        print('Previously zero-export tasks original test counts:',
              [(x['task_id'], x['raw_base_input_count'],x['raw_plus_input_count'])
               for x in d['task_input_comparison'] if x['task_id'] in ('Mbpp/106','Mbpp/409','Mbpp/720')])
    else:
        print('Official original dataset file: NOT SUPPLIED (no automatic downloads)')
    print('Execution blockers:',len(report['execution_blockers']))
    for x in report['execution_blockers']:
        print('  BLOCKED:',x)
    print('NO candidate/reference execution; NO semantic scores; NO Gemini/network/Docker calls.')


def preflight(args):
    report=evidence(args.dataset_file,args.expected_dataset_sha256)
    print_summary(report)
    print('Report SHA256:',sha(data_bytes(report)))


def setup_all(args):
    if not args.dataset_file or not args.expected_dataset_sha256:
        raise ValueError('WRITE-ONCE FREEZE BLOCKED: supply local original data and an independently sourced expected SHA256')
    report=evidence(args.dataset_file,args.expected_dataset_sha256)
    print_summary(report)
    data=report['supplied_official_dataset_audit']
    check=report['installed_evaluator_source_audit']['checks']
    if (data is None or data['raw_record_count']!=OFFICIAL_TASK_COUNT or data['matched_task_count']!=20 or
        data['missing_selected_task_ids'] or data['prompt_or_entry_point_mismatches'] or
        not data['explicit_expected_hash_matched'] or
        not check.get('default_version_matches_frozen_release') or
        not check.get('evaluate_function_found') or
        not check.get('official_task_coverage_assert_present')):
        raise ValueError('WRITE-ONCE FREEZE BLOCKED: source, original dataset, or selected-task identity unverified')
    V1.new_dir(WORK)
    V1.write_once(WORK/'readiness_report_v1.json',data_bytes(report))
    # Record the script and report verbatim in external write-once local evidence.
    V1.snapshot(SNAPSHOT,KIND,sha(data_bytes(report)),
                {RUNNER:V1.safe_read(ROOT,RUNNER),
                 'results/phase2h/e3d_evalplus_contract_audit_v1/readiness_report_v1.json':data_bytes(report)})
    print('PHASE 2H-E3D OFFLINE AUDIT SNAPSHOT: VERIFIED; EXECUTION BLOCKED')


def review(args):
    report=evidence(args.dataset_file,args.expected_dataset_sha256)
    original=V1.safe_read(WORK,'readiness_report_v1.json')
    if original!=data_bytes(report):
        raise ValueError('E3D report differs from frozen local installed source/dataset; do not overwrite')
    digest=V1.verify_snapshot(SNAPSHOT,KIND,sha(original))
    print_summary(report)
    print('PHASE 2H-E3D OFFLINE AUDIT SNAPSHOT: VERIFIED')
    print('Snapshot SHA256:',digest)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    g=parser.add_mutually_exclusive_group(required=True)
    for flag in ('preflight','setup-all','review'):
        g.add_argument('--'+flag,action='store_true')
    parser.add_argument('--dataset-file',type=Path,help='Optional locally supplied ORIGINAL official MBPP+ JSONL(.gz); never fetched')
    parser.add_argument('--expected-dataset-sha256',help='Optional independently established original-file SHA256, requires --dataset-file')
    args=parser.parse_args()
    if args.expected_dataset_sha256:
        if not args.dataset_file or not re.fullmatch(r'[0-9a-fA-F]{64}',args.expected_dataset_sha256):
            parser.error('Expected SHA256 must be 64 hex characters and requires --dataset-file')
    if args.preflight: preflight(args)
    elif args.setup_all: setup_all(args)
    elif args.review: review(args)

if __name__=='__main__':
    main()
