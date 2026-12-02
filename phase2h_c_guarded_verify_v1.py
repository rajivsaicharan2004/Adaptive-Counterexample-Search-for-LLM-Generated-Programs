#!/usr/bin/env python3
"""Phase 2H-C: first-pass, DEVELOPMENT-ONLY guarded Gemini candidate screening.

Inputs and design are frozen without candidate/Docker/oracle execution. A new,
explicit authorization is required BEFORE trusted oracle labeling and candidate
execution. Never runs candidate code in the host interpreter. Uses the
previously audited, source-hash-pinned Phase2A Docker worker without altering it.

This is self-attested development screening, NOT independently reviewed research,
NOT V3 or V4 permission, and NOT scored counterexample-search evaluation.
"""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import random
import sys

ROOT = Path(__file__).resolve().parent
PILOT = ROOT / 'results/phase2h/pilot_gemini_v2'
WORK = ROOT / 'results/phase2h/verification_gemini_v1'
ACQUISITION_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_b_gemini_acquisition_v2'
DESIGN_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_c_gemini_design_v1'
RESULTS_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_c_gemini_results_v1'

TASKS = ('HumanEval/129', 'HumanEval/69', 'HumanEval/112', 'HumanEval/90',
         'HumanEval/111', 'HumanEval/74', 'HumanEval/148', 'HumanEval/150')
ENTRY = ('minPath', 'search', 'reverse_delete', 'next_smallest', 'histogram',
         'total_match', 'bf', 'x_or_y')
ARITY = (2, 1, 2, 1, 1, 2, 2, 3)
PINNED = {
    'phase2h_b_gemini_v2.py': '9c91dedfbd304c36a0a691185427e2a344822632e9babc814fc6844fe7ebcf5e',
    'phase2h_a_registry_v1.py': 'fb6b4ac700cf4a046243bc1c27d12483c3cde793c366e1f3dcb3b10b97add271',
    'phase2f_oracles_v1.py': '40eb9647e85d514442868de8fcf9da5c5a96e9b56d78aeb652a424fad07b7833',
    'phase2g_d_generators_v1.py': '9573f4fb1d7a2c32a9365309e73de24f36a1ea59d1b0cb2b8fe60c92cd4c9502',
    'phase2a_validator.py': '3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c',
    'phase2f_guarded_candidate_eval_v1.py': 'b538c5fe3cd2442cca696efee98a51568c9be2bc5de573863003c349e3b84f97',
    'phase2f_primary_cohort_eval_v1.py': '994d4b467a64f19f8f3a1dbd94bb01103870ff964015bc823ca5e6c80e40c43a',
    'results/phase2g/phase2g_d_design_manifest_v1.json': 'a919f5ec8b99158c531420c4613d9269f9f1c02177500835d06888118471c968',
    'results/phase2g/phase2g_mutant_witness_review_draft_v1.json': '269d7e3a9641806ef9cd43b44e777eccb8643187ffcc6d6aa3a734505e12ec3a',
}
ACQUISITION_SNAPSHOT_SHA = 'a2447facf07ef735a376873c80c47c50e1c41ae931fea0b61a890e436ef978be'
ACQUISITION_PLAN_SHA = 'db6d15adf344a1ff08a3f8e37b01c9ceefa4c98c2cf93bd447516df76e448ae5'
ACQUISITION_AUTH_SHA = '6f16e30923a36ad6c25bbde516aa9619bffd6bd5a239c7cf4b10d01860faa8b5'
N_PER_TASK = 128
RANDOM_PER_TASK = 96
BOUNDARY_PER_TASK = 32
SEED = 6122026
BATCH = 8
CASE_TIMEOUT = 3
MAX_CANDIDATE_CASES = len(TASKS) * 2 * N_PER_TASK
MAX_REPLAYS = len(TASKS) * 2
MAX_TOTAL_DOCKER_CASES = MAX_CANDIDATE_CASES + MAX_REPLAYS
CONFIRMATION = 'AUTHORIZE PHASE 2H-C 2064 GUARDED CASE CALLS'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + '\n').encode('utf-8')


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def checked_relative(relative: str) -> PurePosixPath:
    if not isinstance(relative, str) or '\\' in relative or '\x00' in relative:
        raise ValueError('Unsafe path')
    p = PurePosixPath(relative)
    if p.is_absolute() or not p.parts or any(x in ('.', '..') for x in p.parts):
        raise ValueError('Unsafe path: ' + relative)
    return p


def checked_file(root: Path, relative: str, expected: str | None = None) -> bytes:
    p = checked_relative(relative)
    loc = root.joinpath(*p.parts)
    if root.is_symlink() or not loc.is_file() or loc.is_symlink() or not loc.resolve().is_relative_to(root.resolve()):
        raise ValueError('Missing/unsafe file: ' + str(loc))
    for parent in loc.parents:
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError('Symlink directory: ' + str(parent))
    raw = loc.read_bytes()
    if expected is not None and sha(raw) != expected:
        raise ValueError('SHA-256 mismatch: ' + relative)
    return raw


def write_once(path: Path, raw: bytes) -> None:
    if path.is_symlink() or path.parent.is_symlink() or not path.parent.is_dir():
        raise ValueError('Unsafe write location: ' + str(path))
    with path.open('xb') as f:
        f.write(raw)


def ensure_new_dir(path: Path) -> None:
    if path.is_symlink() or path.parent.is_symlink() or path.exists():
        raise ValueError('Existing or unsafe directory: ' + str(path))
    path.mkdir(parents=True, exist_ok=False)


def verify_acquisition_snapshot() -> dict:
    raw = checked_file(ACQUISITION_SNAPSHOT, 'SNAPSHOT_MANIFEST.json', ACQUISITION_SNAPSHOT_SHA)
    data = json.loads(raw)
    inventory = data.get('source_sha256')
    if (data.get('record_type') != 'PHASE2H_B_GEMINI_ACQUISITION_SNAPSHOT_V2'
            or data.get('plan_sha256') != ACQUISITION_PLAN_SHA
            or data.get('source_count') != 80 or not isinstance(inventory, dict)
            or len(inventory) != 80):
        raise ValueError('Acquisition snapshot record/count/plan mismatch')
    for rel, hash_value in inventory.items():
        checked_file(ACQUISITION_SNAPSHOT, rel, hash_value)
        checked_file(ROOT, rel, hash_value)
    if ('results/phase2h/pilot_gemini_v2/authorization_v1.json' not in inventory
            or sha(checked_file(ROOT, 'results/phase2h/pilot_gemini_v2/authorization_v1.json')) != ACQUISITION_AUTH_SHA):
        raise ValueError('Prior Gemini authorization not preserved')
    return {'manifest_sha256': sha(raw), 'file_count': len(inventory)}


def static_candidate(raw: bytes, expected_entry: str, arity: int) -> None:
    if not raw or len(raw) > 128_000:
        raise ValueError('Candidate size invalid')
    tree = ast.parse(raw.decode('utf-8'))
    definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == expected_entry]
    if len(definitions) != 1:
        raise ValueError('Required candidate function absent/duplicated: ' + expected_entry)
    a = definitions[0].args
    if (len(a.posonlyargs) + len(a.args) != arity or a.kwonlyargs
            or a.vararg is not None or a.kwarg is not None or a.defaults or a.kw_defaults):
        raise ValueError('Candidate entry signature mismatch')


def preflight() -> dict:
    for rel, hash_value in PINNED.items():
        checked_file(ROOT, rel, hash_value)
    acq = verify_acquisition_snapshot()
    import phase2h_b_gemini_v2 as B  # trusted, source-pinned; no model calls
    plan, plan_sha = B.verify_plan()
    B.verify_authorization(plan_sha)
    rows = B.completed_attempts(plan)
    if plan_sha != ACQUISITION_PLAN_SHA or len(rows) != 16:
        raise ValueError('Acquisition must contain all 16 frozen attempts')
    candidates = []
    seen_hashes = set()
    for idx, row in enumerate(rows):
        task = TASKS[idx // 2]
        name = f'PH2HG-{idx+1:03}'
        if row['provenance']['task_id'] != task or row['provenance']['acquisition_attempt_id'] != name:
            raise ValueError('Candidate ordering/task changed: ' + name)
        if row['provenance']['output_status'] != 'RECEIVED':
            raise ValueError('Non-RECEIVED candidate: ' + name)
        source_rel = f'results/phase2h/pilot_gemini_v2/attempts/{name}/source.raw.txt'
        raw = checked_file(ROOT, source_rel)
        static_candidate(raw, ENTRY[idx // 2], ARITY[idx // 2])
        digest = sha(raw)
        if digest in seen_hashes:
            raise ValueError('Duplicate raw source; protocol assumption must be reviewed')
        seen_hashes.add(digest)
        candidates.append({'attempt_id': name, 'task_id': task,
                           'entry_point': ENTRY[idx // 2], 'arity': ARITY[idx // 2],
                           'source_relative_path': source_rel, 'source_sha256': digest,
                           'acquisition_response_sha256': row['provenance']['raw_response_sha256']})
    return {'acquisition': acq, 'candidates': candidates}


def key_for(args: list) -> str:
    return json.dumps(args, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def forbidden_prior_inputs(task: str, O) -> set[str]:
    # Exclusion check ONLY; never inject old witness values into verification.
    known = [case['args'] for case in O.make_cases(task, 128, 270219)]
    known += O.seed_cases(task)
    record = json.loads(checked_file(ROOT, 'results/phase2g/phase2g_mutant_witness_review_draft_v1.json',
                                     PINNED['results/phase2g/phase2g_mutant_witness_review_draft_v1.json']))
    for witness in record['witnesses']:
        if witness['task_id'] == task:
            known.append(witness['args'])
    return {key_for(x) for x in known}


def draw_input(task: str, rng: random.Random, stratum: str, G) -> tuple[str, list]:
    if stratum == 'reference_random':
        if task == 'HumanEval/148':
            # This bounded domain permits arbitrary names. Phase 2G-D's 12-name
            # support is too small for 96 novel samples excluding Phase 2F.
            def planet_or_unknown():
                if rng.random() < 0.5:
                    return rng.choice(G.PLANETS)
                return f'Unknown{rng.randrange(10**12):012d}'
            return stratum, [planet_or_unknown(), planet_or_unknown()]
        return stratum, G.reference_random(task, rng)
    if stratum == 'boundary':
        category, args = G.boundary_case(task, rng)
        if not G.boundary_property(task, category, args):
            raise ValueError('Generator boundary label invalid: ' + category)
        return 'boundary:' + category, args
    raise ValueError('Unknown generation stratum')


def create_inputs(O, G) -> dict:
    tasks = {}
    for task in TASKS:
        rng = random.Random(SEED + sum(ord(c) for c in task))
        excluded = forbidden_prior_inputs(task, O)
        seen = set(excluded)
        cases = []
        for stratum, count in (('reference_random', RANDOM_PER_TASK), ('boundary', BOUNDARY_PER_TASK)):
            for _ in range(count):
                for _attempt in range(30000):
                    category, args = draw_input(task, rng, stratum, G)
                    if not G.is_valid(task, args):
                        raise ValueError('Generated invalid input: ' + task)
                    O.check_args(task, args)  # domain check, NOT oracle output
                    key = key_for(args)
                    if key not in seen:
                        seen.add(key)
                        break
                else:
                    raise ValueError('Novel case generation exhausted for ' + task + '/' + stratum)
                cases.append({'id': f'2hc_{task.split("/")[-1]}_{len(cases)+1:03}',
                              'stratum': category, 'args': args})
        if len(cases) != N_PER_TASK or len({key_for(c['args']) for c in cases}) != N_PER_TASK:
            raise ValueError('Verification input count/uniqueness mismatch')
        tasks[task] = cases
    return {'record_type': 'PHASE2H_C_SEQUESTERED_DEVELOPMENT_VERIFICATION_INPUTS_V1',
            'input_seed': SEED, 'python_version': sys.version.split()[0], 'cases_per_task': N_PER_TASK,
            'reference_random_per_task': RANDOM_PER_TASK,
            'boundary_per_task': BOUNDARY_PER_TASK,
            'excluded_exact_previous_phase2f_cases_and_known_calibration_witnesses': True,
            'input_distribution_bias_warning': 'Deliberate 96/32 random/boundary mix, excluding prior exact cases; not uniform and not heldout.',
            'future_method_access_to_cases': False, 'tasks': tasks}


def inputs_for_plan():
    for rel in ('phase2f_oracles_v1.py', 'phase2g_d_generators_v1.py'):
        checked_file(ROOT, rel, PINNED[rel])
    import phase2f_oracles_v1 as O  # trusted handwritten, pinned
    import phase2g_d_generators_v1 as G  # trusted, pinned
    return create_inputs(O, G)


def make_plan(pre: dict, input_sha: str) -> dict:
    return {'record_type': 'PHASE2H_C_GUARDED_GEMINI_DEVELOPMENT_VERIFICATION_PLAN_V1',
            'source_cohort': 'prospective_gemini_v2_16',
            'acquisition_snapshot_manifest_sha256': ACQUISITION_SNAPSHOT_SHA,
            'acquisition_plan_sha256': ACQUISITION_PLAN_SHA,
            'input_sha256': input_sha,
            'oracle_sha256': PINNED['phase2f_oracles_v1.py'],
            'input_generator_sha256': PINNED['phase2g_d_generators_v1.py'],
            'docker_executor_sha256': PINNED['phase2a_validator.py'],
            'docker_executor_contract': {'network': 'none', 'read_only': True, 'cap_drop': 'ALL',
                                         'no_new_privileges': True, 'pids_limit': 32,
                                         'memory': '128m', 'cpu': 0.5, 'case_timeout_s': CASE_TIMEOUT},
            'verification_only': True, 'scored_search_authorized': False,
            'v3_v4_permissions_modified': False,
            'development_domain_only': True,
            'candidates': pre['candidates'],
            'screening_cases_per_candidate': N_PER_TASK,
            'max_replay_per_candidate': 1,
            'max_screening_calls': MAX_CANDIDATE_CASES,
            'max_total_candidate_calls_including_replay': MAX_TOTAL_DOCKER_CASES,
            'screening_subprocess_parallelism': 1,
            'docker_batch_size': BATCH,
            'design_limitations': [
                'Two LLM-assisted oracles do not constitute independent external validation.',
                'A candidate passing 128 cases is not proven correct.',
                'Faults selected by 96 random plus 32 boundary cases create recruitment bias.',
                'Previously disclosed seed/witness cases are excluded by exact equality, not semantic equivalence.',
                'Do not expose screening inputs/witnesses to future scored search.',
                'No blind held-out evaluation, scored method runs, or independent peer agreement.'
            ]}


def prepare() -> None:
    pre = preflight()
    if WORK.exists() or WORK.is_symlink():
        raise ValueError('Phase 2H-C work directory already exists; write-once')
    inputs = canonical(inputs_for_plan())
    plan = canonical(make_plan(pre, sha(inputs)))
    ensure_new_dir(WORK)
    write_once(WORK / 'inputs_v1.json', inputs)
    write_once(WORK / 'plan_v1.json', plan)
    print('PHASE 2H-C DESIGN: PREPARED')
    print('Candidate count: 16; cases per candidate:', N_PER_TASK)
    print('Inputs SHA256:', sha(inputs))
    print('Plan SHA256:', sha(plan))
    print('No Gemini/Docker/candidate execution. No oracle output computed.')


def verify_plan() -> tuple[dict, dict, str]:
    pre = preflight()
    raw_inputs = checked_file(WORK, 'inputs_v1.json')
    inputs = json.loads(raw_inputs)
    if raw_inputs != canonical(inputs_for_plan()):
        raise ValueError('Inputs are not deterministic/frozen')
    expected_plan = make_plan(pre, sha(raw_inputs))
    plan_raw = checked_file(WORK, 'plan_v1.json')
    if plan_raw != canonical(expected_plan):
        raise ValueError('Verification plan changed')
    return expected_plan, inputs, sha(plan_raw)


def copy_snapshot(destination: Path, files: dict[str, bytes], kind: str, plan_sha: str):
    if destination.exists() or destination.is_symlink():
        raise ValueError('Snapshot already exists; refusing overwrite')
    if destination.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Snapshot must be outside active project')
    # Read every source BEFORE creating a destination.
    for rel in files:
        checked_relative(rel)
    ensure_new_dir(destination)
    inventory = {}
    for rel, raw in sorted(files.items()):
        child = destination.joinpath(*PurePosixPath(rel).parts)
        child.parent.mkdir(parents=True, exist_ok=True)
        write_once(child, raw)
        inventory[rel] = sha(raw)
    record = {'record_type': kind, 'plan_sha256': plan_sha,
              'source_sha256': inventory, 'source_count': len(inventory),
              'local_hash_verified_copy_not_immutable_or_off_device': True}
    manifest_raw = canonical(record)
    write_once(destination / 'SNAPSHOT_MANIFEST.json', manifest_raw)
    verify_snapshot(destination, kind, plan_sha)
    print('Snapshot inventory files:', len(inventory))
    print('Snapshot manifest SHA256:', sha(manifest_raw))
    print('Location:', destination)


def verify_snapshot(destination: Path, kind: str, plan_sha: str) -> str:
    manifest_raw = checked_file(destination, 'SNAPSHOT_MANIFEST.json')
    record = json.loads(manifest_raw)
    if (record.get('record_type') != kind or record.get('plan_sha256') != plan_sha
            or not isinstance(record.get('source_sha256'), dict)
            or record.get('source_count') != len(record['source_sha256'])):
        raise ValueError('Snapshot metadata mismatch')
    for rel, hash_value in record['source_sha256'].items():
        checked_file(destination, rel, hash_value)
        checked_file(ROOT, rel, hash_value)
    return sha(manifest_raw)


def design_snapshot() -> None:
    plan, _inputs, plan_sha = verify_plan()
    files = {rel: checked_file(ROOT, rel, digest) for rel, digest in PINNED.items()}
    files.update({
        'phase2h_c_guarded_verify_v1.py': checked_file(ROOT, 'phase2h_c_guarded_verify_v1.py'),
        'results/phase2h/verification_gemini_v1/plan_v1.json': checked_file(WORK, 'plan_v1.json'),
        'results/phase2h/verification_gemini_v1/inputs_v1.json': checked_file(WORK, 'inputs_v1.json'),
    })
    files['results/phase2h/pilot_gemini_v2/authorization_v1.json'] = checked_file(
        ROOT, 'results/phase2h/pilot_gemini_v2/authorization_v1.json', ACQUISITION_AUTH_SHA)
    copy_snapshot(DESIGN_SNAPSHOT, files, 'PHASE2H_C_GUARDED_DESIGN_SNAPSHOT_V1', plan_sha)
    print('PHASE 2H-C DESIGN SNAPSHOT: VERIFIED')


def authorization_record(plan_sha: str, snapshot_sha: str, runner_sha: str) -> dict:
    return {'record_type': 'PHASE2H_C_OWNER_EXECUTION_AUTHORIZATION_V1',
            'plan_sha256': plan_sha, 'design_snapshot_sha256': snapshot_sha,
            'runner_sha256': runner_sha, 'scope': '16 Gemini v2 development candidates ONLY',
            'trusted_oracle_labeling': True, 'docker_candidate_execution': True,
            'max_candidate_calls': MAX_TOTAL_DOCKER_CASES,
            'no_scored_benchmark_or_heldout': True, 'no_model_api_calls': True,
            'one_run_per_candidate_no_retries_if_ambiguous': True,
            'self_attestation_not_external_review': True}


def authorize() -> None:
    _plan, _inputs, plan_sha = verify_plan()
    runner_sha = sha(checked_file(ROOT, 'phase2h_c_guarded_verify_v1.py'))
    snapshot_sha = verify_snapshot(DESIGN_SNAPSHOT, 'PHASE2H_C_GUARDED_DESIGN_SNAPSHOT_V1', plan_sha)
    record = authorization_record(plan_sha, snapshot_sha, runner_sha)
    if (WORK / 'authorization_v1.json').exists():
        raise ValueError('Execution already authorized; no overwrite')
    print('PHASE 2H-C EXPLICIT OWNER AUTHORIZATION')
    print('Plan SHA256:', plan_sha)
    print('Snapshot SHA256:', snapshot_sha)
    print('Trusted dual-oracle labeling: YES after authorization')
    print('Guarded candidate execution: max 2048 screening + 16 replay = 2064 Docker case calls')
    print('No model calls, no scoring/heldout, no V3/V4 modifications')
    print('Docker isolation reduces risk but is not a formal sandbox security guarantee')
    print('Type exactly:', CONFIRMATION)
    try:
        with open('/dev/tty', 'r', encoding='utf-8') as tty:
            answer = input_from_tty(tty)
    except OSError as exc:
        raise ValueError('Interactive owner TTY required; no authorization created') from exc
    if answer != CONFIRMATION:
        raise ValueError('Authorization declined; no file written')
    write_once(WORK / 'authorization_v1.json', canonical(record))
    print('PHASE 2H-C AUTHORIZATION: CREATED')
    print('Authorization SHA256:', sha(canonical(record)))
    print('No oracle or candidate execution occurred during authorization.')


def input_from_tty(tty) -> str:
    sys.stdout.write('Authorization phrase: ')
    sys.stdout.flush()
    return tty.readline().rstrip('\r\n')


def verify_authorization(plan_sha: str) -> str:
    runner_sha = sha(checked_file(ROOT, 'phase2h_c_guarded_verify_v1.py'))
    snap_sha = verify_snapshot(DESIGN_SNAPSHOT, 'PHASE2H_C_GUARDED_DESIGN_SNAPSHOT_V1', plan_sha)
    want = canonical(authorization_record(plan_sha, snap_sha, runner_sha))
    have = checked_file(WORK, 'authorization_v1.json')
    if have != want:
        raise ValueError('Authorization/runner/plan binding mismatch')
    return sha(have)


def create_labels(plan: dict, inputs: dict, O) -> dict:
    tasks = {}
    for task, cases in inputs['tasks'].items():
        result = []
        for case in cases:
            expected = O.oracle_pair(task, case['args'])
            value = json.loads(json.dumps(expected, ensure_ascii=True, allow_nan=False))
            result.append({'id': case['id'], 'type': type(expected).__name__, 'value': value})
        tasks[task] = result
    return {'record_type': 'PHASE2H_C_TRUSTED_DUAL_ORACLE_DEVELOPMENT_LABELS_V1',
            'plan_sha256': sha(canonical(plan)), 'input_sha256': plan['input_sha256'],
            'oracle_sha256': PINNED['phase2f_oracles_v1.py'],
            'both_oracles_agree_required': True, 'tasks': tasks}


def label() -> None:
    plan, inputs, plan_sha = verify_plan()
    verify_authorization(plan_sha)
    if (WORK / 'labels_v1.json').exists():
        raise ValueError('Labels already exist; write-once')
    checked_file(ROOT, 'phase2f_oracles_v1.py', PINNED['phase2f_oracles_v1.py'])
    import phase2f_oracles_v1 as O
    raw = canonical(create_labels(plan, inputs, O))
    write_once(WORK / 'labels_v1.json', raw)
    print('PHASE 2H-C DUAL-ORACLE LABELS: CREATED')
    print('Labels SHA256:', sha(raw))
    print('Oracle checks:', len(TASKS) * N_PER_TASK)
    print('No candidate or Docker execution.')


def verify_labels(plan: dict, inputs: dict) -> tuple[dict, str]:
    raw = checked_file(WORK, 'labels_v1.json')
    labels = json.loads(raw)
    if (labels.get('record_type') != 'PHASE2H_C_TRUSTED_DUAL_ORACLE_DEVELOPMENT_LABELS_V1'
            or labels.get('plan_sha256') != sha(canonical(plan))
            or labels.get('input_sha256') != plan['input_sha256']
            or labels.get('oracle_sha256') != PINNED['phase2f_oracles_v1.py']):
        raise ValueError('Labels binding mismatch')
    if set(labels.get('tasks', {})) != set(TASKS):
        raise ValueError('Labels task scope mismatch')
    for task in TASKS:
        records, expected = inputs['tasks'][task], labels['tasks'][task]
        if (len(records) != N_PER_TASK or len(expected) != N_PER_TASK
                or [x['id'] for x in records] != [x['id'] for x in expected]):
            raise ValueError('Labels/input case alignment mismatch')
        for row in expected:
            if row['type'] not in ('int', 'list', 'tuple', 'dict', 'NoneType'):
                raise ValueError('Unexpected expected Python type')
    # Re-derive both trusted oracle outcomes on EVERY verification. This blocks
    # label edits even before the first candidate report binds the label digest.
    checked_file(ROOT, 'phase2f_oracles_v1.py', PINNED['phase2f_oracles_v1.py'])
    import phase2f_oracles_v1 as O
    if raw != canonical(create_labels(plan, inputs, O)):
        raise ValueError('Dual-oracle labels changed from deterministic derivation')
    return labels, sha(raw)


def typed_match(outcome: dict, expected: dict) -> bool:
    if not isinstance(outcome, dict):
        return False
    got = outcome.get('value')
    want = expected['value']
    return (outcome.get('status') == 'ok' and outcome.get('type') == expected['type']
            and type(got) is type(want) and got == want)


def classify(outcome: dict, expected: dict) -> str:
    if typed_match(outcome, expected):
        return 'pass'
    if not isinstance(outcome, dict):
        return 'invalid_worker_result'
    if outcome.get('status') == 'timeout':
        return 'timeout'
    if outcome.get('status') != 'ok':
        return 'runtime_or_worker_error'
    return 'semantic_mismatch'


def result_files() -> list[Path]:
    folder = WORK / 'attempts'
    return [folder / f'PH2HG-{i:03d}' for i in range(1, 17)]


def completed_results(plan: dict, labels_sha: str, inputs: dict | None = None, labels: dict | None = None) -> list[dict]:
    items = []
    paths = result_files()
    saw_missing = False
    for idx, folder in enumerate(paths):
        if not folder.exists() and not folder.is_symlink():
            saw_missing = True
            continue
        if saw_missing:
            raise ValueError('Non-contiguous candidate execution ledger')
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError('Unsafe execution record folder')
        relative = f'attempts/PH2HG-{idx+1:03d}'
        reserved = json.loads(checked_file(WORK, relative + '/reservation.json'))
        if (reserved.get('attempt_id') != plan['candidates'][idx]['attempt_id']
                or reserved.get('plan_sha256') != sha(canonical(plan))
                or reserved.get('source_sha256') != plan['candidates'][idx]['source_sha256']
                or reserved.get('labels_sha256') != labels_sha):
            raise ValueError('Reservation binding mismatch: ' + relative)
        final = folder / 'result_v1.json'
        if not final.is_file() or final.is_symlink():
            raise ValueError('AMBIGUOUS RESERVATION (no final result), DO NOT RETRY: ' + relative)
        raw = checked_file(WORK, relative + '/result_v1.json')
        report = json.loads(raw)
        if (report.get('attempt_id') != reserved['attempt_id']
                or report.get('plan_sha256') != reserved['plan_sha256']
                or report.get('labels_sha256') != labels_sha
                or report.get('source_sha256') != reserved['source_sha256']
                or report.get('case_count_recorded') != len(report.get('checks', []))
                or report.get('case_count_recorded', -1) > N_PER_TASK):
            raise ValueError('Candidate report binding/count mismatch')
        if (type(report.get('candidate_calls')) is not int
                or not (0 <= report['candidate_calls'] <= N_PER_TASK)
                or report['candidate_calls'] < len(report['checks'])
                or type(report.get('replay_calls')) is not int
                or not (0 <= report['replay_calls'] <= 1)
                or report.get('scored_faults') != 0
                or report.get('development_only') is not True):
            raise ValueError('Report budget/policy mismatch: ' + relative)
        if inputs is not None and labels is not None:
            task = plan['candidates'][idx]['task_id']
            cases = inputs['tasks'][task]
            wants = labels['tasks'][task]
            for pos, check in enumerate(report['checks']):
                if check.get('case_id') != cases[pos]['id']:
                    raise ValueError('Report case order changed: ' + relative)
                category = check.get('category')
                if category == 'pass':
                    if any(k in check for k in ('args', 'expected_value', 'candidate_result')):
                        raise ValueError('Passed check has invalid extra fields')
                else:
                    if (check.get('args') != cases[pos]['args']
                            or check.get('expected_value') != wants[pos]['value']
                            or check.get('expected_type') != wants[pos]['type']
                            or classify(check.get('candidate_result'), wants[pos]) != category):
                        raise ValueError('Report classification/evidence mismatch: ' + relative)
            if report['status'] == 'no_failure_detected_in_128_cases':
                if len(report['checks']) != N_PER_TASK or any(c['category'] != 'pass' for c in report['checks']):
                    raise ValueError('False all-pass report: ' + relative)
            if report['status'] == 'reproduced_semantic_mismatch_development_only':
                if (report['replay_calls'] != 1 or report.get('replay', {}).get('classification') != 'semantic_mismatch'
                        or not any(c['category'] == 'semantic_mismatch' for c in report['checks'])):
                    raise ValueError('False reproduced-fault status: ' + relative)
        items.append(report)
    return items


def audit() -> dict:
    plan, inputs, plan_sha = verify_plan()
    auth = verify_authorization(plan_sha)
    labels, labels_sha = verify_labels(plan, inputs)
    reports = completed_results(plan, labels_sha, inputs, labels)
    status = {}
    for report in reports:
        status[report['status']] = status.get(report['status'], 0) + 1
    print('PHASE 2H-C GUARDED EXECUTION AUDIT: PASS')
    print('Plan SHA256:', plan_sha)
    print('Authorization SHA256:', auth)
    print('Labels SHA256:', labels_sha)
    print('Candidate reports:', len(reports), '/16')
    print('Status counts:', json.dumps(status, sort_keys=True))
    print('Total screening candidate calls:', sum(r.get('candidate_calls', 0) for r in reports))
    print('Replays:', sum(r.get('replay_calls', 0) for r in reports))
    print('Scored faults: 0 (not authorized)')
    return {'plan': plan, 'labels_sha256': labels_sha, 'reports': reports}


def run_next() -> dict:
    plan, inputs, plan_sha = verify_plan()
    verify_authorization(plan_sha)
    _labels, labels_sha = verify_labels(plan, inputs)
    completed = completed_results(plan, labels_sha, inputs, _labels)
    idx = len(completed)
    if idx >= 16:
        raise ValueError('All 16 candidate screenings already recorded')
    candidate = plan['candidates'][idx]
    task = candidate['task_id']
    code = checked_file(ROOT, candidate['source_relative_path'], candidate['source_sha256']).decode('utf-8')
    from phase2a_validator import CASE_TIMEOUT as CURRENT_TIMEOUT, IMAGE, docker_execute, ensure_docker
    if CURRENT_TIMEOUT != CASE_TIMEOUT or not isinstance(IMAGE, str) or '@sha256:' not in IMAGE:
        raise ValueError('Pinned Docker executor contract differs')
    ensure_docker()  # check before reserving attempt
    reports_dir = WORK / 'attempts'
    if not reports_dir.exists():
        reports_dir.mkdir(exist_ok=False)
    name = candidate['attempt_id']
    dest = reports_dir / name
    ensure_new_dir(dest)
    reservation = {'record_type': 'PHASE2H_C_CANDIDATE_EXECUTION_RESERVATION_V1',
                   'attempt_id': name, 'task_id': task,
                   'plan_sha256': plan_sha, 'labels_sha256': labels_sha,
                   'source_sha256': candidate['source_sha256'],
                   'reserved_at_utc': utc_now(), 'no_retry_if_interrupted': True}
    write_once(dest / 'reservation.json', canonical(reservation))
    task_cases = inputs['tasks'][task]
    labels = _labels['tasks'][task]
    checks = []
    calls_attempted = 0
    first_semantic = None
    replay = None
    replay_calls = 0
    status = 'no_failure_detected_in_128_cases'
    error_category = None
    for offset in range(0, N_PER_TASK, BATCH):
        current = task_cases[offset:offset+BATCH]
        expected = labels[offset:offset+BATCH]
        # Revalidate source and authorization before every untrusted batch.
        checked_file(ROOT, candidate['source_relative_path'], candidate['source_sha256'])
        checked_file(WORK, 'labels_v1.json', labels_sha)
        verify_authorization(plan_sha)
        requests = [{'entry_point': candidate['entry_point'], 'args': case['args']} for case in current]
        calls_attempted += len(requests)
        try:
            outputs = docker_execute(code, requests)
        except (RuntimeError, OSError, ValueError) as exc:
            error_category = type(exc).__name__
            status = 'infrastructure_error_or_batch_ambiguity'
            break
        if len(outputs) != len(current):
            status = 'infrastructure_error_or_batch_ambiguity'
            error_category = 'InvalidWorkerResultCount'
            break
        for case, want, got in zip(current, expected, outputs):
            classification = classify(got, want)
            entry = {'case_id': case['id'], 'category': classification}
            if classification != 'pass':
                entry['candidate_result'] = got
                entry['expected_type'] = want['type']
                entry['expected_value'] = want['value']
                entry['args'] = case['args']
                if classification == 'semantic_mismatch' and first_semantic is None:
                    first_semantic = (case, want)
            checks.append(entry)
    if status != 'infrastructure_error_or_batch_ambiguity':
        categories = {x['category'] for x in checks}
        if 'semantic_mismatch' in categories:
            status = 'semantic_mismatch_observed_unconfirmed'
        elif categories & {'runtime_or_worker_error', 'timeout', 'invalid_worker_result'}:
            status = 'runtime_timeout_or_worker_failure'
        if first_semantic is not None:
            case, want = first_semantic
            try:
                checked_file(ROOT, candidate['source_relative_path'], candidate['source_sha256'])
                checked_file(WORK, 'labels_v1.json', labels_sha)
                verify_authorization(plan_sha)
                replay_calls = 1  # count attempted replay even if Docker reports an error
                outcome = docker_execute(code, [{'entry_point': candidate['entry_point'], 'args': case['args']}])
                replay_category = classify(outcome[0], want) if len(outcome) == 1 else 'invalid_worker_result'
                replay = {'case_id': case['id'], 'classification': replay_category,
                          'candidate_result': outcome[0] if len(outcome) == 1 else None}
                if replay_category == 'semantic_mismatch':
                    status = 'reproduced_semantic_mismatch_development_only'
                else:
                    status = 'semantic_mismatch_replay_inconclusive'
            except (RuntimeError, OSError, ValueError) as exc:
                replay = {'case_id': case['id'], 'classification': 'replay_infrastructure_error',
                          'error_category': type(exc).__name__}
                status = 'semantic_mismatch_replay_inconclusive'
    report = {'record_type': 'PHASE2H_C_GUARDED_CANDIDATE_SCREENING_REPORT_V1',
              'attempt_id': name, 'task_id': task, 'source_sha256': candidate['source_sha256'],
              'plan_sha256': plan_sha, 'labels_sha256': labels_sha,
              'case_count_recorded': len(checks), 'candidate_calls': calls_attempted,
              'replay_calls': replay_calls, 'checks': checks, 'replay': replay,
              'status': status, 'infrastructure_error_category': error_category,
              'scored_faults': 0, 'development_only': True}
    write_once(dest / 'result_v1.json', canonical(report))
    print('PHASE 2H-C CANDIDATE SCREENING: RECORDED')
    print(name, task, status)
    print('Candidate calls attempted:', calls_attempted, 'Replay calls attempted:', replay_calls)
    print('Cases under Docker only; no model API calls or scored faults.')
    return report


def run_all() -> None:
    audit()
    for _ in range(16):
        state = audit()
        if len(state['reports']) == 16:
            break
        report = run_next()
        if report['status'] in ('infrastructure_error_or_batch_ambiguity', 'semantic_mismatch_replay_inconclusive'):
            print('BATCH STOP: review nondefinitive outcome before further candidate execution')
            break
    print('PHASE 2H-C SEQUENTIAL SCREENING: STOPPED OR COMPLETED')
    audit()


def results_snapshot() -> None:
    audited = audit()
    if len(audited['reports']) != 16:
        raise ValueError('All 16 candidate reports required for results snapshot')
    plan_sha = sha(canonical(audited['plan']))
    files = {
        'phase2h_c_guarded_verify_v1.py': checked_file(ROOT, 'phase2h_c_guarded_verify_v1.py'),
        'results/phase2h/verification_gemini_v1/plan_v1.json': checked_file(WORK, 'plan_v1.json'),
        'results/phase2h/verification_gemini_v1/inputs_v1.json': checked_file(WORK, 'inputs_v1.json'),
        'results/phase2h/verification_gemini_v1/authorization_v1.json': checked_file(WORK, 'authorization_v1.json'),
        'results/phase2h/verification_gemini_v1/labels_v1.json': checked_file(WORK, 'labels_v1.json'),
    }
    for idx in range(1, 17):
        base = f'results/phase2h/verification_gemini_v1/attempts/PH2HG-{idx:03d}/'
        for filename in ('reservation.json', 'result_v1.json'):
            files[base + filename] = checked_file(ROOT, base + filename)
    copy_snapshot(RESULTS_SNAPSHOT, files, 'PHASE2H_C_GUARDED_RESULTS_SNAPSHOT_V1', plan_sha)
    print('PHASE 2H-C RESULTS SNAPSHOT: VERIFIED')


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    for cmd in ('preflight', 'prepare', 'verify', 'dry-run', 'snapshot-design', 'authorize',
                'label', 'run-next', 'run-all', 'audit', 'snapshot-results'):
        group.add_argument('--' + cmd, action='store_true')
    args = p.parse_args()
    if args.preflight:
        state = preflight()
        print('PHASE 2H-C READ-ONLY PREFLIGHT: PASS')
        print('Gemini acquisition snapshot SHA256:', state['acquisition']['manifest_sha256'])
        print('Pinned predecessor/source hashes:', len(PINNED))
        print('Acquisition candidates:', len(state['candidates']))
        print('No candidate, Docker, oracle output, model calls or writes')
    elif args.prepare:
        prepare()
    elif args.verify:
        _, _, plan_sha = verify_plan()
        print('PHASE 2H-C DESIGN VERIFICATION: PASS')
        print('Plan SHA256:', plan_sha)
        print('No candidate, Docker, oracle output, model calls or writes')
    elif args.dry_run:
        plan, inputs, plan_sha = verify_plan()
        print('PHASE 2H-C OFFLINE DRY RUN: PASS')
        print('Plan SHA256:', plan_sha)
        print('Candidates:', len(plan['candidates']), 'Inputs:', sum(map(len, inputs['tasks'].values())))
        print('Docker case budget max:', MAX_TOTAL_DOCKER_CASES)
        print('No candidate, Docker, oracle output or model execution')
    elif getattr(args, 'snapshot_design'):
        design_snapshot()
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
    else:
        results_snapshot()


if __name__ == '__main__':
    main()
