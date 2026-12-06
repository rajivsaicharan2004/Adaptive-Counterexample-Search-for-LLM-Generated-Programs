#!/usr/bin/env python3
"""Phase 2H-E3B v1.1: preserve zero-case MBPP+ exports in offline oracle-readiness bridge.

No candidate execution, no official reference/oracle execution, no model, network,
Docker, adaptation, scoring or privileged installation. Write-once evidence only.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import json
import hashlib

import phase2h_e2_unified_v1 as V1
import phase2h_e3_semantic_prep_v1 as E3A
import phase2h_d_unified_design_v1_1 as D

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'results/phase2h/e3b_offline_bridge_v1_1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3b_offline_bridge_v1_1'
RUNNER = 'phase2h_e3b_offline_bridge_v1_1.py'
KIND = 'PHASE2H_E3B_OFFLINE_BRIDGE_SNAPSHOT_V1_1'
E3A_PLAN_SHA = 'f62e22468bc4dc100839fe4eb91dde39cb2d1707cc30aacfcf583132abd48758'
E3A_SNAPSHOT_SHA = '939ea2dadcd8055d51c440466a5fc359648b481935bdf46a4f5098c4deff0faf'
E2_SNAPSHOT_SHA = 'd6107ab8c5771df03986a4de4c8c96534dac7d84fff19274eaabe677a4f9ff3d'
D_PLAN_SHA = 'e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0'
E3A_COUNTS = {'mbpp_plus': 39, 'livecodebench': 40, 'bigcodebench_hard': 13}
SPECIAL = frozenset(('are_equivalent', 'sum_div', 'surface_Area', 'digit_distance_nums',
                     'similar_elements', 'find_char_long', 'common_in_nested_lists',
                     'extract_singly', 'larg_nnum', 'intersection_array',
                     'find_dissimilar', 'Diff', 'check_str', 'text_match_three',
                     'text_starta_endb'))


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj) -> bytes:
    return V1.canonical(obj)


def staging_records(raw: bytes):
    if len(raw) > 14_000_000:
        raise ValueError('Oversized candidate staging')
    records = []
    for ln in raw.splitlines():
        if len(ln) > 280_000:
            raise ValueError('Oversized candidate record')
        x = json.loads(ln)
        if (type(x) is not dict or x.get('semantic_execution_authorized') is not False or
                x.get('development_only') is not True or not x.get('source_code')):
            raise ValueError('Candidate staging record contract mismatch')
        b = x['source_code'].encode('utf-8')
        if sha(b) != x['extracted_sha256']:
            raise ValueError('Candidate source fingerprint mismatch')
        records.append(x)
    if len(records) != 92 or len({x['candidate_id'] for x in records}) != 92:
        raise ValueError('Unexpected frozen candidate inventory')
    if Counter(x['dataset'] for x in records) != Counter(E3A_COUNTS):
        raise ValueError('Unexpected candidate benchmark counts')
    return records


def build_bridge(dplan: dict, eplan: dict, source_rows: list, staged: list):
    """Pure contract mapping; official reference outputs are intentionally ABSENT."""
    mbpp_rows = {x['task_id']: x for x in source_rows}
    if len(mbpp_rows) != len(source_rows):
        raise ValueError('Duplicate MBPP+ export IDs')
    tasks = eplan['selected_tasks']
    if len(tasks) != 50 or len({(x['dataset'], x['task_id']) for x in tasks}) != 50:
        raise ValueError('E2 selection does not contain 50 unique tasks')
    by_task = Counter((x['dataset'], x['task_id']) for x in staged)
    per_bench = {ds: [] for ds in E3A_COUNTS}
    selected_ids = {ds: set() for ds in E3A_COUNTS}
    mbpp_payloads = []
    empty_mbpp_task_ids = []
    for task in tasks:
        ds, tid = task['dataset'], task['task_id']
        if ds not in per_bench or task.get('development_only') is not True:
            raise ValueError('Unexpected benchmark or scope')
        if tid in selected_ids[ds]:
            raise ValueError('Duplicate task in benchmark')
        selected_ids[ds].add(tid)
        row = {'task_id': tid, 'dataset': ds,
               'task_prompt_sha256': task['dataset_prompt_sha256'],
               'candidate_count_static_eligible': by_task[(ds, tid)],
               'official_test_contract_verified': False,
               'authorized_candidate_execution': False,
               'reference_oracle_executed': False,
               'development_only': True}
        if ds == 'mbpp_plus':
            official = mbpp_rows.get(tid)
            if official is None or task['entry_point'] != official['entry_point']:
                raise ValueError('MBPP+ entry point or task selection mismatch: ' + tid)
            if sha(official['prompt'].encode('utf-8')) != task['dataset_prompt_sha256']:
                raise ValueError('MBPP+ prompt disagrees with frozen E2 selection')
            test_inputs = official.get('plus_inputs')
            if not isinstance(test_inputs, list) or len(test_inputs) > 512:
                raise ValueError('MBPP+ plus inputs missing, malformed, or out of scope')
            if any(not isinstance(case, list) for case in test_inputs):
                raise ValueError('MBPP+ positional inputs malformed')
            if len(test_inputs) == 0:
                empty_mbpp_task_ids.append(tid)
            case_data = {'task_id': tid, 'entry_point': task['entry_point'],
                         'plus_input_arguments': test_inputs,
                         'plus_case_count': len(test_inputs),
                         'frozen_export_input_status': ('ZERO_CASES_IN_VERIFIED_EXPORT'
                                                        if not test_inputs else 'EXPORTED_CASES_PRESENT'),
                         'zero_case_task': len(test_inputs) == 0,
                         'input_selection_policy': 'exact_frozen_phase2h_d_sha_sorted_capped_export',
                         'expected_outputs': None,
                         'expected_output_provenance': None,
                         'special_oracle_possible': task['entry_point'] in SPECIAL,
                         'comparator_policy': 'must_use_frozen_official_EvalPlus_v0.2.0_special_oracle',
                         'verified_for_execution': False}
            mbpp_payloads.append(case_data)
            row['plus_case_count'] = len(test_inputs)
            row['frozen_export_input_status'] = case_data['frozen_export_input_status']
            row['zero_case_task'] = len(test_inputs) == 0
            row['case_arguments_sha256'] = sha(canonical(test_inputs))
            row['special_oracle_possible'] = case_data['special_oracle_possible']
            row['reference_outputs_missing'] = True
        elif ds == 'livecodebench':
            row.update({'problem_difficulty': task.get('difficulty'),
                        'contest_date': task.get('contest_date'),
                        'official_test_io_missing': True,
                        'callable_vs_stdio_contract_unknown': True})
        else:
            row.update({'library_metadata': task.get('libraries'),
                        'official_harness_missing': True,
                        'dependency_environment_unpinned': True})
        per_bench[ds].append(row)
    if {key: len(value) for key, value in per_bench.items()} != {
        'mbpp_plus': 20, 'livecodebench': 20, 'bigcodebench_hard': 10}:
        raise ValueError('Frozen task benchmark counts changed')
    if len(mbpp_payloads) != 20 or sum(x['candidate_count_static_eligible'] for v in per_bench.values() for x in v) != 92:
        raise ValueError('Candidate and task crosswalk inconsistent')
    for candidate in staged:
        if candidate['task_id'] not in selected_ids[candidate['dataset']]:
            raise ValueError('Candidate references an unselected task')
    dataset_pins = {}
    for ds, expected in [('mbpp_plus', 'v0.2.0'), ('livecodebench', None), ('bigcodebench_hard', None)]:
        source = dplan['benchmarks'][ds]
        dataset_pins[ds] = {'frozen_source_export_sha256': source['data_sha256'],
                            'frozen_source_provenance_sha256': source['provenance_sha256'],
                            'pinned_evalplus_release': expected,
                            'candidate_execution_authorized': False,
                            'all_official_test_assets_verified': False}
    empty_mbpp_task_ids = sorted(empty_mbpp_task_ids)
    bridge = {'record_type': 'PHASE2H_E3B_SELECTED_MBPP_INPUT_BRIDGE_V1_1',
              'evalplus_version_required': 'v0.2.0', 'development_only': True,
              'cases': mbpp_payloads,
              'zero_case_task_ids': empty_mbpp_task_ids,
              'zero_case_task_count': len(empty_mbpp_task_ids),
              'all_selected_tasks_have_exported_cases': len(empty_mbpp_task_ids) == 0,
              'trusted_reference_outputs_present': False,
              'special_oracle_executed': False,
              'no_generated_programs_executed': True}
    mapping = {'record_type': 'PHASE2H_E3B_TEST_CONTRACT_CROSSWALK_V1_1',
               'cohort': 'E2_100_attempts_98_received_92_static_eligible_2_unknown',
               'benchmarks': per_bench, 'dataset_export_pins': dataset_pins,
               'e2_results_snapshot_sha256': E2_SNAPSHOT_SHA,
               'e3a_snapshot_sha256': E3A_SNAPSHOT_SHA,
               'no_private_or_heldout_tests': True,
               'reference_executions_authorized': False,
               'candidate_executions_authorized': False,
               'scored_search_authorized': False}
    blockers = {
        'mbpp_plus': (['Some selected tasks have zero inputs in the frozen public export; these tasks are NOT evaluable through this bridge and require separately reviewed public-case provenance'] if empty_mbpp_task_ids else []) + ['Trusted EvalPlus v0.2.0 reference outputs for only the selected inputs',
                      'Audited special-oracle behavior including tolerance, sets and non-None comparisons',
                      'Official evaluator compatibility review, restricted container, explicit execution approval'],
        'livecodebench': ['Official version-pinned public development I/O cases',
                          'Official callable-vs-stdin/stdout contract and comparator semantics',
                          'Restricted evaluator container and explicit execution approval'],
        'bigcodebench_hard': ['Pinned official instruct-split hard subset test program per selected task',
                              'Verified dependency lock and read-only, network-disabled runtime image',
                              'Official ground-truth canary and separately approved guarded execution']}
    report = {'record_type': 'PHASE2H_E3B_ORACLE_PIN_READINESS_V1_1',
              'eligible_candidate_count': 92,
              'selected_task_count': 50,
              'mbpp_selected_plus_input_cases': sum(x['plus_case_count'] for x in mbpp_payloads),
              'mbpp_zero_export_case_task_ids': empty_mbpp_task_ids,
              'mbpp_zero_export_case_task_count': len(empty_mbpp_task_ids),
              'mbpp_tasks_with_exported_cases': 20 - len(empty_mbpp_task_ids),
              'empty_case_tasks_cannot_be_claimed_semantically_tested': True,
              'mbpp_special_oracle_candidate_tasks': sum(x['special_oracle_possible'] for x in mbpp_payloads),
              'actual_semantic_checks_completed': 0,
              'semantic_fault_yield': None,
              'benchmarks': {ds: {'selected_tasks': len(per_bench[ds]),
                                  'eligible_candidates': E3A_COUNTS[ds],
                                  'blockers': blockers[ds],
                                  'ready_to_execute': False} for ds in per_bench},
              'official_oracle_evidence_verified': False,
              'no_model_or_docker_or_candidate_execution': True}
    return bridge, mapping, report


def produce() -> dict[str, bytes]:
    verified_e3a = E3A.verify()
    e3a_plan = json.loads(verified_e3a['plan_v1.json'])
    if sha(verified_e3a['plan_v1.json']) != E3A_PLAN_SHA:
        raise ValueError('E3A frozen plan SHA mismatch')
    snap_sha = V1.verify_snapshot(E3A.SNAPSHOT, 'PHASE2H_E3A_SEMANTIC_PREP_SNAPSHOT_V1', E3A_PLAN_SHA)
    if snap_sha != E3A_SNAPSHOT_SHA:
        raise ValueError('E3A snapshot manifest SHA mismatch')
    dplan, *_ = D.verify_design()
    if sha(canonical(dplan)) != D_PLAN_SHA:
        raise ValueError('Frozen D design plan SHA mismatch')
    src = D.read_sources()['mbpp_plus']['records']
    # D verifies its source exports and pinned versioned provenance as part of read_sources().
    staged = staging_records(verified_e3a['candidate_staging_v1.jsonl'])
    e2_plan = json.loads(V1.safe_read(V1.WORK, 'plan_v1.json'))
    if e2_plan.get('record_type') != 'PHASE2H_E2_MULTIBENCHMARK_ACQUISITION_PLAN_V1':
        raise ValueError('Wrong frozen E2 plan')
    bridge, mapping, report = build_bridge(dplan, e2_plan, src, staged)
    out = {'mbpp_selected_plus_input_bridge_v1_1.json': canonical(bridge),
           'benchmark_test_contract_crosswalk_v1_1.json': canonical(mapping),
           'official_oracle_readiness_v1_1.json': canonical(report)}
    index = {'record_type': 'PHASE2H_E3B_OFFLINE_BRIDGE_PLAN_V1_1',
             'e3a_plan_sha256': E3A_PLAN_SHA, 'e3a_snapshot_sha256': E3A_SNAPSHOT_SHA,
             'e2_snapshot_sha256': E2_SNAPSHOT_SHA, 'd_plan_sha256': D_PLAN_SHA,
             'output_sha256': {k: sha(v) for k, v in sorted(out.items())},
             'candidate_semantic_execution_authorized': False,
             'official_reference_oracle_execution_authorized': False,
             'no_network_no_gemini_no_docker_no_execution': True}
    out['plan_v1.json'] = canonical(index)
    return out


def preflight():
    output = produce()
    report = json.loads(output['official_oracle_readiness_v1_1.json'])
    print('PHASE 2H-E3B READ-ONLY PREFLIGHT: PASS')
    print('Frozen E3A snapshot:', E3A_SNAPSHOT_SHA)
    print('Selected MBPP+ plus-input cases:', report['mbpp_selected_plus_input_cases'])
    print('MBPP+ zero-export-input tasks:', report['mbpp_zero_export_case_task_count'],
          'IDs:', report['mbpp_zero_export_case_task_ids'])
    print('Zero-case tasks have NO verification coverage and will NOT be treated as passing.')
    print('50 tasks; 92 eligible candidates; 3 execution protocols still BLOCKED')
    print('New design SHA256:', sha(output['plan_v1.json']))
    print('No network, Gemini, candidate/reference code, Docker, or scored execution.')


def prepare():
    output = produce()
    V1.new_dir(WORK)
    for name, raw in output.items():
        V1.write_once(WORK/name, raw)
    print('PHASE 2H-E3B WRITE-ONCE BRIDGE: VERIFIED')
    print('Plan SHA256:', sha(output['plan_v1.json']))


def verify():
    output = produce()
    if WORK.is_symlink() or set(p.name for p in WORK.iterdir()) != set(output):
        raise ValueError('E3B write-once artifact inventory mismatch')
    for name, raw in output.items():
        if V1.safe_read(WORK, name) != raw:
            raise ValueError('E3B evidence tampered: ' + name)
    print('PHASE 2H-E3B PREPARED BRIDGE: VERIFIED')
    return output


def review():
    output = verify()
    report = json.loads(output['official_oracle_readiness_v1_1.json'])
    print('Selected MBPP+ case arguments:', report['mbpp_selected_plus_input_cases'])
    print('MBPP+ tasks with special-oracle risk:', report['mbpp_special_oracle_candidate_tasks'])
    print('MBPP+ tasks with zero exported plus cases:', report['mbpp_zero_export_case_task_ids'])
    for ds, row in report['benchmarks'].items():
        print(ds, 'eligible', row['eligible_candidates'], 'tasks', row['selected_tasks'],
              'READY_TO_EXECUTE:', row['ready_to_execute'])
        for blocker in row['blockers']:
            print('  BLOCKER:', blocker)
    print('Natural semantic fault yield: NOT MEASURED. No generated source executed.')


def snapshot_design():
    output = verify()
    files = {RUNNER: V1.safe_read(ROOT, RUNNER)}
    files.update({'results/phase2h/e3b_offline_bridge_v1_1/' + k: v for k, v in output.items()})
    V1.snapshot(SNAPSHOT, KIND, sha(output['plan_v1.json']), files)
    print('PHASE 2H-E3B BRIDGE SNAPSHOT: VERIFIED')


def setup_all():
    preflight()
    prepare()
    review()
    snapshot_design()
    print('PHASE 2H-E3B v1.1 OFFLINE BRIDGE: COMPLETE; EXECUTION NOT AUTHORIZED')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    for x in ('preflight', 'prepare', 'verify', 'review', 'snapshot-design', 'setup-all'):
        g.add_argument('--' + x, action='store_true')
    a = p.parse_args()
    for key, fn in [('preflight', preflight), ('prepare', prepare), ('verify', verify),
                    ('review', review), ('snapshot_design', snapshot_design), ('setup_all', setup_all)]:
        if getattr(a, key.replace('-', '_')):
            fn()
            return


if __name__ == '__main__':
    main()
