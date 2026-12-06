#!/usr/bin/env python3
"""Phase 2H-E1: frozen, development-only HumanEval+ and custom fault screening.

Design commands NEVER execute Gemini candidates or Docker. Candidate execution is
explicitly authorized, source-pinned, sequential and guarded through Phase2A.
No model API calls, V3/V4 access, scored search or claims of independent review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'results/phase2h/e1_fault_yield_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e1_fault_yield_design_v1'
RESULTS_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e1_fault_yield_results_v1'
D_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_d_unified_design_v1_1'
D_MANIFEST_SHA = 'ebba95133a2d5fa8b63cd16b54017533891402db499e0a61b241b11c529b6e85'
D_PLAN_SHA = 'e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0'
D_INPUTS_SHA = '1b9d8bac21aded71709c352c497c93a88c927af93761830bf1e1d2f07ad58eb4'
D_SCRIPT_SHA = '853db84c8d5d091e6ca708e47ab7c1efda0a828b034457f010850b98bfb7ecf3'
ORACLE_SHA = '40eb9647e85d514442868de8fcf9da5c5a96e9b56d78aeb652a424fad07b7833'
GENERATOR_SHA = '9573f4fb1d7a2c32a9365309e73de24f36a1ea59d1b0cb2b8fe60c92cd4c9502'
H2C_RUNNER_SHA = '7e8caa7067839a92063dbf1be2772dccfcf5f86fc4f19896e63328e696099ff4'
EXECUTOR_SHA = '3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c'
H2C_PLAN_SHA = 'bd13795faedf1a751cd06e34f64004399fc05e90f163d8dc8fb57d7c63afe1fd'
TASKS = ('HumanEval/129','HumanEval/69','HumanEval/112','HumanEval/90',
         'HumanEval/111','HumanEval/74','HumanEval/148','HumanEval/150')
TOTAL_HPLUS = 886
TOTAL_CUSTOM_BASE = 320
TOTAL_METAMORPHIC_DERIVED = 64
TOTAL_CASES = TOTAL_HPLUS + TOTAL_CUSTOM_BASE + TOTAL_METAMORPHIC_DERIVED
MAX_SCREENING = 2 * TOTAL_CASES
MAX_REPLAY = 16
MAX_CALLS = MAX_SCREENING + MAX_REPLAY
BATCH = 8
CONFIRMATION = f'AUTHORIZE PHASE 2H-E1 {MAX_CALLS} GUARDED CASE CALLS'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + '\n').encode()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def checked(root: Path, rel: str, expected: str | None = None, limit: int = 32_000_000) -> bytes:
    from pathlib import PurePosixPath
    if not isinstance(rel, str) or not rel or '\\' in rel or '\x00' in rel:
        raise ValueError('Unsafe path')
    pure = PurePosixPath(rel)
    if pure.is_absolute() or any(p in ('.', '..') for p in pure.parts):
        raise ValueError('Unsafe relative path')
    path = root.joinpath(*pure.parts)
    if (root.is_symlink() or path.is_symlink() or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve()) or path.stat().st_size > limit):
        raise ValueError('Missing/unsafe/oversized file: ' + str(path))
    for parent in path.parents:
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError('Symlinked parent: ' + str(parent))
    raw = path.read_bytes()
    if expected and sha(raw) != expected:
        raise ValueError('SHA mismatch: ' + str(path))
    return raw


def write_once(path: Path, raw: bytes) -> None:
    if path.is_symlink() or not path.parent.is_dir() or path.parent.is_symlink():
        raise ValueError('Unsafe output directory')
    with path.open('xb') as fp:
        fp.write(raw)


def new_dir(path: Path) -> None:
    if path.exists() or path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Existing/unsafe output directory: ' + str(path))
    path.mkdir(parents=True, exist_ok=False)


def verify_d_snapshot() -> None:
    record = json.loads(checked(D_SNAPSHOT, 'SNAPSHOT_MANIFEST.json', D_MANIFEST_SHA))
    items = record.get('source_sha256')
    if (record.get('record_type') != 'PHASE2HD_UNIFIED_DESIGN_SNAPSHOT_V1_1'
            or record.get('plan_sha256') != D_PLAN_SHA or record.get('source_count') != 14
            or not isinstance(items, dict) or len(items) != 14):
        raise ValueError('Wrong predecessor design snapshot manifest')
    for rel, expected in items.items():
        checked(D_SNAPSHOT, rel, expected)
        checked(ROOT, rel, expected)
    if sha(checked(ROOT, 'phase2h_d_unified_design_v1_1.py', D_SCRIPT_SHA)) != D_SCRIPT_SHA:
        raise ValueError('Predecessor code changed')


def verify_predecessors():
    checked(ROOT, 'phase2h_d_unified_design_v1_1.py', D_SCRIPT_SHA)
    checked(ROOT, 'phase2h_c_guarded_verify_v1.py', H2C_RUNNER_SHA)
    checked(ROOT, 'phase2f_oracles_v1.py', ORACLE_SHA)
    checked(ROOT, 'phase2g_d_generators_v1.py', GENERATOR_SHA)
    checked(ROOT, 'phase2a_validator.py', EXECUTOR_SHA)
    verify_d_snapshot()
    import phase2h_d_unified_design_v1_1 as D  # trusted, hash pinned
    plan, sealed, hash_plan = D.verify_design()
    if hash_plan != D_PLAN_SHA or sha(canonical(sealed)) != D_INPUTS_SHA:
        raise ValueError('Frozen predecessor design changed')
    if (plan.get('acquisition_authorized') is not False or plan.get('candidate_execution_authorized') is not False
            or plan.get('scored_evaluation_authorized') is not False):
        raise ValueError('Predecessor scope changed')
    old = json.loads(checked(ROOT, 'results/phase2h/verification_gemini_v1/plan_v1.json', H2C_PLAN_SHA))
    candidates = old.get('candidates')
    if not isinstance(candidates, list) or len(candidates) != 16:
        raise ValueError('Expected 16 frozen Gemini candidates')
    for i, c in enumerate(candidates):
        if (c.get('task_id') != TASKS[i // 2]
                or c.get('attempt_id') != f'PH2HG-{i+1:03d}'
                or not isinstance(c.get('source_sha256'), str)):
            raise ValueError('Frozen candidate ordering changed')
        source = checked(ROOT, c['source_relative_path'], c['source_sha256'], limit=128_000)
        import phase2h_c_guarded_verify_v1 as C
        C.static_candidate(source, c['entry_point'], c['arity'])
    return plan, sealed, candidates


def key(args) -> str:
    return json.dumps(args, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':'))


def construct_cases(sealed: dict, O) -> dict:
    if sealed.get('record_type') != 'PHASE2HD_SEQUESTERED_DEVELOPMENT_INPUTS_V1_1':
        raise ValueError('Wrong predecessor input record')
    if set(sealed['humaneval_plus']) != set(TASKS) or set(sealed['custom']) != set(TASKS):
        raise ValueError('Input task scope changed')
    counts = Counter()
    task_rows = {}
    for task in TASKS:
        seen = set()
        cases = []
        for row in sealed['humaneval_plus'][task]:
            cases.append({'id': row['id'], 'args': row['args'], 'source': 'humaneval_plus',
                          'family': 'external_compatible'})
        for row in sealed['custom'][task]:
            cases.append({'id': row['id'], 'args': row['args'], 'source': 'custom',
                          'family': row['family']})
            if 'derived_args' in row:
                if row.get('relation_requires_separate_oracle_review') is not True:
                    raise ValueError('Missing proposed relation review warning')
                cases.append({'id': row['id'] + '_D', 'args': row['derived_args'],
                              'source': 'custom', 'family': 'metamorphic_derived',
                              'parent_id': row['id'], 'proposed_relation': row['proposed_relation']})
        for row in cases:
            O.check_args(task, row['args'])  # domain check only, no oracle output
            k = key(row['args'])
            if k in seen or len(k) > 65536:
                raise ValueError('Duplicate or oversized screening input for ' + task)
            seen.add(k)
            counts[row['source']] += 1
            counts[row['family']] += 1
        if len(sealed['custom'][task]) != 40 or sum('derived_args' in r for r in sealed['custom'][task]) != 8:
            raise ValueError('Custom source/derivation count drift')
        task_rows[task] = cases
    if (counts['humaneval_plus'] != TOTAL_HPLUS or counts['custom'] != TOTAL_CUSTOM_BASE + TOTAL_METAMORPHIC_DERIVED
            or counts['metamorphic_derived'] != TOTAL_METAMORPHIC_DERIVED
            or sum(len(v) for v in task_rows.values()) != TOTAL_CASES):
        raise ValueError('Frozen fault-yield case budget changed')
    return {'record_type': 'PHASE2H_E1_DEVELOPMENT_SCREENING_INPUTS_V1',
            'not_for_future_scored_search': True, 'prior_sources': ['Phase2HD_v1_1_sequestered_inputs'],
            'tasks': task_rows, 'total_unique_cases': TOTAL_CASES,
            'hplus_cases': TOTAL_HPLUS, 'custom_base': TOTAL_CUSTOM_BASE,
            'custom_derived': TOTAL_METAMORPHIC_DERIVED}


def plan_from(candidates: list, input_sha: str) -> dict:
    return {'record_type': 'PHASE2H_E1_FAULT_YIELD_GUARDED_DESIGN_V1',
            'predecessor_design_snapshot_sha256': D_MANIFEST_SHA,
            'predecessor_plan_sha256': D_PLAN_SHA, 'predecessor_inputs_sha256': D_INPUTS_SHA,
            'previous_16_candidate_screening': 'PHASE2H_C_NO_FAULT_DETECTED_128_CASES',
            'oracle_sha256': ORACLE_SHA, 'executor_sha256': EXECUTOR_SHA,
            'input_sha256': input_sha, 'candidates': candidates,
            'total_unique_cases': TOTAL_CASES, 'total_screening_calls': MAX_SCREENING,
            'max_replay_calls': MAX_REPLAY, 'max_total_docker_case_calls': MAX_CALLS,
            'docker_batch_size': BATCH, 'candidate_parallelism': 1,
            'development_only': True, 'generation_authorized': False,
            'guarded_execution_authorized_by_design': False,
            'scored_search_authorized': False, 'heldout_authorized': False,
            'metamorphic_relations_automatically_assumed': False,
            'manual_contract_review_still_needed': True,
            'result_policies': ['Record all error outcomes', 'Never count runtime errors as semantic mismatches',
                'Replay first semantic mismatch once only', 'No retry if reservation ambiguous',
                'Stratify fault yield by test origin; faults not heldout',
                'All source data and candidate code are untrusted; execute only in pinned hardened Docker'],
            'limitations': ['HumanEval+ tests may overlap public pretraining and prior development.',
                'Sources are filtered to the frozen domains, not the complete external benchmark.',
                'Oracles are AI-assisted self-reviewed; not independently audited.',
                'Finite tests and no detected fault are not correctness proofs.',
                'Discovered witnesses must be withheld from future scored adaptive search.',
                'Task-specific selection and public benchmark exposure can bias measured fault yield.',
                'Docker isolation lowers risk but cannot guarantee complete containment.']}


def prepare():
    if WORK.exists() or WORK.is_symlink():
        raise ValueError('Write-once design already prepared')
    _d, sealed, candidates = verify_predecessors()
    checked(ROOT, 'phase2f_oracles_v1.py', ORACLE_SHA)
    import phase2f_oracles_v1 as O
    inputs = canonical(construct_cases(sealed, O))
    plan = canonical(plan_from(candidates, sha(inputs)))
    new_dir(WORK)
    write_once(WORK/'inputs_v1.json', inputs)
    write_once(WORK/'plan_v1.json', plan)
    print('PHASE 2H-E1 DESIGN: PREPARED')
    print('Selected unique inputs:', TOTAL_CASES, '(HumanEval+ 886, custom 320 + 64 derived)')
    print('Inputs SHA256:', sha(inputs))
    print('Plan SHA256:', sha(plan))
    print('Execution permission: NOT GRANTED; no model, oracle output or Docker calls.')


def verify_design() -> tuple[dict, dict, str]:
    _, sealed, candidates = verify_predecessors()
    checked(ROOT, 'phase2f_oracles_v1.py', ORACLE_SHA)
    import phase2f_oracles_v1 as O
    expected_inputs = canonical(construct_cases(sealed, O))
    inputs_raw = checked(WORK, 'inputs_v1.json')
    if expected_inputs != inputs_raw:
        raise ValueError('Prepared inputs differ from predecessor record')
    expected_plan = canonical(plan_from(candidates, sha(inputs_raw)))
    plan_raw = checked(WORK, 'plan_v1.json')
    if expected_plan != plan_raw:
        raise ValueError('Prepared plan changed')
    return json.loads(plan_raw), json.loads(inputs_raw), sha(plan_raw)


def snapshot(destination: Path, items: dict, kind: str, plan_sha: str) -> str:
    if destination.exists() or destination.is_symlink() or destination.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Snapshot location exists or is inside active repo')
    new_dir(destination)
    mapping = {}
    for rel, raw in sorted(items.items()):
        from pathlib import PurePosixPath
        path = destination.joinpath(*PurePosixPath(rel).parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_once(path, raw)
        mapping[rel] = sha(raw)
    manifest = canonical({'record_type': kind, 'plan_sha256': plan_sha,
                          'source_sha256': mapping, 'source_count': len(mapping),
                          'local_evidence_copy_not_immutable_or_off_device': True})
    write_once(destination/'SNAPSHOT_MANIFEST.json', manifest)
    validate_snapshot(destination, kind, plan_sha)
    print('Snapshot inventory files:', len(mapping))
    print('Snapshot manifest SHA256:', sha(manifest))
    print('Location:', destination)
    return sha(manifest)


def validate_snapshot(destination: Path, kind: str, plan_sha: str) -> str:
    raw = checked(destination, 'SNAPSHOT_MANIFEST.json')
    m = json.loads(raw)
    if (m.get('record_type') != kind or m.get('plan_sha256') != plan_sha
            or not isinstance(m.get('source_sha256'), dict)
            or m.get('source_count') != len(m['source_sha256'])):
        raise ValueError('Snapshot metadata changed')
    for rel, h in m['source_sha256'].items():
        checked(ROOT, rel, h)
        checked(destination, rel, h)
    return sha(raw)


def snapshot_design():
    plan, inputs, psha = verify_design()
    inventory = {
        'phase2h_e1_fault_yield_v1.py': checked(ROOT, 'phase2h_e1_fault_yield_v1.py'),
        'phase2h_d_unified_design_v1_1.py': checked(ROOT, 'phase2h_d_unified_design_v1_1.py', D_SCRIPT_SHA),
        'phase2h_c_guarded_verify_v1.py': checked(ROOT, 'phase2h_c_guarded_verify_v1.py', H2C_RUNNER_SHA),
        'phase2f_oracles_v1.py': checked(ROOT, 'phase2f_oracles_v1.py', ORACLE_SHA),
        'phase2a_validator.py': checked(ROOT, 'phase2a_validator.py', EXECUTOR_SHA),
        'results/phase2h/e1_fault_yield_v1/plan_v1.json': checked(WORK, 'plan_v1.json'),
        'results/phase2h/e1_fault_yield_v1/inputs_v1.json': checked(WORK, 'inputs_v1.json'),
        'results/phase2h/unified_fault_yield_design_v1_1/unified_plan_v1.json': checked(ROOT,
            'results/phase2h/unified_fault_yield_design_v1_1/unified_plan_v1.json', D_PLAN_SHA),
    }
    snapshot(SNAPSHOT, inventory, 'PHASE2H_E1_GUARDED_DESIGN_SNAPSHOT_V1', psha)
    print('PHASE 2H-E1 DESIGN SNAPSHOT: VERIFIED')


def authorization_record(psha: str, snap_sha: str, runner_sha: str) -> dict:
    return {'record_type': 'PHASE2H_E1_EXPLICIT_OWNER_AUTHORIZATION_V1',
            'plan_sha256': psha, 'snapshot_manifest_sha256': snap_sha,
            'runner_sha256': runner_sha, 'candidate_execution_authorized': True,
            'trusted_oracle_labeling_authorized': True,
            'max_docker_case_calls': MAX_CALLS, 'max_screening_calls': MAX_SCREENING,
            'max_replay_calls': MAX_REPLAY, 'sequential_no_automatic_retry': True,
            'no_gemini_api_calls': True, 'no_scored_search': True,
            'self_attestation_not_independent_review': True}


def authorize():
    _plan, _inputs, psha = verify_design()
    runner_sha = sha(checked(ROOT, 'phase2h_e1_fault_yield_v1.py'))
    snap_sha = validate_snapshot(SNAPSHOT, 'PHASE2H_E1_GUARDED_DESIGN_SNAPSHOT_V1', psha)
    if (WORK/'authorization_v1.json').exists():
        raise ValueError('E1 authorization already exists')
    print('PHASE 2H-E1 EXPLICIT EXECUTION AUTHORIZATION')
    print('Plan SHA256:', psha)
    print('Snapshot SHA256:', snap_sha)
    print('Maximum:', MAX_SCREENING, 'screening +', MAX_REPLAY, 'replay =', MAX_CALLS, 'Docker case calls')
    print('All 16 Gemini candidates; public/derived inputs development-only; no model or scored search')
    print('Docker isolation is not a formal security guarantee.')
    print('Type exactly:', CONFIRMATION)
    try:
        with open('/dev/tty', encoding='utf-8') as tty:
            sys.stdout.write('Authorization phrase: ')
            sys.stdout.flush()
            response = tty.readline().rstrip('\r\n')
    except OSError as exc:
        raise ValueError('Interactive authorization TTY required') from exc
    if response != CONFIRMATION:
        raise ValueError('Authorization declined')
    record = canonical(authorization_record(psha, snap_sha, runner_sha))
    write_once(WORK/'authorization_v1.json', record)
    print('PHASE 2H-E1 AUTHORIZATION: CREATED')
    print('Authorization SHA256:', sha(record))
    print('No candidate or oracle execution during authorization.')


def verify_authorization(psha: str) -> str:
    runner_sha = sha(checked(ROOT, 'phase2h_e1_fault_yield_v1.py'))
    snap_sha = validate_snapshot(SNAPSHOT, 'PHASE2H_E1_GUARDED_DESIGN_SNAPSHOT_V1', psha)
    want = canonical(authorization_record(psha, snap_sha, runner_sha))
    actual = checked(WORK, 'authorization_v1.json')
    if actual != want:
        raise ValueError('Authorization or script changed')
    return sha(actual)


def make_labels(plan: dict, inputs: dict, O) -> dict:
    all_labels = {}
    relations = []
    for task in TASKS:
        by_id = {}
        labels = []
        for item in inputs['tasks'][task]:
            result = O.oracle_pair(task, item['args'])
            value = json.loads(json.dumps(result, ensure_ascii=True, allow_nan=False))
            label = {'id': item['id'], 'type': type(result).__name__, 'value': value}
            labels.append(label)
            by_id[item['id']] = label
        for item in inputs['tasks'][task]:
            if 'parent_id' not in item:
                continue
            a, b = by_id[item['parent_id']], by_id[item['id']]
            relation = item['proposed_relation']
            if relation == 'derived_result_equals_original_plus_one':
                satisfied = (type(a['value']) is int and type(b['value']) is int
                             and b['value'] == a['value'] + 1)
            else:
                satisfied = (a['type'] == b['type'] and a['value'] == b['value'])
            relations.append({'task_id': task, 'derived_id': item['id'],
                              'parent_id': item['parent_id'],
                              'proposed_relation': relation, 'satisfied_by_dual_oracle': satisfied})
        all_labels[task] = labels
    if len(relations) != TOTAL_METAMORPHIC_DERIVED:
        raise ValueError('Missing metamorphic relation evidence')
    return {'record_type': 'PHASE2H_E1_DUAL_ORACLE_DEVELOPMENT_LABELS_V1',
            'plan_sha256': sha(canonical(plan)), 'input_sha256': plan['input_sha256'],
            'oracle_sha256': ORACLE_SHA, 'all_oracles_must_agree': True,
            'relation_review_independent_of_candidate_execution': True,
            'relations': relations, 'tasks': all_labels}


def label():
    plan, inputs, psha = verify_design()
    verify_authorization(psha)
    if (WORK/'labels_v1.json').exists():
        raise ValueError('Labels already created; write-once')
    import phase2f_oracles_v1 as O
    raw = canonical(make_labels(plan, inputs, O))
    write_once(WORK/'labels_v1.json', raw)
    relations = json.loads(raw)['relations']
    print('PHASE 2H-E1 DUAL-ORACLE LABELS: CREATED')
    print('Labels SHA256:', sha(raw))
    print('Unique labeled inputs:', TOTAL_CASES)
    print('Proposed relations confirmed by oracles:', sum(x['satisfied_by_dual_oracle'] for x in relations),
          '/', len(relations))
    print('No candidate, Docker or model execution.')


def verify_labels(plan: dict, inputs: dict) -> tuple[dict, str]:
    raw = checked(WORK, 'labels_v1.json')
    import phase2f_oracles_v1 as O
    if raw != canonical(make_labels(plan, inputs, O)):
        raise ValueError('Dual-oracle labels altered or not rederivable')
    return json.loads(raw), sha(raw)


def classify(output, expected):
    if not isinstance(output, dict):
        return 'invalid_worker_result'
    if output.get('status') == 'timeout':
        return 'timeout'
    if output.get('status') != 'ok':
        return 'runtime_or_worker_error'
    want = expected['value']
    got = output.get('value')
    if output.get('type') == expected['type'] and type(got) is type(want) and got == want:
        return 'pass'
    return 'semantic_mismatch'


def status_from_checks(checks: list, replay: dict | None, failed: bool = False) -> str:
    if failed:
        return 'infrastructure_error_or_batch_ambiguity'
    cats = {r['category'] for r in checks}
    if 'semantic_mismatch' in cats:
        return ('reproduced_semantic_mismatch_development_only' if replay and replay.get('classification') == 'semantic_mismatch'
                else 'semantic_mismatch_replay_inconclusive')
    if cats & {'timeout', 'runtime_or_worker_error', 'invalid_worker_result'}:
        return 'runtime_timeout_or_worker_failure'
    return 'no_failure_detected_in_finite_screening'


def completed(plan: dict, inputs: dict, labels: dict, labels_sha: str) -> list:
    root = WORK/'attempts'
    collected = []
    missing = False
    for c in plan['candidates']:
        id_ = c['attempt_id']
        path = root/id_
        if not path.exists() and not path.is_symlink():
            missing = True
            continue
        if missing:
            raise ValueError('Noncontiguous candidate execution ledger')
        if path.is_symlink() or not path.is_dir():
            raise ValueError('Unsafe ledger directory')
        reservation = json.loads(checked(WORK, f'attempts/{id_}/reservation.json'))
        if (reservation.get('attempt_id') != id_ or reservation.get('plan_sha256') != sha(canonical(plan))
                or reservation.get('labels_sha256') != labels_sha
                or reservation.get('source_sha256') != c['source_sha256']
                or reservation.get('previous_report_sha256') !=
                (collected[-1]['result_sha256'] if collected else sha(canonical(plan)))):
            raise ValueError('Reservation/source/chain mismatch')
        if not (path/'result_v1.json').is_file():
            raise ValueError('AMBIGUOUS RESERVATION: DO NOT RETRY ' + id_)
        report_raw = checked(WORK, f'attempts/{id_}/result_v1.json')
        report = json.loads(report_raw)
        cases = inputs['tasks'][c['task_id']]
        wants = labels['tasks'][c['task_id']]
        checks = report.get('checks')
        if (report.get('attempt_id') != id_ or report.get('plan_sha256') != sha(canonical(plan))
                or report.get('labels_sha256') != labels_sha or report.get('source_sha256') != c['source_sha256']
                or not isinstance(checks, list) or len(checks) > len(cases)
                or not isinstance(report.get('candidate_calls'), int) or isinstance(report.get('candidate_calls'), bool)
                or not 0 <= report['candidate_calls'] <= len(cases)
                or report['candidate_calls'] < len(checks)
                or type(report.get('replay_calls')) is not int or not 0 <= report['replay_calls'] <= 1
                or report.get('development_only') is not True or report.get('scored_faults') != 0):
            raise ValueError('Report binding/budget mismatch')
        for i, row in enumerate(checks):
            if (row.get('case_id') != cases[i]['id'] or row.get('source') != cases[i]['source']
                    or row.get('family') != cases[i]['family']):
                raise ValueError('Case order/source metadata changed')
            category = row.get('category')
            if category == 'pass':
                if any(k in row for k in ('args', 'observed', 'expected_type', 'expected_value')):
                    raise ValueError('Pass check contains unneeded failure details')
            elif (row.get('args') != cases[i]['args'] or row.get('expected_type') != wants[i]['type']
                  or row.get('expected_value') != wants[i]['value']
                  or classify(row.get('observed'), wants[i]) != category):
                raise ValueError('Observed failure evidence mismatch')
        if report.get('status') != status_from_checks(checks, report.get('replay'),
                                                      report.get('infrastructure_error_category') is not None):
            raise ValueError('Report classification inconsistent')
        if report['status'] == 'no_failure_detected_in_finite_screening' and len(checks) != len(cases):
            raise ValueError('False all-pass status on partial execution')
        counts = Counter(r['category'] for r in checks)
        if dict(counts) != report.get('category_counts'):
            raise ValueError('Report category totals changed')
        for origin in ('humaneval_plus', 'custom'):
            if report.get('by_source', {}).get(origin) != dict(Counter(r['category'] for r in checks if r['source'] == origin)):
                raise ValueError('Per-source category totals changed')
        expected_families = {family: dict(Counter(r['category'] for r in checks if r['family'] == family))
                             for family in sorted({r['family'] for r in checks})}
        if report.get('by_family') != expected_families:
            raise ValueError('Per-family category totals changed')
        first_mismatch = next((r for r in checks if r['category'] == 'semantic_mismatch'), None)
        replay = report.get('replay')
        if replay is not None:
            if (not isinstance(replay, dict) or first_mismatch is None
                    or replay.get('case_id') != first_mismatch['case_id']
                    or report['replay_calls'] != 1):
                raise ValueError('Replay reference/call count mismatch')
            rclass = replay.get('classification')
            if rclass != 'replay_infrastructure_error':
                position = next(i for i, item in enumerate(cases) if item['id'] == replay['case_id'])
                if classify(replay.get('observed'), wants[position]) != rclass:
                    raise ValueError('Replay outcome/classification mismatch')
            elif replay.get('error_category') not in ('RuntimeError', 'ValueError', 'OSError'):
                raise ValueError('Unrecognized replay infrastructure error category')
        elif report['replay_calls'] != 0:
            raise ValueError('Replay charged with no retained evidence')
        if report['status'] == 'reproduced_semantic_mismatch_development_only':
            if (replay is None or replay.get('classification') != 'semantic_mismatch'
                    or first_mismatch is None):
                raise ValueError('Reproduced mismatch claim unsupported')
        report['result_sha256'] = sha(report_raw)
        collected.append(report)
    if sum(r['candidate_calls'] for r in collected) > MAX_SCREENING or sum(r['replay_calls'] for r in collected) > MAX_REPLAY:
        raise ValueError('Global Docker budget exceeded')
    return collected


def audit():
    plan, inputs, psha = verify_design()
    auth = verify_authorization(psha)
    labels, labels_sha = verify_labels(plan, inputs)
    reports = completed(plan, inputs, labels, labels_sha)
    print('PHASE 2H-E1 GUARDED EXECUTION AUDIT: PASS')
    print('Plan SHA256:', psha)
    print('Authorization SHA256:', auth)
    print('Labels SHA256:', labels_sha)
    print('Candidate reports:', len(reports), '/16')
    print('Status counts:', json.dumps(dict(Counter(x['status'] for x in reports)), sort_keys=True))
    print('Screening case calls:', sum(r['candidate_calls'] for r in reports), '/', MAX_SCREENING)
    print('Replay calls:', sum(r['replay_calls'] for r in reports), '/', MAX_REPLAY)
    print('Reproduced development mismatches:', sum(r['status'] == 'reproduced_semantic_mismatch_development_only' for r in reports))
    print('Scored faults: 0 (not authorized).')
    return plan, inputs, labels, labels_sha, reports


def report():
    _plan, _inputs, _labels, _sha, records = audit()
    if not records:
        print('PHASE 2H-E1 FAULT-YIELD REPORT: NO CANDIDATES SCREENED YET')
        return
    print('PHASE 2H-E1 EXPLORATORY DEVELOPMENT FAULT-YIELD REPORT')
    print('Candidates processed:', len(records), '/16')
    by_source = {}
    by_family = {}
    for category in ('humaneval_plus', 'custom'):
        exposed = sum(any(r['source'] == category and r['category'] == 'semantic_mismatch'
                          for r in report['checks']) for report in records)
        by_source[category] = {'candidate_count_with_observed_semantic_mismatch': exposed,
                               'calls_assigned': sum(sum(report['by_source'].get(category, {}).values()) for report in records)}
    families = sorted({family for r in records for family in r['by_family']})
    for family in families:
        exposed = sum(report['by_family'].get(family, {}).get('semantic_mismatch', 0) > 0 for report in records)
        by_family[family] = {'candidate_count_with_observed_semantic_mismatch': exposed,
                             'calls_assigned': sum(sum(report['by_family'].get(family, {}).values()) for report in records)}
    print('Source breakdown:', json.dumps(by_source, sort_keys=True))
    print('Family breakdown:', json.dumps(by_family, sort_keys=True))
    print('Reproduced semantic mismatch candidates:',
          sum(r['status'] == 'reproduced_semantic_mismatch_development_only' for r in records))
    print('Source exposures can overlap; these are NOT independent or scored search outcomes.')


def run_next():
    plan, inputs, psha = verify_design()
    verify_authorization(psha)
    labels, labels_sha = verify_labels(plan, inputs)
    prev = completed(plan, inputs, labels, labels_sha)
    i = len(prev)
    if i == len(plan['candidates']):
        raise ValueError('All 16 candidate reports already written')
    c = plan['candidates'][i]
    from phase2a_validator import CASE_TIMEOUT, IMAGE, docker_execute, ensure_docker
    if CASE_TIMEOUT != 3 or not isinstance(IMAGE, str) or '@sha256:' not in IMAGE:
        raise ValueError('Docker worker configuration differs')
    ensure_docker()  # before any execution reservation
    code = checked(ROOT, c['source_relative_path'], c['source_sha256'], limit=128_000).decode()
    folder = WORK/'attempts'
    if not folder.exists():
        new_dir(folder)
    entry = folder/c['attempt_id']
    new_dir(entry)
    reservation = canonical({'record_type': 'PHASE2H_E1_EXECUTION_RESERVATION_V1',
        'attempt_id': c['attempt_id'], 'source_sha256': c['source_sha256'],
        'plan_sha256': psha, 'labels_sha256': labels_sha,
        'previous_report_sha256': prev[-1]['result_sha256'] if prev else psha,
        'reserved_at_utc': now(), 'no_retry_if_interrupted': True})
    write_once(entry/'reservation.json', reservation)
    cases = inputs['tasks'][c['task_id']]
    wants = labels['tasks'][c['task_id']]
    checks = []
    attempted = 0
    replay = None
    replay_calls = 0
    infra = None
    first_semantic = None
    for offset in range(0, len(cases), BATCH):
        chunk = cases[offset:offset+BATCH]
        wish = wants[offset:offset+BATCH]
        checked(ROOT, c['source_relative_path'], c['source_sha256'], limit=128_000)
        checked(WORK, 'labels_v1.json', labels_sha)
        verify_authorization(psha)
        attempted += len(chunk)  # charge even if worker crashes
        requests = [{'entry_point': c['entry_point'], 'args': x['args']} for x in chunk]
        try:
            got = docker_execute(code, requests)
            if len(got) != len(chunk):
                raise RuntimeError('Worker result count mismatch')
        except (RuntimeError, ValueError, OSError) as exc:
            infra = type(exc).__name__
            break
        for case, expected, outcome in zip(chunk, wish, got):
            category = classify(outcome, expected)
            row = {'case_id': case['id'], 'source': case['source'], 'family': case['family'],
                   'category': category}
            if category != 'pass':
                row.update({'args': case['args'], 'observed': outcome,
                            'expected_type': expected['type'], 'expected_value': expected['value']})
                if category == 'semantic_mismatch' and first_semantic is None:
                    first_semantic = (case, expected)
            checks.append(row)
    if infra is None and first_semantic:
        case, expected = first_semantic
        checked(ROOT, c['source_relative_path'], c['source_sha256'], limit=128_000)
        checked(WORK, 'labels_v1.json', labels_sha)
        verify_authorization(psha)
        replay_calls = 1
        try:
            replay_results = docker_execute(code, [{'entry_point': c['entry_point'], 'args': case['args']}])
            classification = classify(replay_results[0], expected) if len(replay_results) == 1 else 'invalid_worker_result'
            replay = {'case_id': case['id'], 'classification': classification,
                      'observed': replay_results[0] if len(replay_results) == 1 else None}
        except (RuntimeError, ValueError, OSError) as exc:
            replay = {'case_id': case['id'], 'classification': 'replay_infrastructure_error',
                      'error_category': type(exc).__name__}
    status = status_from_checks(checks, replay, infra is not None)
    report = {'record_type': 'PHASE2H_E1_CANDIDATE_SCREEN_REPORT_V1',
              'attempt_id': c['attempt_id'], 'task_id': c['task_id'],
              'source_sha256': c['source_sha256'], 'plan_sha256': psha,
              'labels_sha256': labels_sha, 'candidate_calls': attempted,
              'replay_calls': replay_calls, 'case_count_recorded': len(checks),
              'checks': checks, 'category_counts': dict(Counter(row['category'] for row in checks)),
              'by_source': {origin: dict(Counter(row['category'] for row in checks if row['source'] == origin))
                            for origin in ('humaneval_plus', 'custom')},
              'by_family': {family: dict(Counter(r['category'] for r in checks if r['family'] == family))
                            for family in sorted({r['family'] for r in checks})},
              'replay': replay, 'status': status, 'infrastructure_error_category': infra,
              'scored_faults': 0, 'development_only': True}
    write_once(entry/'result_v1.json', canonical(report))
    print('PHASE 2H-E1 CANDIDATE SCREENING: RECORDED')
    print(c['attempt_id'], c['task_id'], status)
    print('Screening calls attempted:', attempted, 'Replay calls attempted:', replay_calls)
    print('No model API, scored search, or heldout tests.')
    return report


def run_all():
    audit()
    for _ in range(16):
        plan, inputs, labels, ls, reports = audit()
        if len(reports) == 16:
            break
        report = run_next()
        if report['status'] in ('infrastructure_error_or_batch_ambiguity', 'semantic_mismatch_replay_inconclusive'):
            print('STOP: nondefinitive outcome; inspect evidence before any further run')
            break
    print('PHASE 2H-E1 SEQUENTIAL SCREENING: STOPPED OR COMPLETED')
    audit()


def snapshot_results():
    plan, inputs, labels, lsha, reports = audit()
    if len(reports) != 16:
        raise ValueError('All 16 reports needed for final snapshot')
    inventory = {
        'phase2h_e1_fault_yield_v1.py': checked(ROOT, 'phase2h_e1_fault_yield_v1.py'),
        'results/phase2h/e1_fault_yield_v1/plan_v1.json': checked(WORK, 'plan_v1.json'),
        'results/phase2h/e1_fault_yield_v1/inputs_v1.json': checked(WORK, 'inputs_v1.json'),
        'results/phase2h/e1_fault_yield_v1/authorization_v1.json': checked(WORK, 'authorization_v1.json'),
        'results/phase2h/e1_fault_yield_v1/labels_v1.json': checked(WORK, 'labels_v1.json'),
    }
    for c in plan['candidates']:
        path = f'results/phase2h/e1_fault_yield_v1/attempts/{c["attempt_id"]}/'
        for item in ('reservation.json', 'result_v1.json'):
            inventory[path + item] = checked(ROOT, path + item)
    snapshot(RESULTS_SNAPSHOT, inventory, 'PHASE2H_E1_RESULTS_SNAPSHOT_V1', sha(canonical(plan)))
    print('PHASE 2H-E1 RESULTS SNAPSHOT: VERIFIED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group(required=True)
    for cmd in ('preflight', 'prepare', 'verify', 'dry-run', 'snapshot-design', 'authorize',
                'label', 'run-next', 'run-all', 'audit', 'report', 'snapshot-results'):
        commands.add_argument('--' + cmd, action='store_true')
    args = parser.parse_args()
    if args.preflight:
        plan, sealed, candidates = verify_predecessors()
        print('PHASE 2H-E1 READ-ONLY PREFLIGHT: PASS')
        print('Phase 2H-D design snapshot SHA256:', D_MANIFEST_SHA)
        print('Candidates:', len(candidates), 'D plan SHA256:', D_PLAN_SHA)
        print('No model, candidate, oracle output, Docker or writes.')
    elif args.prepare:
        prepare()
    elif args.verify:
        _p, _i, h = verify_design()
        print('PHASE 2H-E1 DESIGN VERIFICATION: PASS')
        print('Plan SHA256:', h)
        print('No candidate, oracle output, Docker or model calls.')
    elif args.dry_run:
        p, inp, h = verify_design()
        print('PHASE 2H-E1 OFFLINE DRY RUN: PASS')
        print('Plan SHA256:', h)
        print('Candidates:', len(p['candidates']))
        print('Unique inputs:', sum(len(v) for v in inp['tasks'].values()))
        print('Screening candidate calls:', MAX_SCREENING, 'Replays max:', MAX_REPLAY)
        print('No candidate, Docker, oracle output or model calls.')
    elif getattr(args, 'snapshot_design'):
        snapshot_design()
    elif args.authorize:
        authorize()
    elif args.label:
        label()
    elif getattr(args, 'run_next'):
        run_next()
    elif getattr(args, 'run_all'):
        run_all()
    elif args.audit:
        audit()
    elif args.report:
        report()
    else:
        snapshot_results()


if __name__ == '__main__':
    main()
