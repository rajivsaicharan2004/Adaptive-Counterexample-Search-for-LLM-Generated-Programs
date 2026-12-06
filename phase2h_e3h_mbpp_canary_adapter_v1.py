#!/usr/bin/env python3
"""Phase 2H-E3H: fully offline selected-task EvalPlus adapter preparation.

preflight/setup-all/review NEVER import EvalPlus or execute official, model,
or reference code; NEVER run Docker; NEVER calculate semantic scores; and NEVER
read/write EvalPlus's shared pickle ground-truth cache.

Includes a separate dependency-injected adapter with an API for future approved
sandbox use, but this CLI intentionally has NO execution mode.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import phase2h_e2_unified_v1 as V1
import phase2h_e3e_mbpp_subset_canary_gate_v1 as E3E
import phase2h_e3g_trusted_docker_smoke_v1_1 as E3G
import phase2h_e3h_selected_evalplus_adapter_v1 as ADAPTER

ROOT = Path(__file__).resolve().parent
RUNNER = 'phase2h_e3h_mbpp_canary_adapter_v1.py'
ADAPTER_FILE = 'phase2h_e3h_selected_evalplus_adapter_v1.py'
WORK = ROOT / 'results/phase2h/e3h_mbpp_canary_adapter_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3h_mbpp_canary_adapter_v1'
KIND = 'PHASE2H_E3H_MBPP_CANARY_ADAPTER_SNAPSHOT_V1'
E3E_SHA = '05e32b6001ef1f55b7e84a69cbdd315d70c893fa17f68772a1e685e80408e121'
E3G_SHA = 'f17f653a7eb8bb0e80eb2e2fccdcaf1899f2199982ffce133be1ace99d3953cb'
DATASET_SHA = 'af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63'
E3G_EXPECTED = {
    'correct':'EXPECTED_CORRECT',
    'incorrect':'EXPECTED_INCORRECT',
    'network_denied':'EXPECTED_NETWORK_DENIAL',
    'timeout':'EXPECTED_TIMEOUT',
}
MUST_INCLUDE = ('Mbpp/106','Mbpp/409','Mbpp/720')
EXPECTED_TOTAL_BASE = 61
EXPECTED_TOTAL_PLUS = 2119
EXPECTED_CANDIDATES = 39


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def data_read(folder: Path, name: str, limit: int = 32_000_000) -> bytes:
    return V1.safe_read(folder, name, limit=limit)


def static_predecessor() -> tuple[dict, dict, dict, dict]:
    """Verify E3E and E3G write-once snapshots without replaying Docker."""
    e3e_manifest_raw = data_read(E3E.WORK, 'manifest_v1.json')
    if V1.verify_snapshot(E3E.SNAPSHOT, E3E.KIND, sha(e3e_manifest_raw)) != E3E_SHA:
        raise ValueError('E3E frozen snapshot SHA256 mismatch')
    e3e_manifest = json.loads(e3e_manifest_raw)
    if (e3e_manifest.get('original_dataset_sha256') != DATASET_SHA or
        e3e_manifest.get('selected_tasks') != 20 or
        e3e_manifest.get('staged_candidates') != EXPECTED_CANDIDATES or
        e3e_manifest.get('base_input_total') != EXPECTED_TOTAL_BASE or
        e3e_manifest.get('plus_input_total') != EXPECTED_TOTAL_PLUS or
        e3e_manifest.get('semantic_execution_authorized') is not False or
        e3e_manifest.get('official_canary_passed') is not False):
        raise ValueError('E3E frozen dataset/task/approval record differs')
    g_plan_raw = data_read(E3G.WORK, 'plan_v1.json')
    if V1.verify_snapshot(E3G.SNAPSHOT, E3G.KIND, sha(g_plan_raw)) != E3G_SHA:
        raise ValueError('E3G completed smoke snapshot SHA256 mismatch')
    g_summary = json.loads(data_read(E3G.WORK, 'summary_v1.json'))
    g_plan = json.loads(g_plan_raw)
    if (g_summary.get('record_type') != 'PHASE2H_E3G_TRUSTED_RUNTIME_SMOKE_RESULT_V1_1' or
        g_summary.get('plan_sha256') != sha(g_plan_raw) or
        g_summary.get('case_results') != E3G_EXPECTED or
        g_summary.get('trusted_smoke_canaries_all_expected') is not True or
        g_summary.get('model_generated_candidates_executed') != 0 or
        g_summary.get('official_mbpp_comparator_verified') is not False or
        g_summary.get('official_ground_truth_canaries_performed') is not False or
        g_plan.get('pinned_image') != E3G.IMAGE or
        g_plan.get('e3g_runner_sha256') != sha(data_read(ROOT, E3G.RUNNER)) or
        g_plan.get('candidate_execution_authorized') is not False or
        g_plan.get('official_canonical_execution_authorized') is not False):
        raise ValueError('E3G frozen success, image, or execution boundary mismatch')
    tasks = json.loads(data_read(E3E.WORK, 'selected_task_hashes_v1.json'))
    links = json.loads(data_read(E3E.WORK, 'selected_candidate_links_v1.json'))
    contract = json.loads(data_read(E3E.WORK, 'installed_evalplus_static_contract_v1.json'))
    return e3e_manifest, tasks, links, contract


def audit_evalplus_ast(files: dict[str, bytes]) -> dict:
    """Inspect original installed source statically; DO NOT IMPORT or exec it."""
    if set(files) != {'evalplus/evaluate.py','evalplus/data/mbpp.py','evalplus/eval/_special_oracle.py'}:
        raise ValueError('Required official EvalPlus source inventory differs')
    t = ast.parse(files['evalplus/evaluate.py'].decode('utf-8'))
    functions = {n.name:n for n in t.body if isinstance(n, ast.FunctionDef)}
    for name in ('check_correctness','get_groundtruth','evaluate'):
        if name not in functions:
            raise ValueError('Official EvalPlus function missing: ' + name)
    c = functions['check_correctness']
    params = [x.arg for x in c.args.args]
    required = ('dataset','completion_id','problem','solution','expected_output',
                'base_only','fast_check','identifier')
    if not all(x in params for x in required):
        raise ValueError('Official check_correctness signature changed')
    refs = [node for node in ast.walk(functions['get_groundtruth']) if isinstance(node, ast.Call)]
    uses_shared_pickle = any(isinstance(n.func,ast.Attribute) and
                             isinstance(n.func.value,ast.Name) and
                             n.func.value.id=='pickle' and n.func.attr in ('load','dump') for n in refs)
    if not uses_shared_pickle:
        raise ValueError('Ground-truth cache assumptions changed; audit required')
    checks = [n for n in ast.walk(c) if isinstance(n,ast.Call) and
              isinstance(n.func,ast.Name) and n.func.id=='untrusted_check']
    if len(checks) < 2:
        raise ValueError('Expected base and plus official comparator calls absent')
    if not all(any(isinstance(k,ast.keyword) and k.arg=='expected' for k in call.keywords) for call in checks):
        raise ValueError('Official expected-output comparator contract changed')
    eval_all = functions['evaluate']
    has_coverage_guard=any(isinstance(n,ast.Assert) and
        any(isinstance(s,ast.Name) and s.id=='problems' for s in ast.walk(n))
        for n in ast.walk(eval_all))
    if not has_coverage_guard:
        raise ValueError('Full-dataset coverage assertion changed')
    return {'official_check_correctness_signature':params,
            'official_untrusted_check_calls_observed':len(checks),
            'full_dataset_cli_coverage_guard_present':True,
            'official_get_groundtruth_uses_shared_pickle_cache':True,
            'adapter_prohibits_get_groundtruth_cache_use':True,
            'official_comparison_dynamic_behavior_verified':False}


def build_plan(tasks: list[dict], links: list[dict], static_contract: dict,
               dataset: dict[str,dict], source: dict[str,bytes],
               e3e_manifest: dict, adapter_sha: str) -> dict[str,bytes]:
    """Pure build; never outputs reference source or candidate source."""
    if len(tasks) != 20 or len(links) != EXPECTED_CANDIDATES:
        raise ValueError('Expected exactly 20 selected tasks and 39 candidate links')
    tids = [t['task_id'] for t in tasks]
    if len(set(tids))!=20 or not set(MUST_INCLUDE).issubset(tids):
        raise ValueError('Selected cohort missing or duplicated')
    if sorted(tids)!=sorted(e3e_manifest['selected_ids']):
        raise ValueError('Selected tasks differ from E3E frozen plan')
    if sum(t['base_input_count'] for t in tasks)!=EXPECTED_TOTAL_BASE or sum(t['plus_input_count'] for t in tasks)!=EXPECTED_TOTAL_PLUS:
        raise ValueError('Selected official input totals changed')
    if static_contract.get('source_sha256') != {k:sha(v) for k,v in source.items()}:
        raise ValueError('Installed official evaluator source changed since E3E freeze')
    if not static_contract.get('full_dataset_assertion_present') or static_contract.get('selected_subset_direct_cli_permitted') is not False:
        raise ValueError('Official evaluator scope assumptions changed')
    contract = audit_evalplus_ast(source)
    ids = sorted(tids)
    exact = {}
    for meta in tasks:
        tid=meta['task_id']
        row=dataset.get(tid)
        if row is None:
            raise ValueError('Official selected task missing: '+tid)
        for key in ('base_input','plus_input'):
            if not isinstance(row.get(key),list):
                raise ValueError('Selected original inputs missing')
        if any((not isinstance(row.get(k),str) for k in ('prompt','entry_point','canonical_solution'))):
            raise ValueError('Selected canonical source missing')
        if sha(row['prompt'].encode())!=meta['prompt_sha256'] or row['entry_point']!=meta['entry_point']:
            raise ValueError('Official selected task prompt / entry point mismatch')
        if sha(row['canonical_solution'].encode())!=meta['canonical_solution_sha256']:
            raise ValueError('Official reference code hash differs from frozen record')
        if (len(row['base_input'])!=meta['base_input_count'] or len(row['plus_input'])!=meta['plus_input_count'] or
            sha(V1.canonical(row['base_input']))!=meta['base_input_json_sha256'] or
            sha(V1.canonical(row['plus_input']))!=meta['plus_input_json_sha256']):
            raise ValueError('Original base/plus test inputs changed')
        if not row['base_input'] or not row['plus_input']:
            raise ValueError('No official test coverage for selected task')
        entry=row['entry_point']
        if not entry.isidentifier() or not re.fullmatch(r'[A-Za-z_]\w*',entry):
            raise ValueError('Selected task entry point is not a valid function identifier')
        exact[tid]=meta
    by_task=Counter()
    for link in links:
        if link.get('task_id') not in exact or link.get('candidate_execution_authorized') is not False:
            raise ValueError('Candidate crossed task boundary or was authorized')
        if not re.fullmatch(r'[a-f0-9]{64}',str(link.get('source_sha256'))):
            raise ValueError('Missing candidate source identity')
        by_task[link['task_id']]+=1
    if len(set(link['candidate_id'] for link in links)) != 39:
        raise ValueError('Candidate IDs duplicated')
    if any(by_task[tid] < 1 for tid in ids):
        raise ValueError('Some selected tasks have no staged candidate')
    # Canary selection is predetermined: 3 formerly zero-export tasks and
    # two additional distinct tasks with the largest official plus sets.
    extra=sorted((t for t in ids if t not in MUST_INCLUDE),
                 key=lambda tid:(-exact[tid]['plus_input_count'],tid))[:2]
    canary_ids=sorted(set(MUST_INCLUDE).union(extra))
    if len(canary_ids)!=5:
        raise ValueError('Could not select five deterministic canary tasks')
    canaries=[]
    for tid in canary_ids:
        t=exact[tid]
        negative=ADAPTER.negative_control_source(t['entry_point'])
        canaries.append({'task_id':tid,'entry_point':t['entry_point'],
                         'positive_reference_source_sha256':t['canonical_solution_sha256'],
                         'negative_source_sha256':sha(negative.encode('utf-8')),
                         'base_test_count':t['base_input_count'],
                         'plus_test_count':t['plus_input_count'],
                         'positive_expected':'PASS_ON_BASE_AND_PLUS',
                         'negative_expected':'FAIL_ON_BASE_AND_PLUS',
                         'positive_reference_run':False,'negative_run':False})
    adapter_plan={
        'record_type':'PHASE2H_E3H_SELECTED_MBPP_EVALPLUS_ADAPTER_PLAN_V1',
        'e3e_snapshot_sha256':E3E_SHA,
        'e3g_trusted_smoke_snapshot_sha256':E3G_SHA,
        'official_dataset_sha256':DATASET_SHA,
        'reference_source_distribution':'evalplus==0.3.1',
        'evalplus_official_source_sha256':static_contract['source_sha256'],
        'subset_adapter_sha256':adapter_sha,
        'selected_task_ids':ids,
        'canary_task_ids':canary_ids,
        'selected_tasks':20,'original_generated_candidates':39,
        'official_base_inputs':EXPECTED_TOTAL_BASE,
        'official_plus_inputs':EXPECTED_TOTAL_PLUS,
        'test_execution_authorized':False,
        'source_execution_performed':0,
        'semantic_fault_yield':None,
        'needs_separate_reference_canary_authorization':True,
        'needs_separate_generated_candidate_authorization':True,
        'runtime_image_from_trusted_smoke':E3G.IMAGE,
        'runtime_image_contains_evalplus_and_dependencies':'NOT_PROVEN',
        'run_readiness':'BLOCKED_DEPENDENCY_LOCK_AND_SEPARATE_OWNER_AUTHORIZATION',
        'official_subset_cache_policy':'Never call get_groundtruth on subset, never read/write full-data pickle; trusted_exec in approved isolated container and in-memory selected reference dict only.',
        'official_worker_protocol':'use dependency-injected trusted_exec + check_correctness; all 20 tasks restricted by exact frozen IDs; no full CLI.',
        'semantic_oracle_caveat':'Canonical positive checks are not independent correctness proofs; negative controls may expose inadequate comparator behavior.',
        'next_prep_steps':[
            'Pin offline container-compatible EvalPlus 0.3.1 dependency lock and inspect image contents',
            'Independently review official deserialization for selected original input types',
            'Review special-oracle, numerical tolerances, mutations and expected-output cache isolation',
            'Separately authorize trusted positive/negative canaries and run in isolated non-network Docker',
            'Freeze per-canary timing, statuses, image hash and source hashes; fail closed on ambiguity',
            'Do not run Gemini programs without new scope-specific approval',
        ],
    }
    manifest={'record_type':'PHASE2H_E3H_MBPP_CANARY_ADAPTER_OFFLINE_MANIFEST_V1',
              'plan_sha256':sha(V1.canonical(adapter_plan)),
              'contract_sha256':sha(V1.canonical(contract)),
              'canary_manifest_sha256':sha(V1.canonical(canaries)),
              'selected_tasks':20,'canary_tasks':5,'planned_canaries':10,
              'original_candidates':39,'source_executions':0,
              'all_benchmark_execution_blocked':True}
    return {'adapter_plan_v1.json':V1.canonical(adapter_plan),
            'official_source_contract_v1.json':V1.canonical(contract),
            'trusted_canary_plan_v1.json':V1.canonical(canaries),
            'manifest_v1.json':V1.canonical(manifest)}


def evidence(dataset_file:Path, expected_sha:str) -> dict[str,bytes]:
    if expected_sha != DATASET_SHA:
        raise ValueError('Dataset hash not the frozen official release')
    e3e_manifest, tasks, links, contract = static_predecessor()
    data = E3E.pinned_dataset_records(dataset_file, expected_sha)
    source,version = E3E.E3D.installed_source()
    if version != '0.3.1':
        raise ValueError('Local EvalPlus distribution changed since frozen E3E')
    # The adapter is source-only and must not be imported from untrusted paths.
    adapter_sha=sha(data_read(ROOT, ADAPTER_FILE, 1_000_000))
    return build_plan(tasks,links,contract,data,source,e3e_manifest,adapter_sha)


def print_status(items:dict[str,bytes]):
    p=json.loads(items['adapter_plan_v1.json'])
    m=json.loads(items['manifest_v1.json'])
    print('PHASE 2H-E3H SELECTED-TASK ADAPTER: OFFLINE PASS')
    print('Frozen E3E snapshot:',p['e3e_snapshot_sha256'])
    print('Successful E3G trusted smoke snapshot:',p['e3g_trusted_smoke_snapshot_sha256'])
    print('Official dataset SHA256:',p['official_dataset_sha256'])
    print('Selected tasks:',p['selected_tasks'],'Original candidate links:',p['original_generated_candidates'])
    print('Official base/plus cases:',p['official_base_inputs'],p['official_plus_inputs'])
    print('Trusted canary tasks:',p['canary_task_ids'],'Planned positive+negative canaries:',m['planned_canaries'])
    print('Source-only adapter SHA256:',p['subset_adapter_sha256'])
    print('Plan SHA256:',sha(items['adapter_plan_v1.json']))
    print('NO reference, candidate, or EvalPlus execution. NO Docker or model API calls.')
    print('Execution:',p['run_readiness'])


def verify(dataset_file:Path, expected_sha:str)->dict[str,bytes]:
    items=evidence(dataset_file,expected_sha)
    if not WORK.is_dir() or WORK.is_symlink() or {p.name for p in WORK.iterdir()}!=set(items):
        raise ValueError('Existing E3H work dir missing/changed')
    for name,raw in items.items():
        if data_read(WORK,name)!=raw:
            raise ValueError('Existing E3H evidence has changed: '+name)
    return items


def setup(dataset_file:Path, expected_sha:str):
    items=evidence(dataset_file,expected_sha)
    V1.new_dir(WORK)
    for name,raw in items.items():
        V1.write_once(WORK/name,raw)
    items=verify(dataset_file,expected_sha)
    files={RUNNER:data_read(ROOT,RUNNER,1_000_000),
           ADAPTER_FILE:data_read(ROOT,ADAPTER_FILE,1_000_000)}
    files.update({'results/phase2h/e3h_mbpp_canary_adapter_v1/'+name:raw
                  for name,raw in items.items()})
    V1.snapshot(SNAPSHOT,KIND,sha(items['adapter_plan_v1.json']),files)
    print_status(items)
    print('PHASE 2H-E3H OFFLINE ADAPTER SNAPSHOT: VERIFIED; EXECUTION BLOCKED')


def review(dataset_file:Path,expected_sha:str):
    items=verify(dataset_file,expected_sha)
    actual=V1.verify_snapshot(SNAPSHOT,KIND,sha(items['adapter_plan_v1.json']))
    print_status(items)
    print('Snapshot manifest SHA256:',actual)
    print('PHASE 2H-E3H OFFLINE ADAPTER SNAPSHOT: VERIFIED; EXECUTION BLOCKED')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    for mode in ('preflight','setup-all','review'):
        group.add_argument('--'+mode,action='store_true')
    parser.add_argument('--dataset-file',type=Path,required=True)
    parser.add_argument('--expected-dataset-sha256',required=True)
    args=parser.parse_args()
    if not re.fullmatch(r'[a-f0-9]{64}',args.expected_dataset_sha256):
        parser.error('Expected dataset hash must be 64 lowercase hex chars')
    if args.preflight:
        print_status(evidence(args.dataset_file,args.expected_dataset_sha256))
    elif args.setup_all:
        setup(args.dataset_file,args.expected_dataset_sha256)
    else:
        review(args.dataset_file,args.expected_dataset_sha256)

if __name__=='__main__':
    main()
