#!/usr/bin/env python3
"""Phase 2H-E3E: offline, fail-closed selected-task EvalPlus canary gate.

This is NOT an evaluator. It never imports EvalPlus, executes generated or
canonical code, calls an oracle, launches Docker, or accesses the network.
It produces hash-only task linkage and a separately approved canary protocol.
"""
from __future__ import annotations
import argparse
from collections import Counter
import ast
import gzip
import hashlib
import io
import json
from pathlib import Path
import re

import phase2h_e2_unified_v1 as V1
import phase2h_e3b_offline_bridge_v1_1 as E3B
import phase2h_e3c_mbpp_evalplus_export_v1 as E3C
import phase2h_e3d_evalplus_contract_audit_v1 as E3D

ROOT = Path(__file__).resolve().parent
RUNNER = 'phase2h_e3e_mbpp_subset_canary_gate_v1.py'
WORK = ROOT / 'results/phase2h/e3e_mbpp_subset_canary_gate_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3e_mbpp_subset_canary_gate_v1'
KIND = 'PHASE2H_E3E_MBPP_SUBSET_CANARY_GATE_SNAPSHOT_V1'
EXPECTED_E3D_SNAPSHOT = '746ab25059db8a3e93394f7b365705e288acbeb5044fb91be57d8c7f6f1aa04b'
EXPECTED_DATASET_SHA = 'af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63'
EXPECTED_E3C_SNAPSHOT = E3D.E3C_SNAPSHOT_SHA
MAX_DECOMPRESSED = E3D.MAX_DATA_BYTES


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pinned_dataset_records(path: Path, expected_sha: str) -> dict[str, dict]:
    """Only JSON decode. No object eval/pickle/exec or inferred expected outputs."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > E3D.MAX_DATA_BYTES:
        raise ValueError('Dataset file unavailable, symlinked, or too large')
    raw = path.read_bytes()
    if digest(raw) != expected_sha:
        raise ValueError('Original compressed MBPP+ file SHA-256 mismatch')
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            plaintext = f.read(MAX_DECOMPRESSED + 1)
    else:
        plaintext = raw
    if len(plaintext) > MAX_DECOMPRESSED:
        raise ValueError('Original dataset expands beyond size limit')
    rows = {}
    for line in plaintext.splitlines():
        if not line.strip():
            continue
        if len(line) > 300000:
            raise ValueError('Oversized original dataset record')
        obj = json.loads(line)
        if not isinstance(obj,dict) or not isinstance(obj.get('task_id'),str):
            raise ValueError('Invalid original dataset record')
        if obj['task_id'] in rows:
            raise ValueError('Repeated task ID in original dataset')
        rows[obj['task_id']] = obj
    if len(rows) != 378:
        raise ValueError('Full original dataset must have exactly 378 tasks')
    return rows


def official_contract_ast(files: dict[str,bytes]) -> dict:
    """Conservative static check; never loads modules or executes Python strings."""
    required = ('evalplus/evaluate.py', 'evalplus/data/mbpp.py', 'evalplus/eval/_special_oracle.py')
    if any(p not in files for p in required):
        raise ValueError('Official evaluator source text incomplete')
    trees = {p:ast.parse(files[p].decode('utf-8'), filename=p) for p in required}
    def function(tree, name):
        matches = [x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name == name]
        if len(matches) != 1:
            raise ValueError('Missing or duplicated official evaluator function: '+name)
        return matches[0]
    ev = trees['evalplus/evaluate.py']
    cc = function(ev, 'check_correctness')
    gt = function(ev, 'get_groundtruth')
    evaluate = function(ev, 'evaluate')
    mbpp = trees['evalplus/data/mbpp.py']
    function(mbpp,'get_mbpp_plus')
    call_names = lambda fn: {n.func.id for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
    if 'untrusted_check' not in call_names(cc) or 'trusted_exec' not in call_names(gt):
        raise ValueError('Official EvalPlus checking/reference interfaces changed')
    if not any(isinstance(n,ast.Assert) and any(isinstance(s,ast.Name) and s.id == 'completion_id' for s in ast.walk(n)) for n in ast.walk(evaluate)):
        raise ValueError('Official full-dataset task coverage guard changed')
    special_names = sorted({n.id for n in ast.walk(trees['evalplus/eval/_special_oracle.py']) if isinstance(n,ast.Name) and n.id.startswith('MBPP_')})
    return {
      'source_sha256': {p:digest(files[p]) for p in required},
      'selected_subset_direct_cli_permitted':False,
      'official_check_function':'check_correctness',
      'official_reference_function':'get_groundtruth',
      'required_untrusted_check_call_present':True,
      'official_reference_uses_trusted_exec':True,
      'full_dataset_assertion_present':True,
      'special_oracle_symbols_observed':special_names,
      'dynamic_comparator_semantics_verified':False,
      'original_input_deserialization_verified':False,
    }


def build_plan(dataset: dict[str,dict], cross: dict, samples: list, provenance: list,
               source: dict[str,bytes], e3d_report:dict) -> dict[str,bytes]:
    """Pure hash-only manifest. No canonical solutions/input values in outputs."""
    if e3d_report.get('record_type') != 'PHASE2H_E3D_EVALPLUS_OFFLINE_CONTRACT_AUDIT_V1':
        raise ValueError('Frozen E3D report type mismatch')
    dr=e3d_report['supplied_official_dataset_audit']
    if (dr is None or dr['file_sha256']!=EXPECTED_DATASET_SHA or dr['raw_record_count']!=378 or
        dr['matched_task_count']!=20 or dr['missing_selected_task_ids'] or dr['prompt_or_entry_point_mismatches']):
        raise ValueError('Frozen E3D dataset not ready for offline subset analysis')
    if len(samples)!=39 or len(provenance)!=39:
        raise ValueError('Frozen candidate cohort must have 39 rows')
    if len(cross)!=20 or len({t['task_id'] for t in cross})!=20:
        raise ValueError('Frozen selected MBPP+ task coverage must be exactly 20')
    id_map = {t['task_id']:t for t in cross}
    old_counts={t['task_id']:(t['raw_base_input_count'],t['raw_plus_input_count']) for t in dr['task_input_comparison']}
    if set(old_counts) != set(id_map):
        raise ValueError('Selected tasks in E3D and E3B differ')
    contract = official_contract_ast(source)
    tasks=[]
    for tid in sorted(id_map):
        old=id_map[tid]; rec=dataset.get(tid)
        if rec is None or not isinstance(rec.get('prompt'),str) or not isinstance(rec.get('entry_point'),str):
            raise ValueError('Selected task not present in original dataset')
        for key in ('base_input','plus_input'):
            if not isinstance(rec.get(key),list):
                raise ValueError('Selected official test input is absent or malformed')
        if (digest(rec['prompt'].encode('utf-8')) != old['task_prompt_sha256'] or
                rec['entry_point'] != old['entry_point']):
            raise ValueError('Original MBPP+ task identity drift')
        if (len(rec['base_input']),len(rec['plus_input'])) != tuple(old_counts[tid]):
            raise ValueError('Original MBPP+ test counts changed versus E3D')
        if not rec['base_input'] or not rec['plus_input'] or not isinstance(rec.get('canonical_solution'),str):
            raise ValueError('Selected official task missing inputs or canonical code')
        tasks.append({'task_id':tid,'entry_point':rec['entry_point'],
                      'prompt_sha256':digest(rec['prompt'].encode()),
                      'canonical_solution_sha256':digest(rec['canonical_solution'].encode()),
                      'base_input_count':len(rec['base_input']), 'plus_input_count':len(rec['plus_input']),
                      'base_input_json_sha256':digest(V1.canonical(rec['base_input'])),
                      'plus_input_json_sha256':digest(V1.canonical(rec['plus_input'])),
                      'serialized_inputs_not_executed':True,
                      'reference_groundtruth_not_computed':True})
    links=[]
    for n,(obj,prov) in enumerate(zip(samples,provenance),start=1):
        if obj.get('task_id') != prov.get('task_id') or digest(obj['solution'].encode()) != prov.get('solution_sha256'):
            raise ValueError('Frozen candidate and provenance source mismatch')
        if prov['sample_row'] != n or prov['task_id'] not in id_map or prov.get('candidate_execution_authorized') is not False:
            raise ValueError('Frozen MBPP+ provenance mismatch or unauthorized candidate')
        links.append({'candidate_id':prov['candidate_id'],'task_id':prov['task_id'],
                      'e3c_sample_row':n,'source_sha256':prov['solution_sha256'],
                      'previous_same_task_ast_candidates':prov.get('previous_same_task_ast_candidates',[]),
                      'candidate_execution_authorized':False})
    if len({x['candidate_id'] for x in links})!=39:
        raise ValueError('Repeated candidate ID')
    per_task=Counter(x['task_id'] for x in links)
    if any(per_task[tid]!=id_map[tid].get('candidate_count_static_eligible',per_task[tid]) for tid in id_map):
        raise ValueError('Candidate counts differ from E3B frozen task crosswalk')
    proposal={
      'record_type':'PHASE2H_E3E_MBPP_SELECTED_TASK_CANARY_PROTOCOL_V1',
      'selected_development_tasks':20,'staged_original_candidates':39,
      'source_execution_enabled':False,'semantic_scores_performed':0,
      'proposed_execution_engine':'official EvalPlus check_correctness and untrusted_check; never ordinary full 378-task CLI',
      'require_exact_original_dataset_sha256':EXPECTED_DATASET_SHA,
      'reference_output_cache_policy':'Do not use full-dataset MD5 cache key for subset-only reference outputs. Use isolated namespace or compute full groundtruth inside separately approved restricted container; never overwrite EvalPlus global cached pickle.',
      'prerequisites_for_any_execution':[
        'Owner separately authorizes bounded trusted reference-canary execution in pinned network-disabled restricted Docker image',
        'Owner separately authorizes any Gemini-generated-code execution after successful positive and deliberately wrong canaries',
        'Pinned OCI image digest, dependency lock, Python version, memory/CPU/PID/time limits and non-root read-only filesystem',
        'Prove exact official deserialization and comparator behaviors in positive and negative canaries',
        'Show 20-task selection does not write or poison full-dataset EvalPlus expected-output cache',
        'Fail closed on unavailable test data, missing candidate mapping, timeout, crash and incompatible library',
        'Run public development tasks only; never silently include withheld or reserved tasks',
      ],
      'canary_categories':['positive official canonical solutions','deliberately wrong solutions','special-oracle and float-comparison controls where selected tasks require them','timeout/crash resource controls','subset-vs-full-cache collision rejection'],
      'evaluations_run':0,
    }
    manifest={'record_type':'PHASE2H_E3E_MBPP_SELECTED_TASK_OFFLINE_MANIFEST_V1',
              'e3d_snapshot_sha256':EXPECTED_E3D_SNAPSHOT,
              'e3c_snapshot_sha256':EXPECTED_E3C_SNAPSHOT,
              'original_dataset_sha256':EXPECTED_DATASET_SHA,
              'evaluator_source_sha256':contract['source_sha256'],
              'selected_tasks':20,'staged_candidates':39,
              'same_task_ast_repeats':sum(bool(x['previous_same_task_ast_candidates']) for x in links),
              'base_input_total':sum(t['base_input_count'] for t in tasks),
              'plus_input_total':sum(t['plus_input_count'] for t in tasks),
              'selected_ids':sorted(id_map),
              'semantic_execution_authorized':False,
              'semantic_fault_yield':None,
              'reference_output_cache_isolation_verified':False,
              'official_canary_passed':False}
    return {
      'selected_task_hashes_v1.json':V1.canonical(tasks),
      'selected_candidate_links_v1.json':V1.canonical(links),
      'installed_evalplus_static_contract_v1.json':V1.canonical(contract),
      'canary_protocol_v1.json':V1.canonical(proposal),
      'manifest_v1.json':V1.canonical(manifest)}


def evidence(dataset_path: Path, expected_sha: str) -> dict[str,bytes]:
    if expected_sha != EXPECTED_DATASET_SHA:
        raise ValueError('Dataset hash differs from E3D frozen original')
    prior=V1.safe_read(E3D.WORK,'readiness_report_v1.json')
    if V1.verify_snapshot(E3D.SNAPSHOT,E3D.KIND,digest(prior)) != EXPECTED_E3D_SNAPSHOT:
        raise ValueError('Actual E3D frozen snapshot hash differs from research record')
    e3d_report = json.loads(prior)
    source,ver=E3D.installed_source()
    if (ver!=e3d_report['installed_evaluator_source_audit']['evalplus_distribution_version'] or
        {k:digest(v) for k,v in source.items()}!=e3d_report['installed_evaluator_source_audit']['source_sha256']):
        raise ValueError('Local installed EvalPlus source changed since E3D freeze')
    # Run E3D's real read-only verification against the same original file.
    current=E3D.evidence(dataset_path,expected_sha)
    if E3D.data_bytes(current)!=prior:
        raise ValueError('Real E3D verification differs from frozen report')
    data=pinned_dataset_records(dataset_path,expected_sha)
    e3c=E3C.verify()
    if V1.verify_snapshot(E3C.SNAPSHOT,E3C.KIND,digest(e3c['plan_v1.json'])) != EXPECTED_E3C_SNAPSHOT:
        raise ValueError('Actual E3C snapshot mismatch')
    bridge=E3B.verify()
    cross=json.loads(bridge['benchmark_test_contract_crosswalk_v1_1.json'])['benchmarks']['mbpp_plus']
    case_map={x['task_id']:x for x in json.loads(bridge['mbpp_selected_plus_input_bridge_v1_1.json'])['cases']}
    if set(case_map) != {x['task_id'] for x in cross}:
        raise ValueError('Selected entry-point bridge differs from crosswalk')
    cross=[{**x,'entry_point':case_map[x['task_id']]['entry_point']} for x in cross]
    candidates=[json.loads(line) for line in e3c['mbpp_evalplus_samples_v1.jsonl'].splitlines() if line.strip()]
    provenance=json.loads(e3c['mbpp_sample_provenance_v1.json'])
    return build_plan(data,cross,candidates,provenance,source,e3d_report)


def print_summary(items):
    m=json.loads(items['manifest_v1.json'])
    print('PHASE 2H-E3E SELECTED-TASK CANARY GATE: OFFLINE PASS')
    print('Verified E3D snapshot SHA256:',m['e3d_snapshot_sha256'])
    print('Original compressed MBPP+ SHA256:',m['original_dataset_sha256'])
    print('Selected development tasks:',m['selected_tasks'],'Original candidate links:',m['staged_candidates'])
    print('Original task input counts: base',m['base_input_total'],'plus',m['plus_input_total'])
    print('EvalPlus static source SHA256:',m['evaluator_source_sha256'])
    print('NO candidate/canonical/oracle execution; NO model API, network or Docker calls.')
    print('Canary execution: BLOCKED; Docker and owner approval REQUIRED.')
    print('Design SHA256:',digest(items['manifest_v1.json']))


def prepare(args):
    items=evidence(args.dataset_file,args.expected_dataset_sha256)
    V1.new_dir(WORK)
    for name,raw in items.items():
        V1.write_once(WORK/name,raw)
    print('PHASE 2H-E3E PREPARATION: WRITE-ONCE VERIFIED')
    return items


def verify(args):
    items=evidence(args.dataset_file,args.expected_dataset_sha256)
    if not WORK.is_dir() or WORK.is_symlink() or {p.name for p in WORK.iterdir()} != set(items):
        raise ValueError('Existing E3E staging inventory differs from expected')
    for name,raw in items.items():
        if V1.safe_read(WORK,name)!=raw:
            raise ValueError('Existing E3E evidence changed: '+name)
    return items


def snapshot(args):
    items=verify(args)
    files={RUNNER:V1.safe_read(ROOT,RUNNER)}
    files.update({'results/phase2h/e3e_mbpp_subset_canary_gate_v1/'+k:v for k,v in items.items()})
    V1.snapshot(SNAPSHOT,KIND,digest(items['manifest_v1.json']),files)
    print('PHASE 2H-E3E OFFLINE CANARY GATE SNAPSHOT: VERIFIED; EXECUTION BLOCKED')


def review(args):
    items=verify(args)
    print_summary(items)
    x=V1.verify_snapshot(SNAPSHOT,KIND,digest(items['manifest_v1.json']))
    print('Snapshot manifest SHA256:',x)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group(required=True)
    for name in ('preflight','setup-all','review'):
        g.add_argument('--'+name,action='store_true')
    ap.add_argument('--dataset-file',type=Path,required=True)
    ap.add_argument('--expected-dataset-sha256',type=str,required=True)
    args=ap.parse_args()
    if not re.fullmatch(r'[a-f0-9]{64}',args.expected_dataset_sha256):
        ap.error('Expected SHA256 must be 64 lowercase hex characters')
    if args.preflight:
        print_summary(evidence(args.dataset_file,args.expected_dataset_sha256))
    elif args.setup_all:
        items=prepare(args)
        print_summary(items)
        snapshot(args)
        print('PHASE 2H-E3E: OFFLINE DESIGN COMPLETE; EXECUTION NOT AUTHORIZED')
    else:
        review(args)

if __name__ == '__main__':
    main()
