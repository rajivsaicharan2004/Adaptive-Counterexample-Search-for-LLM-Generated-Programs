#!/usr/bin/env python3
"""Phase 2H-D v1.1: read-only / write-once, offline unified fault-yield DESIGN.

Four external dataset adapters + custom generators. NO model, candidate, oracle
value, Docker, test, benchmark scoring, or untrusted-source execution. The
existing Phase 2H-C experiment and its sealed 16-program cohort are untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'datasets/phase2h_d_raw_v1'
WORK = ROOT / 'results/phase2h/unified_fault_yield_design_v1_1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_d_unified_design_v1_1'
H2C_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_c_gemini_results_v1'
H2C_MANIFEST_SHA = 'c3a95541534782ea8037cb203d8e51772d2de346b8c8d0aef85c2c4115809ad0'
H2C_PLAN_SHA = 'bd13795faedf1a751cd06e34f64004399fc05e90f163d8dc8fb57d7c63afe1fd'
H2C_INPUT_SHA = 'af4df11787e46fc27577e4d40833887fce9fbcf7da7c1997875d92df7082fc4f'
H2C_RUNNER_SHA = '7e8caa7067839a92063dbf1be2772dccfcf5f86fc4f19896e63328e696099ff4'
GENERATOR_SHA = '9573f4fb1d7a2c32a9365309e73de24f36a1ea59d1b0cb2b8fe60c92cd4c9502'
ORACLE_SHA = '40eb9647e85d514442868de8fcf9da5c5a96e9b56d78aeb652a424fad07b7833'
EXPORTER = 'phase2h_d_dataset_export_v1.py'
REPAIR_EXPORTER = 'phase2h_d_dataset_export_v1_1.py'
ORIGINAL_EXPORTER_SHA = '098f9501ce35a12e9012c2cf9b0c8b36f8c859451d5812ecbc19c457e5556c5b'
REPAIR_EXPORTER_SHA = '7f8879b3e868c32f8fe3bcac279ad5d61a3682fa771cc6a33ce85a16c636f894'
TASKS = ('HumanEval/129','HumanEval/69','HumanEval/112','HumanEval/90',
         'HumanEval/111','HumanEval/74','HumanEval/148','HumanEval/150')
SPECS = {
    'humaneval_plus': ('HumanEval/', 8, 0),
    'mbpp_plus': ('Mbpp/', 20, 5),
    'livecodebench': ('LCB/', 20, 5),
    'bigcodebench_hard': ('BigCodeBench/', 10, 5),
}
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_LINE_BYTES = 1024 * 1024
MAX_TASKS = 500
CUSTOM_PER_TASK = 40
HPLUS_CAP_PER_TASK = 128


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + '\n').encode()


def valid_path(base: Path, rel: str) -> Path:
    if not isinstance(rel, str) or '\\' in rel or '\x00' in rel:
        raise ValueError('Unsafe path')
    pure = PurePosixPath(rel)
    if pure.is_absolute() or not pure.parts or any(p in ('.','..') for p in pure.parts):
        raise ValueError('Unsafe path: ' + rel)
    dst = base.joinpath(*pure.parts)
    if base.is_symlink() or dst.is_symlink() or not dst.resolve().is_relative_to(base.resolve()):
        raise ValueError('Unsafe or symlinked path: ' + rel)
    for parent in dst.parents:
        if parent == base:
            break
        if parent.is_symlink():
            raise ValueError('Symlink parent')
    return dst


def read_file(base: Path, rel: str, hash_value: str | None = None, max_bytes=MAX_FILE_BYTES) -> bytes:
    path = valid_path(base, rel)
    if not path.is_file() or path.stat().st_size > max_bytes:
        raise ValueError('Missing/oversized file: ' + rel)
    raw = path.read_bytes()
    if hash_value is not None and digest(raw) != hash_value:
        raise ValueError('SHA-256 mismatch: ' + rel)
    return raw


def write_once(path: Path, raw: bytes):
    if path.exists() or path.is_symlink() or not path.parent.is_dir() or path.parent.is_symlink():
        raise ValueError('Refusing overwrite/unsafe parent: ' + str(path))
    with path.open('xb') as file:
        file.write(raw)


def strict_json_lines(raw: bytes):
    result = []
    for i, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        if len(line) > MAX_LINE_BYTES:
            raise ValueError(f'Oversized record line: {i}')
        item = json.loads(line)
        if not isinstance(item, dict):
            raise ValueError('Dataset record must be object')
        result.append(item)
        if len(result) > MAX_TASKS:
            raise ValueError('Dataset export is too large for pilot')
    return result


def safe_string(value, field: str, cap=16000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > cap:
        raise ValueError('Missing/oversized field: ' + field)
    return value


def safe_inputs(items, cap=512) -> list:
    if not isinstance(items, list) or len(items) > cap:
        raise ValueError('Invalid test input collection')
    for inp in items:
        if not isinstance(inp, list):
            raise ValueError('Inputs must be JSON lists of positional arguments')
        encoded = canonical(inp)
        if len(encoded) > 65536:
            raise ValueError('Oversized input')
    return items


def norm_record(dataset: str, row: dict) -> dict:
    """Pure parsing only. Never eval test, canonical source, or private tests."""
    if dataset == 'humaneval_plus':
        tid = safe_string(row.get('task_id'), 'task_id', 80)
        if tid not in TASKS:
            raise ValueError('Unexpected HumanEval task')
        return {'task_id': tid, 'prompt': safe_string(row.get('prompt'), 'prompt'),
                'entry_point': safe_string(row.get('entry_point'), 'entry_point', 120),
                'plus_inputs': safe_inputs(row.get('plus_inputs'))}
    if dataset == 'mbpp_plus':
        tid = safe_string(row.get('task_id'), 'task_id', 80)
        if not tid.startswith('Mbpp/') and not tid.startswith('MBPP/'):
            raise ValueError('MBPP task ID prefix mismatch')
        return {'task_id': tid.replace('MBPP/', 'Mbpp/'),
                'prompt': safe_string(row.get('prompt'), 'prompt'),
                'entry_point': safe_string(row.get('entry_point'), 'entry_point', 120),
                'plus_inputs': safe_inputs(row.get('plus_inputs'))}
    if dataset == 'livecodebench':
        tid = safe_string(row.get('question_id'), 'question_id', 160)
        return {'task_id': 'LCB/' + tid, 'prompt': safe_string(row.get('question_content'), 'question_content', 32000),
                'difficulty': row.get('difficulty', ''), 'contest_date': row.get('contest_date', ''),
                'platform': row.get('platform', ''), 'starter_code': row.get('starter_code', '') or ''}
    if dataset == 'bigcodebench_hard':
        tid = safe_string(row.get('task_id'), 'task_id', 100)
        if not tid.startswith('BigCodeBench/'):
            raise ValueError('BigCodeBench ID mismatch')
        return {'task_id': tid, 'prompt': safe_string(row.get('instruct_prompt'), 'instruct_prompt', 32000),
                'entry_point': safe_string(row.get('entry_point'), 'entry_point', 120),
                'libraries': row.get('libs', '')}
    raise ValueError('Unknown benchmark')


def read_sources() -> dict:
    if RAW.is_symlink() or (RAW.parent.exists() and RAW.parent.is_symlink()) or not RAW.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Unsafe dataset export folder')
    results = {}
    exporter_hashes = {
        'humaneval_plus': ORIGINAL_EXPORTER_SHA, 'mbpp_plus': ORIGINAL_EXPORTER_SHA,
        'livecodebench': REPAIR_EXPORTER_SHA, 'bigcodebench_hard': REPAIR_EXPORTER_SHA,
    }
    read_file(ROOT, EXPORTER, ORIGINAL_EXPORTER_SHA)
    read_file(ROOT, REPAIR_EXPORTER, REPAIR_EXPORTER_SHA)
    for dataset in SPECS:
        data_path = dataset + '.jsonl'
        raw = read_file(RAW, data_path)
        sidecar = json.loads(read_file(RAW, dataset + '.provenance.json'))
        if (sidecar.get('record_type') != ('PHASE2HD_EXPORT_PROVENANCE_V1' if dataset in ('humaneval_plus','mbpp_plus') else 'PHASE2HD_EXPORT_PROVENANCE_V1_1')
                or sidecar.get('dataset') != dataset or sidecar.get('data_sha256') != digest(raw)
                or sidecar.get('exporter_sha256') != exporter_hashes[dataset]
                or not safe_string(sidecar.get('resolved_revision'), 'resolved_revision', 120)):
            raise ValueError('Invalid/unsigned export provenance: ' + dataset)
        revision = sidecar['resolved_revision']
        if dataset in ('livecodebench', 'bigcodebench_hard'):
            if len(revision) != 40 or any(c not in '0123456789abcdef' for c in revision):
                raise ValueError('Hugging Face export must pin exact dataset commit SHA: ' + dataset)
        rows = [norm_record(dataset, item) for item in strict_json_lines(raw)]
        count = len(rows)
        if sidecar.get('row_count') != count:
            raise ValueError('Export count changed: ' + dataset)
        ids = [x['task_id'] for x in rows]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate task IDs: ' + dataset)
        dev_count, reserve = SPECS[dataset][1:]
        if count < dev_count + reserve:
            raise ValueError(f'Not enough tasks for {dataset}: {count}, need {dev_count+reserve}')
        results[dataset] = {'records': rows, 'data_sha256': digest(raw),
                            'provenance_sha256': digest(read_file(RAW, dataset + '.provenance.json')),
                            'provenance': sidecar}
    return results


def verify_prior() -> dict:
    read_file(ROOT, 'phase2h_c_guarded_verify_v1.py', H2C_RUNNER_SHA)
    read_file(ROOT, 'phase2g_d_generators_v1.py', GENERATOR_SHA)
    read_file(ROOT, 'phase2f_oracles_v1.py', ORACLE_SHA)
    read_file(ROOT, 'results/phase2h/verification_gemini_v1/plan_v1.json', H2C_PLAN_SHA)
    prior_inputs = json.loads(read_file(ROOT, 'results/phase2h/verification_gemini_v1/inputs_v1.json', H2C_INPUT_SHA))
    manifest = json.loads(read_file(H2C_SNAPSHOT, 'SNAPSHOT_MANIFEST.json', H2C_MANIFEST_SHA))
    inventory = manifest.get('source_sha256')
    if (manifest.get('record_type') != 'PHASE2H_C_GUARDED_RESULTS_SNAPSHOT_V1' or
            manifest.get('plan_sha256') != H2C_PLAN_SHA or
            manifest.get('source_count') != 37 or not isinstance(inventory, dict) or len(inventory) != 37):
        raise ValueError('Phase 2H-C frozen snapshot does not match')
    for rel, value in inventory.items():
        read_file(H2C_SNAPSHOT, rel, value)
        read_file(ROOT, rel, value)
    reports = 0
    for i in range(1, 17):
        rel = f'results/phase2h/verification_gemini_v1/attempts/PH2HG-{i:03}/result_v1.json'
        report = json.loads(read_file(ROOT, rel))
        if report.get('status') != 'no_failure_detected_in_128_cases' or report.get('candidate_calls') != 128:
            raise ValueError('Prior Phase 2H-C result altered')
        reports += 1
    if set(prior_inputs.get('tasks', {})) != set(TASKS):
        raise ValueError('Prior input task scope changed')
    return {'phase2hc_results_snapshot_sha256': H2C_MANIFEST_SHA,
            'phase2hc_plan_sha256': H2C_PLAN_SHA, 'prior_reports': reports,
            'prior_inputs': prior_inputs}


def key_for(args) -> str:
    return json.dumps(args, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)



def metamorphic_pair(task: str, rng: random.Random, G) -> tuple[list, list, str]:
    """Pure proposed metamorphic relation; must be oracle-reviewed before use."""
    if task == 'HumanEval/129':
        original = G.reference_random(task, rng)
        grid, k = original
        n = len(grid)
        rotated = [[grid[n - j - 1][i] for j in range(n)] for i in range(n)]
        derived = [rotated, k]
        relation = 'equal_result_under_grid_rotation'
    elif task == 'HumanEval/69':
        a, b = rng.sample(range(1, 101), 2)
        original = [[a, b, a]]
        derived = [[a, a, b]]
        relation = 'equal_result_under_list_permutation'
    elif task == 'HumanEval/112':
        s = ''.join(rng.choice('abcxyz') for _ in range(rng.randint(1, 30)))
        original = [s, 'ab']
        derived = [s, 'ba']
        relation = 'equal_result_under_delete_set_permutation'
    elif task == 'HumanEval/90':
        a, b = rng.sample(range(-100, 101), 2)
        original = [[a, b]]
        derived = [[b, a]]
        relation = 'equal_result_under_list_permutation'
    elif task == 'HumanEval/111':
        a, b = rng.sample('abcdefghijklmnopqrstuvwxyz', 2)
        original = [f'{a} {b} {a}']
        derived = [f'{a} {a} {b}']
        relation = 'equal_histogram_under_token_permutation'
    elif task == 'HumanEval/74':
        a = ''.join(rng.choice('abcxyz') for _ in range(rng.randint(1, 5)))
        b = 'q' * (len(a) + rng.randint(2, 10))
        original = [[a], [b, '']]
        derived = [[a], ['', b]]
        relation = 'same_shorter_list_when_other_list_permuted'
    elif task == 'HumanEval/148':
        a, b = rng.sample(G.PLANETS, 2)
        original = [a, b]
        derived = [b, a]
        relation = 'equal_result_under_swapped_planet_endpoints'
    elif task == 'HumanEval/150':
        n = rng.randint(0, 10000)
        x, y = rng.randint(-999, 999), rng.randint(-999, 999)
        original = [n, x, y]
        derived = [n, x + 1, y + 1]
        relation = 'derived_result_equals_original_plus_one'
    else:
        raise KeyError(task)
    if not G.is_valid(task, original) or not G.is_valid(task, derived) or key_for(original) == key_for(derived):
        raise ValueError('Invalid or identity metamorphic relation')
    return original, derived, relation


def custom_cases(prior: dict, excluded_hplus: dict) -> dict:
    """40 development records/task (8 paired), disjoint from prior and H+."""
    import phase2g_d_generators_v1 as G  # trusted, exact source hash already checked
    out = {}
    for task in TASKS:
        rng = random.Random(73202026 + int(task.split('/')[-1]))
        seen = {key_for(x['args']) for x in prior['prior_inputs']['tasks'][task]}
        seen.update(key_for(args) for args in excluded_hplus[task])
        rows = []
        for family in ('reference_random', 'boundary', 'mutation', 'property_based', 'metamorphic'):
            for _ in range(8):
                for _attempt in range(30000):
                    if family == 'reference_random':
                        if task == 'HumanEval/148':
                            args = [f'Unknown{rng.randrange(10**14):014d}', rng.choice(G.PLANETS)]
                        else:
                            args = G.reference_random(task, rng)
                        category = 'grammar_random'
                    elif family == 'property_based':
                        args = G.reference_random(task, rng) if task != 'HumanEval/148' else [
                            f'Unknown{rng.randrange(10**14):014d}', rng.choice(G.PLANETS)]
                        category = 'property_based_domain_validity'
                    elif family == 'metamorphic':
                        args, derived, relation = metamorphic_pair(task, rng, G)
                        category = 'proposed_metamorphic_pair'
                        if key_for(derived) in seen:
                            continue
                    elif family == 'boundary':
                        label, args = G.boundary_case(task, rng)
                        if not G.boundary_property(task, label, args):
                            raise ValueError('Boundary category metadata not satisfied')
                        category = 'boundary:' + label
                    else:
                        if task == 'HumanEval/148':
                            baseline = [f'Unknown{rng.randrange(10**14):014d}', rng.choice(G.PLANETS)]
                        else:
                            baseline = G.reference_random(task, rng)
                        args = G.mutate_valid(task, baseline, rng)
                        if key_for(args) == key_for(baseline):
                            continue  # Do not label an unchanged sample as a mutation.
                        category = 'valid_mutation'
                    if G.is_valid(task, args) and key_for(args) not in seen:
                        seen.add(key_for(args))
                        break
                else:
                    raise ValueError('Custom generation exhausted for ' + task + '/' + family)
                record = {'id': 'PH2HD_' + str(task.split('/')[-1]) + '_' + str(len(rows)+1).zfill(3),
                          'family': category, 'args': args}
                if family == 'property_based':
                    record['domain_property_checked'] = True
                if family == 'metamorphic':
                    seen.add(key_for(derived))
                    record.update({'derived_args': derived, 'proposed_relation': relation,
                                   'relation_requires_separate_oracle_review': True})
                rows.append(record)
        out[task] = rows
    return out


def build_design(sources: dict, prior: dict) -> tuple[dict, dict]:
    manifest = {'record_type': 'PHASE2HD_UNIFIED_MULTI_BENCHMARK_DESIGN_V1_1',
                'no_api_calls': True, 'no_candidate_oracle_or_docker_execution': True,
                'development_only': True, 'scored_evaluation_authorized': False,
                'acquisition_authorized': False, 'candidate_execution_authorized': False,
                'source_cohort': '16_gemini_v2_frozen_no_fault_detected',
                'source_exporter_policy': 'v1 preserved for EvalPlus exports; v1_1 approved for 2 HF Parquet exports',
                'phase2hc_results_snapshot_sha256': H2C_MANIFEST_SHA,
                'benchmarks': {}, 'planned_new_gemini_requests': 100,
                'request_budget_note': 'At most 2 per 50 DEV tasks; proposed only, no approval.',
                'selection_policy': 'SHA256(task_id) rank over exported subset; subset export may have first-N/temporal bias',
                'holdout_policy': 'Do not acquire/execute reserved tasks in development; not an independent blind benchmark.',
                'execution_adapter_status': {
                    'humaneval_plus': 'compatible_inputs_only_subject_to_contract_review_and_fresh_docker_authorization',
                    'mbpp_plus': 'not_authorized_new_task_oracles_and_guarded_execution_needed',
                    'livecodebench': 'not_authorized_stdin_stdout_or_solution_class_runner_required',
                    'bigcodebench_hard': 'not_authorized_dependency_pinned_docker_runner_required',
                    'custom': 'compatible_inputs_only_subject_to_new_approval'},
                'limitations': [
                    'HumanEval+ is publicly known and may overlap model pretraining or prior development.',
                    'Original 16 Gemini solutions passed only 128 finite screening inputs each.',
                    'Existing handwritten dual oracles are self-reviewed, not independent external agreement.',
                    'External plus-input contracts may differ from frozen development domain; filtered cases are not benchmarks.',
                    'Selection from exporter-limited dataset is nonrepresentative; report per-dataset recruitment bias.',
                    'No private/hidden test cases or canonical solutions are included in new Gemini prompts.',
                    'Never treat screened cases or discovered witnesses as blind held-out search tests.',
                    'No single executor can safely evaluate all four benchmark formats without further engineering.'
                ]}
    sealed = {'record_type': 'PHASE2HD_SEQUESTERED_DEVELOPMENT_INPUTS_V1_1',
              'not_for_future_scored_search': True, 'humaneval_plus': {}, 'custom': {}}
    # HumanEval: only compatible, nonduplicate external inputs. Keep off generation manifests.
    import phase2g_d_generators_v1 as G
    h = {x['task_id']: x for x in sources['humaneval_plus']['records']}
    if set(h) != set(TASKS):
        raise ValueError('HumanEval+ export must contain exact original eight tasks')
    external_full = {}
    for task in TASKS:
        cases = h[task]['plus_inputs']
        external_full[task] = cases
        prior_keys = {key_for(item['args']) for item in prior['prior_inputs']['tasks'][task]}
        seen = set(prior_keys)
        accepted = []
        invalid = 0
        redundant = 0
        for args in cases:
            if not G.is_valid(task, args):
                invalid += 1
                continue
            key = key_for(args)
            if key in seen:
                redundant += 1
                continue
            seen.add(key)
            accepted.append(args)
        # Fixed SHA-order subset rather than first-N; does not claim to be random over full dataset.
        selected = sorted(accepted, key=lambda item: digest(canonical(item)))[:HPLUS_CAP_PER_TASK]
        sealed['humaneval_plus'][task] = [{'args': args, 'source': 'EvalPlus_plus_input',
                                            'id': f'PH2HD_HP_{task.split("/")[-1]}_{idx:03d}'}
                                           for idx, args in enumerate(selected, 1)]
        manifest['benchmarks'].setdefault('humaneval_plus', {'tasks': {}, 'data_sha256': sources['humaneval_plus']['data_sha256'],
                        'provenance_sha256': sources['humaneval_plus']['provenance_sha256']})['tasks'][task] = {
            'source_plus_input_count': len(cases), 'contract_invalid_excluded': invalid,
            'duplicate_or_prior_screen_excluded': redundant, 'compatible_distinct_pool': len(accepted),
            'selected_for_future_screening': len(selected), 'screening_authorized': False}
    sealed['custom'] = custom_cases(prior, external_full)
    manifest['benchmarks']['custom'] = {'generator_sha256': GENERATOR_SHA,
                                        'records_per_task': CUSTOM_PER_TASK, 'metamorphic_derived_inputs_per_task': 8,
                                        'families_per_task': {'grammar_random': 8, 'boundary': 8, 'valid_mutation': 8,
                                            'property_based_domain_validity': 8, 'proposed_metamorphic_pair': 8},
                                        'screening_authorized': False}
    for dataset in ('mbpp_plus', 'livecodebench', 'bigcodebench_hard'):
        rows = sources[dataset]['records']
        ordered = sorted(rows, key=lambda row: digest(row['task_id'].encode()))
        n, reserve = SPECS[dataset][1:]
        dev, holdout = ordered[:n], ordered[n:n+reserve]
        if len(dev) != n or len(holdout) != reserve:
            raise ValueError('Insufficient tasks')
        task_rows = []
        for row in dev:
            # Prompts only: no test inputs, reference solutions, private tests or oracle labels.
            small = {'task_id': row['task_id'], 'prompt': row['prompt'],
                     'prompt_sha256': digest(row['prompt'].encode()),
                     'phase': 'DEVELOPMENT_ONLY', 'generation_authorized': False}
            if dataset == 'mbpp_plus':
                small['entry_point'] = row['entry_point']
            elif dataset == 'livecodebench':
                small.update({'starter_code': row['starter_code'], 'difficulty': row['difficulty'],
                              'contest_date': row['contest_date'], 'platform': row['platform']})
            else:
                small.update({'entry_point': row['entry_point'], 'libraries': row['libraries']})
            task_rows.append(small)
        manifest['benchmarks'][dataset] = {
            'data_sha256': sources[dataset]['data_sha256'],
            'provenance_sha256': sources[dataset]['provenance_sha256'],
            'available_exported_tasks': len(rows),
            'development_tasks': task_rows, 'reserved_unseen_count': reserve,
            'reserved_ids_sha256': digest(canonical([x['task_id'] for x in holdout])),
            'planned_model_requests_per_development_task': 2,
            'generation_authorized': False,
            'execution_authorized': False,
        }
    return manifest, sealed


def preflight(require_sources=False):
    prior = verify_prior()
    print('PHASE 2H-D PREDECESSOR INTEGRITY: PASS')
    print('Phase 2H-C results snapshot SHA256:', H2C_MANIFEST_SHA)
    print('Prior guarded reports:', prior['prior_reports'])
    for name in SPECS:
        data = RAW / (name + '.jsonl')
        prov = RAW / (name + '.provenance.json')
        print(name + ':', 'AVAILABLE' if data.is_file() and prov.is_file() else 'NOT YET EXPORTED')
    if require_sources:
        sources = read_sources()
        print('External exports pinned/validated:', len(sources))
        return sources, prior
    print('No network, model, Docker, oracle labeling, candidate execution, or writes.')
    return prior


def prepare():
    if WORK.exists() or WORK.is_symlink():
        raise ValueError('Write-once work directory already exists')
    sources, prior = preflight(require_sources=True)
    manifest, sealed = build_design(sources, prior)
    sealed_raw = canonical(sealed)
    manifest['sequestered_input_sha256'] = digest(sealed_raw)
    manifest['source_file_shas'] = {name: {'data': info['data_sha256'],
                'provenance': info['provenance_sha256']} for name, info in sources.items()}
    WORK.mkdir(parents=True, exist_ok=False)
    write_once(WORK / 'sequestered_development_inputs_v1.json', sealed_raw)
    write_once(WORK / 'unified_plan_v1.json', canonical(manifest))
    print('PHASE 2H-D UNIFIED DESIGN: PREPARED')
    print('Plan SHA256:', digest(canonical(manifest)))
    print('Sequestered inputs SHA256:', digest(sealed_raw))
    print('Proposed Gemini calls: 100 (NOT AUTHORIZED)')
    print('No generation, candidate/oracle/Docker execution.')


def verify_design() -> tuple[dict, dict, str]:
    sources, prior = preflight(require_sources=True)
    expected_plan, sealed = build_design(sources, prior)
    sealed_raw = canonical(sealed)
    expected_plan['sequestered_input_sha256'] = digest(sealed_raw)
    expected_plan['source_file_shas'] = {name: {'data': info['data_sha256'],
                'provenance': info['provenance_sha256']} for name, info in sources.items()}
    plan_raw = read_file(WORK, 'unified_plan_v1.json')
    if plan_raw != canonical(expected_plan) or read_file(WORK, 'sequestered_development_inputs_v1.json') != sealed_raw:
        raise ValueError('Frozen unified design differs from rederived source evidence')
    return expected_plan, sealed, digest(plan_raw)


def report():
    plan, sealed, plan_sha = verify_design()
    print('PHASE 2H-D UNIFIED OFFLINE REPORT: PASS')
    print('Plan SHA256:', plan_sha)
    print('Prior Gemini candidates:', 16)
    for key in ('humaneval_plus','mbpp_plus','livecodebench','bigcodebench_hard','custom'):
        section = plan['benchmarks'][key]
        if key == 'humaneval_plus':
            total = sum(r['selected_for_future_screening'] for r in section['tasks'].values())
            print(key + ': 8 tasks; compatible external inputs selected =', total)
        elif key == 'custom':
            print(key + ': 8 tasks x 40 =', sum(len(v) for v in sealed['custom'].values()), 'development inputs')
        else:
            print(key + ':', len(section['development_tasks']), 'development tasks,', section['reserved_unseen_count'], 'reserved')
    print('Future Gemini acquisitions: proposed only; authorization: NO')
    print('Future Docker executions: proposed only; authorization: NO')
    print('No code generation, oracles, candidate execution or benchmark scoring.')


def snapshot_design():
    plan, sealed, plan_sha = verify_design()
    if SNAPSHOT.exists() or SNAPSHOT.is_symlink() or SNAPSHOT.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Snapshot already exists or unsafe destination')
    inventory = {
        'phase2h_d_unified_design_v1.py': read_file(ROOT, 'phase2h_d_unified_design_v1.py'),
        'phase2h_d_unified_design_v1_1.py': read_file(ROOT, 'phase2h_d_unified_design_v1_1.py'),
        REPAIR_EXPORTER: read_file(ROOT, REPAIR_EXPORTER, REPAIR_EXPORTER_SHA),
        EXPORTER: read_file(ROOT, EXPORTER),
        'results/phase2h/unified_fault_yield_design_v1_1/unified_plan_v1.json': read_file(WORK, 'unified_plan_v1.json'),
        'results/phase2h/unified_fault_yield_design_v1_1/sequestered_development_inputs_v1.json':
            read_file(WORK, 'sequestered_development_inputs_v1.json'),
    }
    for ds in SPECS:
        for extension in ('.jsonl', '.provenance.json'):
            rel = f'datasets/phase2h_d_raw_v1/{ds}{extension}'
            inventory[rel] = read_file(ROOT, rel)
    SNAPSHOT.mkdir(parents=True, exist_ok=False)
    mapping = {}
    for rel, raw in sorted(inventory.items()):
        loc = valid_path(SNAPSHOT, rel)
        loc.parent.mkdir(parents=True, exist_ok=True)
        write_once(loc, raw)
        mapping[rel] = digest(raw)
    manifest = {'record_type': 'PHASE2HD_UNIFIED_DESIGN_SNAPSHOT_V1_1', 'plan_sha256': plan_sha,
                'source_sha256': mapping, 'source_count': len(mapping),
                'local_copy_not_immutable_or_off_device': True,
                'authorization_for_any_model_or_docker_execution': False}
    raw = canonical(manifest)
    write_once(SNAPSHOT / 'SNAPSHOT_MANIFEST.json', raw)
    for rel, hash_value in mapping.items():
        read_file(SNAPSHOT, rel, hash_value)
        read_file(ROOT, rel, hash_value)
    print('PHASE 2H-D UNIFIED DESIGN SNAPSHOT: VERIFIED')
    print('Plan SHA256:', plan_sha)
    print('Snapshot manifest SHA256:', digest(raw))
    print('Evidence files:', len(mapping))
    print('Location:', SNAPSHOT)
    print('No Gemini, Docker, candidate or oracle execution.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    for name in ('preflight','prepare','verify','report','snapshot-design'):
        actions.add_argument('--' + name, action='store_true')
    args = parser.parse_args()
    if args.preflight:
        preflight()
    elif args.prepare:
        prepare()
    elif args.verify:
        _, _, plan_sha = verify_design()
        print('PHASE 2H-D UNIFIED DESIGN VERIFICATION: PASS')
        print('Plan SHA256:', plan_sha)
    elif args.report:
        report()
    else:
        snapshot_design()


if __name__ == '__main__':
    main()
