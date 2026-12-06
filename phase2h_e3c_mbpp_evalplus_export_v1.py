#!/usr/bin/env python3
"""Phase 2H-E3C: offline, write-once EvalPlus MBPP+ selected-sample export.

Stages 39 original statically eligible programs for later official evaluator
compatibility review. Does not import, execute, sanitize, or repair generated
source. Does not run reference solutions, Docker, network, or model APIs.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.metadata
import json
from pathlib import Path

import phase2h_e2_unified_v1 as V1
import phase2h_e3_semantic_prep_v1 as E3A
import phase2h_e3b_offline_bridge_v1_1 as E3B

ROOT = Path(__file__).resolve().parent
RUNNER = 'phase2h_e3c_mbpp_evalplus_export_v1.py'
WORK = ROOT / 'results/phase2h/e3c_mbpp_evalplus_export_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3c_mbpp_evalplus_export_v1'
KIND = 'PHASE2H_E3C_MBPP_EVALPLUS_SAMPLES_SNAPSHOT_V1'
E3B_SNAPSHOT_SHA = '1a00a5075ce6be224a54450bacf2c93fcad1c2d1876b0e762211db3ed04e1154'
E3A_SNAPSHOT_SHA = '939ea2dadcd8055d51c440466a5fc359648b481935bdf46a4f5098c4deff0faf'
EXPECTED_ZERO = ('Mbpp/106', 'Mbpp/409', 'Mbpp/720')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canon(obj) -> bytes:
    return V1.canonical(obj)


def jsonline(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':')) + '\n').encode('utf-8')


def build_export(bridge: dict, crosswalk: dict, staged: list, inventory: list) -> dict[str, bytes]:
    """Pure formatting; no evaluation and no transformation of model code."""
    if bridge.get('record_type') != 'PHASE2H_E3B_SELECTED_MBPP_INPUT_BRIDGE_V1_1':
        raise ValueError('Wrong frozen MBPP+ input bridge')
    if tuple(sorted(bridge.get('zero_case_task_ids', []))) != EXPECTED_ZERO:
        raise ValueError('Frozen MBPP+ zero-export-case task list changed')
    cases = bridge.get('cases')
    if not isinstance(cases, list) or len(cases) != 20:
        raise ValueError('Expected exactly 20 frozen MBPP+ tasks')
    ids = {r['task_id'] for r in cases}
    if len(ids) != 20 or sum(r['plus_case_count'] for r in cases) != 1598:
        raise ValueError('Frozen MBPP+ task IDs or 1598 case count changed')
    taskmeta = {r['task_id']: r for r in crosswalk['benchmarks']['mbpp_plus']}
    if set(taskmeta) != ids or any(taskmeta[x]['official_test_contract_verified'] is not False for x in ids):
        raise ValueError('Crosswalk identity or unauthorized semantic contract')
    if len(staged) != 92 or len(inventory) != 100:
        raise ValueError('Frozen candidate inventory count changed')
    known = {r['attempt_id']: r for r in inventory}
    if len(known) != 100:
        raise ValueError('Candidate inventory duplicate IDs')
    selected = [r for r in staged if r['dataset'] == 'mbpp_plus']
    if len(selected) != 39 or len({r['candidate_id'] for r in selected}) != 39:
        raise ValueError('Frozen eligible MBPP+ count changed')
    samples, metadata = [], []
    counts = Counter()
    seen = defaultdict(list)
    for r in selected:
        task_id, candidate_id = r['task_id'], r['candidate_id']
        if task_id not in ids or candidate_id not in known:
            raise ValueError('Unselected MBPP+ task or unknown candidate ID')
        meta = known[candidate_id]
        if (meta['task_id'] != task_id or meta['dataset'] != 'mbpp_plus' or
                meta['eligible_for_future_protocol_review'] is not True or
                r.get('development_only') is not True or r.get('semantic_execution_authorized') is not False):
            raise ValueError('Candidate provenance or authorization mismatch')
        code = r['source_code']
        if not isinstance(code, str) or not code.strip() or len(code.encode('utf-8')) > 260000:
            raise ValueError('Candidate source invalid or oversized')
        if sha(code.encode('utf-8')) != r['extracted_sha256'] or meta['extracted_sha256'] != r['extracted_sha256']:
            raise ValueError('Candidate fingerprint mismatch')
        if r.get('entry_point') != next(x['entry_point'] for x in cases if x['task_id'] == task_id):
            raise ValueError('Task entry point changed')
        if candidate_id in seen[task_id]:
            raise ValueError('Duplicate candidate ID within task')
        # Keep the exact extracted Gemini source; do not alter even whitespace.
        samples.append(jsonline({'task_id': task_id, 'solution': code}))
        metadata.append({'sample_row': len(samples), 'candidate_id': candidate_id,
                         'dataset': 'mbpp_plus', 'task_id': task_id,
                         'solution_sha256': sha(code.encode('utf-8')),
                         'ast_sha256': meta['ast_sha256'],
                         'previous_same_task_ast_candidates': meta['same_task_ast_prior'],
                         'zero_case_in_frozen_json_export': task_id in EXPECTED_ZERO,
                         'official_evalplus_release_required': 'MbppPlus-v0.2.0',
                         'candidate_execution_authorized': False})
        counts[task_id] += 1
        seen[task_id].append(candidate_id)
    if any(counts[k] != taskmeta[k]['candidate_count_static_eligible'] for k in ids):
        raise ValueError('Candidate-task mapping count differs from frozen crosswalk')
    sample_bytes = b''.join(samples)
    map_bytes = canon(metadata)
    info = {'record_type': 'PHASE2H_E3C_MBPP_EVALPLUS_EXPORT_PLAN_V1',
            'e3b_snapshot_sha256': E3B_SNAPSHOT_SHA,
            'e3a_snapshot_sha256': E3A_SNAPSHOT_SHA,
            'evalplus_dataset_version_required': 'MbppPlus-v0.2.0',
            'sample_format': 'evalplus_samples_jsonl_task_id_solution',
            'samples': len(samples), 'selected_mbpp_tasks': len(ids),
            'tasks_with_at_least_one_candidate': sum(bool(counts[x]) for x in ids),
            'zero_export_case_tasks': list(EXPECTED_ZERO),
            'selected_plus_input_cases_in_prior_bridge': 1598,
            'semantic_tests_completed': 0,
            'official_reference_oracle_verified': False,
            'candidate_execution_authorized': False,
            'no_model_or_network_or_docker_or_generated_code_execution': True,
            'samples_jsonl_sha256': sha(sample_bytes),
            'sample_mapping_sha256': sha(map_bytes)}
    return {'mbpp_evalplus_samples_v1.jsonl': sample_bytes,
            'mbpp_sample_provenance_v1.json': map_bytes,
            'plan_v1.json': canon(info)}


def produce() -> dict[str, bytes]:
    bridge_files = E3B.verify()
    actual = V1.verify_snapshot(E3B.SNAPSHOT, E3B.KIND,
                                sha(bridge_files['plan_v1.json']))
    if actual != E3B_SNAPSHOT_SHA:
        raise ValueError('Frozen E3B snapshot digest mismatch')
    e3a_files = E3A.verify()
    actual_a = V1.verify_snapshot(E3A.SNAPSHOT,
                   'PHASE2H_E3A_SEMANTIC_PREP_SNAPSHOT_V1', E3B.E3A_PLAN_SHA)
    if actual_a != E3A_SNAPSHOT_SHA:
        raise ValueError('Frozen E3A snapshot digest mismatch')
    bridge = json.loads(bridge_files['mbpp_selected_plus_input_bridge_v1_1.json'])
    crosswalk = json.loads(bridge_files['benchmark_test_contract_crosswalk_v1_1.json'])
    staged = E3B.staging_records(e3a_files['candidate_staging_v1.jsonl'])
    inv = json.loads(e3a_files['candidate_inventory_v1.json'])
    return build_export(bridge, crosswalk, staged, inv)


def environment():
    try:
        version = importlib.metadata.version('evalplus')
    except importlib.metadata.PackageNotFoundError:
        version = 'NOT_INSTALLED'
    print('EvalPlus distribution:', version,
          '(distribution version is NOT proof of pinned MbppPlus-v0.2.0 data)')


def preflight():
    out = produce()
    p = json.loads(out['plan_v1.json'])
    print('PHASE 2H-E3C READ-ONLY PREFLIGHT: PASS')
    print('Selected MBPP+ tasks:', p['selected_mbpp_tasks'], 'Source rows:', p['samples'])
    print('Frozen zero-export-case tasks:', p['zero_export_case_tasks'])
    print('Plan SHA256:', sha(out['plan_v1.json']))
    environment()
    print('EXECUTION: BLOCKED; no oracle, candidate, Docker or model API calls')


def prepare():
    out = produce()
    V1.new_dir(WORK)
    for name, raw in out.items():
        V1.write_once(WORK / name, raw)
    print('PHASE 2H-E3C WRITE-ONCE SAMPLE EXPORT: VERIFIED')


def verify():
    out = produce()
    if not WORK.is_dir() or WORK.is_symlink() or {x.name for x in WORK.iterdir()} != set(out):
        raise ValueError('E3C export inventory incorrect')
    for name, raw in out.items():
        if V1.safe_read(WORK, name) != raw:
            raise ValueError('E3C file differs from frozen computed evidence: ' + name)
    return out


def review():
    out = verify()
    p = json.loads(out['plan_v1.json'])
    meta = json.loads(out['mbpp_sample_provenance_v1.json'])
    print('PHASE 2H-E3C SAMPLE EXPORT: VERIFIED')
    print('Plan SHA256:', sha(out['plan_v1.json']))
    print('Selected MBPP+ tasks:', p['selected_mbpp_tasks'], 'Sample rows:', p['samples'])
    print('AST repeats among 39 samples:', sum(bool(x['previous_same_task_ast_candidates']) for x in meta))
    print('Contains the three zero-export-input task IDs:', any(x['zero_case_in_frozen_json_export'] for x in meta))
    environment()
    print('Official EvalPlus oracle: UNVERIFIED; generated-code execution: NOT AUTHORIZED')


def snapshot():
    out = verify()
    files = {RUNNER: V1.safe_read(ROOT, RUNNER)}
    files.update({'results/phase2h/e3c_mbpp_evalplus_export_v1/' + key: val
                  for key, val in out.items()})
    V1.snapshot(SNAPSHOT, KIND, sha(out['plan_v1.json']), files)
    print('PHASE 2H-E3C SAMPLE EXPORT SNAPSHOT: VERIFIED')


def setup_all():
    preflight()
    prepare()
    review()
    snapshot()
    print('PHASE 2H-E3C MBPP+ SAMPLE STAGING: COMPLETE; EXECUTION NOT AUTHORIZED')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_mutually_exclusive_group(required=True)
    for arg in ('preflight', 'prepare', 'verify', 'review', 'snapshot', 'setup-all'):
        modes.add_argument('--' + arg, action='store_true')
    args = ap.parse_args()
    for name, fn in [('preflight', preflight), ('prepare', prepare), ('verify', verify),
                     ('review', review), ('snapshot', snapshot), ('setup_all', setup_all)]:
        if getattr(args, name.replace('-', '_')):
            fn()
            break

if __name__ == '__main__':
    main()
