"""Phase 2H-B Gemini prospective LLM acquisition pilot (16 max; explicit permission).

DESIGN operations (--preflight/--prepare/--verify/--dry-run) use NO network.
Only --acquire-next, after --authorize and source/hash review, can contact
Google Gemini Developer API. No candidate, oracle, Docker, validation or held-out execution.
Do not rerun an attempted API call after an interrupted/ambiguous request.
"""
from __future__ import annotations
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import urllib.error
import urllib.request

import phase2h_a_registry_v1 as R

ROOT = Path(__file__).resolve().parent
PILOT = ROOT / 'results' / 'phase2h' / 'pilot_gemini_v2'
A_SNAPSHOT = Path.home() / 'ResearchEvidence' / 'phase2h_a_acquisition_design_v1'
DESIGN_SNAPSHOT = Path.home() / 'ResearchEvidence' / 'phase2h_b_gemini_pilot_design_v2'
FINAL_SNAPSHOT = Path.home() / 'ResearchEvidence' / 'phase2h_b_gemini_acquisition_v2'
TASKS = tuple(R.TASKS)
MODEL = 'gemini-3.8-flash'
API_URL = 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent'
PINNED = {
    'results/phase2h/phase2h_a_acquisition_protocol_draft_v1.json': 'ebfbbd13c82a1d154eac242fc2ec6154ff0194daf9a7976aa89a61de1504b1bf',
    'results/phase2h/phase2h_a_candidate_record_schema_v1.json': 'ba586751e259efa75d31c5238ef2e05e1d659c1d7f77118a6352610f92b0aa6b',
    'results/phase2h/phase2h_a_empty_cohort_ledger_v1.json': 'd97daed933676aa1ecf166034a8c3f90eea1afb0d57da70eb0d02a10a423109c',
    'results/phase2h/phase2h_a_review_gates_v1.md': 'db07fc01e9e27947951f07aa9eb644d913e481d44793c33f825307b2c8199841',
    'results/phase2h/phase2h_a_design_manifest_v1.json': '0a9f9aea659b04935a2e14d9f1dba18cd63e5140d95109b22d0ea5f786a51940',
    'phase2h_a_registry_v1.py': 'fb6b4ac700cf4a046243bc1c27d12483c3cde793c366e1f3dcb3b10b97add271',
    'phase2h_a_design_v1.py': 'b79a09586afda432e3ce396c5e29e3f6ca6cda242daa494d4f9811b0b54c8bce',
    'results/phase2g/phase2g_d_design_manifest_v1.json': 'a919f5ec8b99158c531420c4613d9269f9f1c02177500835d06888118471c968',
}
PHASE2F_MANIFEST = 'results/phase2f/primary_acquisition_cohort_manifest_v1.json'
PHASE2F_MANIFEST_SHA = '7ee24e3e21158355aa96d0ea9c9162a81fd6502af9cbe86451862ee5ed9e93cb'
MAX_REQUESTS = 16
MAX_OUTPUT_TOKENS = 4096
MAX_RAW_RESPONSE_BYTES = 2_000_000
MAX_PROMPT_BYTES = 24_000
TIMEOUT_SECONDS = 45
# No price estimate claimed: actual Gemini model pricing may vary with tier and thinking.
INDICATIVE_PRICE = None
OLD_OPENAI_PLAN_SHA256 = 'ffd0f850c06caf509855b86f46de16af8df7a52618f4df84101e346fa68aec11'
OLD_OPENAI_AUTH_SHA256 = 'ad78d5e6fe09a5fb82dc0fb0bceee017f0ad9f8fd07453a109b159b6605bb355'
OLD_OPENAI_ERROR_RESPONSE_SHA256 = '23e8ca3925c70e8ae7d69cdbbf0d418ced372632868df81515bfece393f5b639'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> bytes:
    return R.canonical(obj)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_root_file(relative: str, digest: str | None = None) -> bytes:
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts or p == Path('.'):
        raise ValueError('Unsafe relative path')
    path = ROOT / p
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Missing/symlink/escaping file: ' + relative)
    b = path.read_bytes()
    if digest is not None and sha(b) != digest:
        raise ValueError('SHA mismatch: ' + relative)
    return b


def assert_safe_dir(path: Path, *, new: bool = False) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Symlink directory forbidden: ' + str(path))
    if not path.resolve().is_relative_to(ROOT.resolve()) and path == PILOT:
        raise ValueError('Pilot directory escapes project')
    if new and (path.exists() or path.is_symlink()):
        raise ValueError('Write-once directory already exists: ' + str(path))


def verify_a_snapshot() -> str:
    p = A_SNAPSHOT / 'SNAPSHOT_MANIFEST.json'
    if not p.is_file() or p.is_symlink() or A_SNAPSHOT.is_symlink():
        raise ValueError('Phase 2H-A snapshot missing/unsafe')
    raw = p.read_bytes()
    data = json.loads(raw)
    inventory = data['evidence_file_sha256']
    if data['record_type'] != 'PHASE2H_A_LOCAL_SNAPSHOT_V1' or len(inventory) != 10 or data['count'] != 10:
        raise ValueError('Wrong 2H-A snapshot')
    if data['design_manifest_sha256'] != PINNED['results/phase2h/phase2h_a_design_manifest_v1.json']:
        raise ValueError('2H-A snapshot design mismatch')
    for rel, digest in inventory.items():
        x = Path(rel)
        child = A_SNAPSHOT / x
        if x.is_absolute() or '..' in x.parts or child.is_symlink() or not child.is_file() or not child.resolve().is_relative_to(A_SNAPSHOT.resolve()):
            raise ValueError('Unsafe snapshot child')
        if sha(child.read_bytes()) != digest:
            raise ValueError('Snapshot inventory hash mismatch: ' + rel)
    return sha(raw)


def verified_prompts() -> dict[str, tuple[str, bytes]]:
    # Reuse exact ORIGINAL generation prompts, previously used for Phase 2F direct
    # baseline. They are development-only and pinned in the frozen acquisition
    # manifest. No seed_cases, known mutant witnesses or candidate output read.
    original = json.loads(safe_root_file(PHASE2F_MANIFEST, PHASE2F_MANIFEST_SHA))
    inventory = original.get('artifacts_sha256')
    if not isinstance(inventory, dict):
        raise ValueError('Phase2F manifest lacks artifacts_sha256; STOP and inspect')
    prompts = {}
    for task in TASKS:
        folder = ROOT / 'generated' / 'phase2f' / ('HumanEval_' + task.split('/')[1])
        found = list(folder.glob('*_direct_001.prompt.txt'))
        if len(found) != 1:
            raise ValueError('Original direct prompt not unique for ' + task)
        path = found[0]
        rel = path.relative_to(ROOT).as_posix()
        if rel not in inventory:
            raise ValueError('Prompt not in frozen Phase2F artifact inventory: ' + rel)
        b = safe_root_file(rel, inventory[rel])
        if not (0 < len(b) <= MAX_PROMPT_BYTES):
            raise ValueError('Unexpected prompt size: ' + rel)
        if b'Generation strategy:' not in b or b'def ' not in b:
            raise ValueError('Prompt lacks recognized original-generation header')
        prompts[task] = (rel, b)
    return prompts


def verify_prior_openai_attempt() -> dict:
    """Preserve the failed, authorized OpenAI request as historical evidence."""
    rel = 'results/phase2h/pilot_v1/'
    for filename, expected in (
        ('plan_v1.json', OLD_OPENAI_PLAN_SHA256),
        ('authorization_v1.json', OLD_OPENAI_AUTH_SHA256),
        ('attempts/PH2HB-001/response.raw.json', OLD_OPENAI_ERROR_RESPONSE_SHA256),
    ):
        safe_root_file(rel + filename, expected)
    entry = json.loads(safe_root_file(rel + 'attempts/PH2HB-001/entry.json'))
    prov = entry['provenance']
    if not (prov['acquisition_attempt_id'] == 'PH2HB-001'
            and prov['task_id'] == 'HumanEval/129'
            and prov['provider_name'] == 'OpenAI'
            and prov['output_status'] == 'API_ERROR'
            and prov['http_status'] == 429
            and prov['raw_response_sha256'] == OLD_OPENAI_ERROR_RESPONSE_SHA256
            and entry['eligible_for_scoring'] is False):
        raise ValueError('Historic OpenAI error evidence changed; STOP')
    old_attempt_dir = ROOT / rel / 'attempts'
    if sorted(p.name for p in old_attempt_dir.iterdir()) != ['PH2HB-001']:
        raise ValueError('Unexpected historic OpenAI attempts; review before transition')
    return {'historic_provider': 'OpenAI', 'failed_attempt_id': 'PH2HB-001',
            'historic_error_response_sha256': OLD_OPENAI_ERROR_RESPONSE_SHA256,
            'error_status': 'HTTP_429_insufficient_quota_credit_balance_exhausted'}


def preflight() -> dict:
    for rel, digest in PINNED.items():
        safe_root_file(rel, digest)
    a = json.loads(safe_root_file('results/phase2h/phase2h_a_empty_cohort_ledger_v1.json'))
    if a['attempts'] or a['acquisition_authorized'] or a['candidate_execution_authorized'] or a['prospective_scored_development_faults']:
        raise ValueError('Phase 2H-A ledger unexpected state')
    if tuple(json.loads(safe_root_file('results/phase2h/phase2h_a_acquisition_protocol_draft_v1.json'))['development_task_ids']) != TASKS:
        raise ValueError('Task order mismatch')
    snapshot_sha = verify_a_snapshot()
    prior = verify_prior_openai_attempt()
    prompts = verified_prompts()
    return {'a_snapshot_sha256': snapshot_sha, 'verified_predecessors': len(PINNED) + 1, 'prompts': prompts, 'prior_openai_attempt': prior}


def planned_attempts(prompts: dict) -> list[dict]:
    attempts = []
    for i, task in enumerate(TASKS):
        for replicate in (1, 2):
            attempt_no = 2 * i + replicate
            attempts.append({
                'attempt_id': f'PH2HG-{attempt_no:03d}',
                'task_id': task,
                'prompt_file': f'prompts/HumanEval_{task.split("/")[1]}.txt',
                'prompt_sha256': sha(prompts[task][1]),
                'sampling_seed': 271000 + attempt_no,
                'temperature': 0.8 if replicate == 1 else 1.0,
                'max_completion_tokens': MAX_OUTPUT_TOKENS,
            })
    if len(attempts) != 16 or len({a['attempt_id'] for a in attempts}) != 16:
        raise ValueError('Pilot attempt cardinality mismatch')
    return attempts


def build_plan(audit: dict) -> dict:
    return {
        'record_type': 'PHASE2H_B_GEMINI_PILOT_PLAN_V2',
        'status': 'PREPARED_NOT_AUTHORIZED',
        'scope': 'eight_development_tasks_only',
        'provider': 'Google Gemini Developer API',
        'endpoint': API_URL,
        'api_model_exact_id': MODEL,
        'model_revision_if_known': None,
        'sampling_seed_note': 'Local slot IDs only; Gemini seed is NOT sent. Temperature variation is predeclared; no deterministic provider response implied.',
        'api_parameters': {'stream': False, 'top_p': 1.0, 'timeout_seconds': TIMEOUT_SECONDS, 'seed_sent_to_api': False, 'max_output_tokens': MAX_OUTPUT_TOKENS},
        'retry_policy': 'zero_automatic_retries; never repeat interrupted/uncertain calls',
        'max_requests': MAX_REQUESTS,
        'max_completion_tokens_per_request': MAX_OUTPUT_TOKENS,
        'max_generated_output_tokens_upper_bound': MAX_REQUESTS * MAX_OUTPUT_TOKENS,
        'max_prompt_bytes_each': MAX_PROMPT_BYTES,
        'max_response_bytes_each': MAX_RAW_RESPONSE_BYTES,
        'indicative_price_usd_per_million': INDICATIVE_PRICE,
        'cost_limitation': 'No programmatic USD cap or guarantee; verify Gemini Developer API pricing and account-side spending controls before authorizing.',
        'stop_conditions': ['16_reserved_attempt_slots', 'integrity_or_auth_failure', 'ambiguous_incomplete_attempt_must_be_reviewed'],
        'attempts': planned_attempts(audit['prompts']),
        'source_pins_sha256': dict(PINNED) | {PHASE2F_MANIFEST: PHASE2F_MANIFEST_SHA},
        'parent_snapshot_manifest_sha256': audit['a_snapshot_sha256'],
        'runner_sha256': sha(safe_root_file('phase2h_b_gemini_v2.py')),
        'registry_sha256': PINNED['phase2h_a_registry_v1.py'],
        'candidate_execution_authorized': False,
        'fault_confirmation_authorized': False,
        'model_calls_authorized_by_plan': False,
        'validation_or_heldout_access': False,
        'calibration_witnesses_supplied_as_special_testing_inputs': False,
        'prompt_disclosure_limitation': 'Original task descriptions contain public examples; some may equal published calibration witnesses. This pilot is NOT blind.',
        'preserve_all_attempts': True,
        'scored_faults': 0,
        'prior_openai_attempt': audit['prior_openai_attempt'],
    }


def read_pilot_file(rel: str) -> bytes:
    p = Path(rel)
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('Unsafe pilot path')
    f = PILOT / p
    if f.is_symlink() or not f.is_file() or not f.resolve().is_relative_to(PILOT.resolve()):
        raise ValueError('Missing/unsafe pilot file: ' + rel)
    return f.read_bytes()


def prepare() -> None:
    audit = preflight()
    assert_safe_dir(PILOT, new=True)
    plan = build_plan(audit)
    plan_bytes = canonical(plan)
    # Write-once: directory creation cannot replace an earlier run/plan.
    PILOT.mkdir(parents=True, exist_ok=False)
    (PILOT / 'prompts').mkdir(exist_ok=False)
    for task, (_, b) in audit['prompts'].items():
        path = PILOT / f'prompts/HumanEval_{task.split("/")[1]}.txt'
        with path.open('xb') as f:
            f.write(b)
    with (PILOT / 'plan_v1.json').open('xb') as f:
        f.write(plan_bytes)
    print('PHASE 2H-B PILOT PLAN: PREPARED')
    print('Plan SHA256:', sha(plan_bytes))
    print('Attempt slots:', len(plan['attempts']))
    print('Model:', MODEL)
    print('Acquisition authorization: NOT GRANTED')
    print('No model calls or candidate execution.')


def verify_plan() -> tuple[dict, str]:
    if PILOT.is_symlink() or (PILOT / 'prompts').is_symlink() or PILOT.parent.is_symlink():
        raise ValueError('Symlink pilot directory forbidden')
    audit = preflight()
    expected = canonical(build_plan(audit))
    got = read_pilot_file('plan_v1.json')
    if expected != got:
        raise ValueError('Pilot plan changed or source hash drift')
    plan = json.loads(got)
    for item in plan['attempts']:
        b = read_pilot_file(item['prompt_file'])
        if sha(b) != item['prompt_sha256'] or b != audit['prompts'][item['task_id']][1]:
            raise ValueError('Pilot prompt differs from frozen original')
    if plan['max_requests'] != 16 or plan['model_calls_authorized_by_plan'] or plan['candidate_execution_authorized']:
        raise ValueError('Pilot plan authorization state invalid')
    return plan, sha(got)


def dry_run() -> None:
    plan, digest = verify_plan()
    print('PHASE 2H-B OFFLINE DRY RUN: PASS')
    print('Plan SHA256:', digest)
    print('Model:', plan['api_model_exact_id'])
    print('Attempts:', len(plan['attempts']))
    for item in plan['attempts']:
        print(item['attempt_id'], item['task_id'], 'seed=' + str(item['sampling_seed']),
              'temperature=' + str(item['temperature']), item['prompt_sha256'][:12])
    print('No model, Docker, oracle or candidate execution.')


def authorization_record(plan_sha: str, code_sha: str) -> dict:
    return {
        'record_type': 'PHASE2H_B_OWNER_GEMINI_ACQUISITION_AUTHORIZATION_V2',
        'status': 'OWNER_SELF_ATTESTED_LIMITED_PILOT',
        'plan_sha256': plan_sha,
        'runner_sha256': code_sha,
        'approved_provider': 'Google Gemini Developer API',
        'approved_model_exact_id': MODEL,
        'approved_number_of_requests': 16,
        'approved_api_host': 'generativelanguage.googleapis.com',
        'approved_max_output_tokens_each': MAX_OUTPUT_TOKENS,
        'owner_approved': True,
        'new_docker_runs': False,
        'execute_candidate_code': False,
        'run_oracles': False,
        'access_validation_heldout': False,
        'scored_benchmark_authorized': False,
        'independent_review': False,
    }


def authorize() -> None:
    plan, digest = verify_plan()
    if (PILOT / 'authorization_v1.json').exists() or (PILOT / 'attempts').exists():
        raise ValueError('Existing authorization or attempts; STOP')
    print('PHASE 2H-B EXPLICIT ACQUISITION AUTHORIZATION')
    print('Plan SHA256:', digest)
    print('Exact model:', MODEL)
    print('Scope: 2 attempts per task on 8 development tasks')
    print('Max requests: 16, no automatic retries, 4096 max output tokens each')
    print('Potential API charges; account spending limits are NOT enforced by script')
    print('No candidate/oracle/Docker execution, no validation/heldout, no scoring')
    phrase = 'AUTHORIZE 16 GEMINI ACQUISITIONS'
    print('Type ' + phrase + ' to authorize: ', end='', flush=True)
    with open('/dev/tty', 'r', encoding='utf-8') as tty:
        response = tty.readline().strip()
    if response != phrase:
        raise ValueError('Owner did NOT authorize model acquisition')
    raw = canonical(authorization_record(digest, sha(safe_root_file('phase2h_b_gemini_v2.py'))))
    with (PILOT / 'authorization_v1.json').open('xb') as f:
        f.write(raw)
    print('PHASE 2H-B AUTHORIZATION: CREATED')
    print('Authorization SHA256:', sha(raw))
    print('No model call made.')


def verify_authorization(plan_sha: str) -> str:
    raw = read_pilot_file('authorization_v1.json')
    expected = canonical(authorization_record(plan_sha, sha(safe_root_file('phase2h_b_gemini_v2.py'))))
    if raw != expected:
        raise ValueError('Authorization invalid or not bound to exact plan/runner')
    return sha(raw)


def api_key_from_env() -> str:
    # No implicit .env reading, reducing accidental collection of secrets.
    google_key = os.environ.get('GOOGLE_API_KEY', '').strip()
    gemini_key = os.environ.get('GEMINI_API_KEY', '').strip()
    if google_key and gemini_key and google_key != gemini_key:
        raise ValueError('GOOGLE_API_KEY and GEMINI_API_KEY disagree; choose one securely')
    key = google_key or gemini_key
    if not key or len(key) < 12 or '\n' in key or '\r' in key:
        raise ValueError('Set GOOGLE_API_KEY or GEMINI_API_KEY in shell environment; never print it')
    return key


def request_payload(prompt: str, item: dict) -> dict:
    return {
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {
            'temperature': item['temperature'],
            'topP': 1.0,
            'maxOutputTokens': item['max_completion_tokens'],
        },
    }


def real_transport(payload: dict, key: str) -> tuple[int, bytes]:
    request = urllib.request.Request(
        API_URL, data=json.dumps(payload, separators=(',', ':')).encode('utf-8'),
        method='POST',
        headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
    )
    # Never automatically retry a potentially billable/ambiguous call.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            return int(response.status), response.read(MAX_RAW_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read(MAX_RAW_RESPONSE_BYTES + 1)


def parsed_response(status: int, raw: bytes) -> tuple[str, bytes | None, dict]:
    extra = {'http_status': status, 'error_category': None,
             'tokens_in': None, 'tokens_out': None,
             'thoughts_tokens_if_known': None, 'total_tokens_if_known': None,
             'cost_usd_if_known': None,
             'provider_request_id_if_available': None,
             'api_model_revision_if_known': None, 'finish_reason': None,
             'cost_usd_estimate_if_usage_available': None}
    if len(raw) > MAX_RAW_RESPONSE_BYTES:
        extra['error_category'] = 'OVERSIZE_HTTP_RESPONSE'
        return 'REJECTED_BY_ACQUISITION_GATE', None, extra
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        extra['error_category'] = 'INVALID_PROVIDER_JSON'
        return 'API_ERROR', None, extra
    if not isinstance(data, dict):
        extra['error_category'] = 'INVALID_PROVIDER_BODY'
        return 'API_ERROR', None, extra
    extra['provider_request_id_if_available'] = data.get('responseId') if isinstance(data.get('responseId'), str) else None
    extra['api_model_revision_if_known'] = data.get('modelVersion') if isinstance(data.get('modelVersion'), str) else None
    usage = data.get('usageMetadata', {})
    if isinstance(usage, dict):
        for key, out in (('promptTokenCount', 'tokens_in'), ('candidatesTokenCount', 'tokens_out'),
                         ('thoughtsTokenCount', 'thoughts_tokens_if_known'),
                         ('totalTokenCount', 'total_tokens_if_known')):
            val = usage.get(key)
            if type(val) is int and val >= 0:
                extra[out] = val
    if status != 200:
        extra['error_category'] = 'HTTP_' + str(status)
        return 'API_ERROR', None, extra
    candidates = data.get('candidates', [])
    if not isinstance(candidates, list) or not candidates:
        extra['error_category'] = 'NO_CANDIDATES'
        return 'NO_OUTPUT', None, extra
    candidate = candidates[0]
    if not isinstance(candidate, dict):
        extra['error_category'] = 'INVALID_CANDIDATE'
        return 'NO_OUTPUT', None, extra
    extra['finish_reason'] = candidate.get('finishReason')
    content = candidate.get('content', {})
    parts = content.get('parts', []) if isinstance(content, dict) else []
    if not isinstance(parts, list):
        extra['error_category'] = 'NO_TEXT_CONTENT'
        return 'NO_OUTPUT', None, extra
    text_parts = []
    for part in parts:
        if isinstance(part, dict) and part.get('thought') is not True and isinstance(part.get('text'), str):
            text_parts.append(part['text'])
    text = ''.join(text_parts)
    if not text:
        extra['error_category'] = 'NO_TEXT_CONTENT'
        return 'NO_OUTPUT', None, extra
    source = text.encode('utf-8')
    if len(source) > R.MAX_SOURCE_BYTES:
        extra['error_category'] = 'SOURCE_TOO_LARGE'
        return 'REJECTED_BY_ACQUISITION_GATE', None, extra
    return 'RECEIVED', source, extra


def attempt_dir(item: dict) -> Path:
    return PILOT / 'attempts' / item['attempt_id']


def completed_attempts(plan: dict) -> list[dict]:
    """Full integrity audit of settled prefix; incomplete reservations block runs."""
    entries = []
    parent = PILOT / 'attempts'
    if parent.is_symlink():
        raise ValueError('Symlink attempts parent')
    if not parent.exists():
        return []
    known = {a['attempt_id'] for a in plan['attempts']}
    if set(p.name for p in parent.iterdir()) - known:
        raise ValueError('Unexpected attempt directory')
    for item in plan['attempts']:
        folder = attempt_dir(item)
        if not folder.exists():
            if any(attempt_dir(later).exists() for later in plan['attempts'][len(entries)+1:]):
                raise ValueError('Attempt gap detected')
            break
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError('Unsafe attempt folder')
        reservation = json.loads(read_pilot_file(f'attempts/{item["attempt_id"]}/reservation.json'))
        if reservation['attempt_id'] != item['attempt_id'] or reservation['task_id'] != item['task_id']:
            raise ValueError('Reservation mismatch')
        entrypath = f'attempts/{item["attempt_id"]}/entry.json'
        if not (folder / 'entry.json').is_file():
            raise ValueError('Incomplete reserved attempt: DO NOT REPEAT request; inspect manually')
        entry = json.loads(read_pilot_file(entrypath))
        prov = entry['provenance']
        if (prov['acquisition_attempt_id'] != item['attempt_id'] or
                prov['task_id'] != item['task_id'] or
                prov['generation_prompt_sha256'] != item['prompt_sha256'] or
                prov['acquisition_protocol_sha256'] != sha(read_pilot_file('plan_v1.json')) or
                prov['api_model_exact_id'] != MODEL or
                prov['sampling_seed'] != item['sampling_seed']):
            raise ValueError('Ledger provenance binding mismatch')
        R.validate_attempt_metadata(prov)
        req = request_payload(read_pilot_file(item['prompt_file']).decode('utf-8'), item)
        if reservation['request_sha256'] != sha(canonical(req)) or reservation['plan_sha256'] != prov['acquisition_protocol_sha256']:
            raise ValueError('Reservation request binding mismatch')
        response = read_pilot_file(f'attempts/{item["attempt_id"]}/response.raw.json')
        if sha(response) != entry['provenance']['raw_response_sha256']:
            raise ValueError('Response tampering')
        expected_outcome, expected_source, expected_details = parsed_response(prov['http_status'], response)
        if prov['output_status'] != expected_outcome or any(prov.get(key) != value for key, value in expected_details.items()):
            raise ValueError('Ledger outcome does not match raw API response')
        if entry['provenance']['output_status'] == 'RECEIVED':
            source = read_pilot_file(f'attempts/{item["attempt_id"]}/source.raw.txt')
            if source != expected_source or entry['static_intake'] != R.static_source_fingerprint(source):
                raise ValueError('Source/raw API response mismatch')
        else:
            if (folder / 'source.raw.txt').exists():
                raise ValueError('Non-RECEIVED record has unexpected source')
        entries = R.register_in_memory(entries, entry)
    return entries


def acquire_next(transport=None, key=None) -> dict:
    plan, plan_sha = verify_plan()
    verify_authorization(plan_sha)
    completed = completed_attempts(plan)
    if len(completed) == len(plan['attempts']):
        raise ValueError('Pilot complete: 16/16 attempts already recorded')
    item = plan['attempts'][len(completed)]
    prompt_raw = read_pilot_file(item['prompt_file'])
    if sha(prompt_raw) != item['prompt_sha256']:
        raise ValueError('Prompt changed')
    if key is None:
        key = api_key_from_env()
    if transport is None:
        transport = real_transport
    payload = request_payload(prompt_raw.decode('utf-8'), item)
    # Reserve BEFORE network. Any interruption is ambiguous and MUST NOT retry.
    folder = attempt_dir(item)
    (PILOT / 'attempts').mkdir(exist_ok=True)
    folder.mkdir(exist_ok=False)
    reservation = {'attempt_id': item['attempt_id'], 'task_id': item['task_id'],
                   'reserved_at_utc': utc_now(), 'request_sha256': sha(canonical(payload)),
                   'plan_sha256': plan_sha,
                   'ambiguous_on_interruption': True}
    with (folder / 'reservation.json').open('xb') as f:
        f.write(canonical(reservation))
    try:
        status, raw = transport(payload, key)
    except Exception as exc:  # Never silently resend network call.
        status, raw = 0, canonical({'transport_error_type': type(exc).__name__})
    if not isinstance(raw, bytes) or type(status) is not int:
        raise ValueError('Transport contract error: reserved request ambiguous')
    # Always preserve raw response body unchanged, even for HTTP errors.
    if len(raw) > MAX_RAW_RESPONSE_BYTES:
        # preserve data as returned even if over cap; no parsing/execution.
        pass
    with (folder / 'response.raw.json').open('xb') as f:
        f.write(raw)
    outcome, source, details = parsed_response(status, raw)
    if source is not None:
        with (folder / 'source.raw.txt').open('xb') as f:
            f.write(source)
    metadata = {
        'acquisition_attempt_id': item['attempt_id'],
        'task_id': item['task_id'],
        'origin': 'prospective_llm_generated',
        'model_id_or_mutator': MODEL,
        'acquisition_policy_id': 'PH2HG.PILOT.V2',
        'output_status': outcome,
        'generation_prompt_sha256': item['prompt_sha256'],
        'provider_name': 'Google Gemini Developer API',
        'api_model_exact_id': MODEL,
        'utc_timestamp': utc_now(),
        'sampling_seed': item['sampling_seed'],
        'sampling_seed_sent_to_provider': False,
        'temperature': item['temperature'],
        'top_p': 1.0,
        'max_output_tokens': MAX_OUTPUT_TOKENS,
        'raw_response_sha256': sha(raw),
        'raw_source_relative_path': f'attempts/{item["attempt_id"]}/source.raw.txt' if source is not None else None,
        'SDK_version': 'stdlib_urllib_gemini_rest_no_sdk',
        'acquisition_protocol_sha256': plan_sha,
        'actual_request_sha256': reservation['request_sha256'],
        **details,
    }
    entry = R.record_attempt(metadata, source)
    entry['retention_notice'] = 'Raw response retained; no correctness judgment or candidate execution'
    with (folder / 'entry.json').open('xb') as f:
        f.write(canonical(entry))
    print('PHASE 2H-B ACQUISITION ATTEMPT: RECORDED')
    print(item['attempt_id'], item['task_id'], outcome)
    print('Response SHA256:', sha(raw))
    print('Acquired attempts:', len(completed) + 1, '/', len(plan['attempts']))
    print('Fault verification: NOT PERFORMED; scoring: NOT AUTHORIZED')
    return entry


def audit() -> dict:
    plan, plan_sha = verify_plan()
    complete = completed_attempts(plan)
    summary = R.summarize_ledger(complete)
    print('PHASE 2H-B ACQUISITION AUDIT: PASS')
    print('Plan SHA256:', plan_sha)
    print('Registered acquisition attempts:', len(complete), '/ 16')
    print('Status counts:', json.dumps(summary['outcomes'], sort_keys=True))
    print('AST duplicate attempts:', summary['ast_duplicate_attempts'])
    print('Confirmed faulty programs:', 0)
    print('No candidate/oracle/Docker execution; no scored faults.')
    return {'summary': summary, 'entries': complete}


def snapshot_design() -> None:
    plan, plan_sha = verify_plan()
    if DESIGN_SNAPSHOT.exists() or DESIGN_SNAPSHOT.is_symlink():
        raise ValueError('Design snapshot exists')
    files = ['results/phase2h/pilot_gemini_v2/plan_v1.json', 'phase2h_b_gemini_v2.py',
             'test_phase2h_b_gemini_v2.py', 'README_PHASE2H_B_GEMINI_V2.md',
             'phase2h_a_registry_v1.py', 'results/phase2h/phase2h_a_design_manifest_v1.json']
    files += ['results/phase2h/pilot_gemini_v2/' + a['prompt_file'] for a in plan['attempts'][::2]]
    files += ['results/phase2h/pilot_v1/plan_v1.json', 'results/phase2h/pilot_v1/authorization_v1.json', 'results/phase2h/pilot_v1/attempts/PH2HB-001/entry.json', 'results/phase2h/pilot_v1/attempts/PH2HB-001/response.raw.json']
    # no authorization or model execution required to snapshot design.
    copy_snapshot(DESIGN_SNAPSHOT, files, 'PHASE2H_B_GEMINI_DESIGN_SNAPSHOT_V2', plan_sha)
    print('PHASE 2H-B PILOT DESIGN SNAPSHOT: VERIFIED')
    print('Location:', DESIGN_SNAPSHOT)


def snapshot_acquisition() -> None:
    plan, plan_sha = verify_plan()
    verify_authorization(plan_sha)
    entries = completed_attempts(plan)
    if len(entries) != MAX_REQUESTS:
        raise ValueError('Complete all 16 slots before acquisition snapshot')
    if FINAL_SNAPSHOT.exists() or FINAL_SNAPSHOT.is_symlink():
        raise ValueError('Acquisition snapshot already exists')
    files = ['results/phase2h/pilot_gemini_v2/plan_v1.json',
             'results/phase2h/pilot_gemini_v2/authorization_v1.json',
             'phase2h_b_gemini_v2.py', 'phase2h_a_registry_v1.py']
    for item in plan['attempts']:
        folder = 'results/phase2h/pilot_gemini_v2/attempts/' + item['attempt_id'] + '/'
        for name in ('reservation.json', 'response.raw.json', 'entry.json'):
            files.append(folder + name)
        if (PILOT / 'attempts' / item['attempt_id'] / 'source.raw.txt').exists():
            files.append(folder + 'source.raw.txt')
    files += ['results/phase2h/pilot_gemini_v2/' + a['prompt_file'] for a in plan['attempts'][::2]]
    files += ['results/phase2h/pilot_v1/plan_v1.json', 'results/phase2h/pilot_v1/authorization_v1.json', 'results/phase2h/pilot_v1/attempts/PH2HB-001/entry.json', 'results/phase2h/pilot_v1/attempts/PH2HB-001/response.raw.json']
    copy_snapshot(FINAL_SNAPSHOT, files, 'PHASE2H_B_GEMINI_ACQUISITION_SNAPSHOT_V2', plan_sha)
    print('PHASE 2H-B PILOT ACQUISITION SNAPSHOT: VERIFIED')
    print('Location:', FINAL_SNAPSHOT)


def copy_snapshot(where: Path, files: list[str], kind: str, plan_sha: str) -> None:
    if where.is_symlink() or where.parent.is_symlink() or where.exists():
        raise ValueError('Snapshot directory already exists/unsafe')
    if where.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Snapshot must be outside active project')
    sources = {rel: safe_root_file(rel) for rel in sorted(set(files))}
    where.mkdir(parents=True, exist_ok=False)
    inventory = {}
    for rel, raw in sources.items():
        path = where / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as f:
            f.write(raw)
        if sha(path.read_bytes()) != sha(raw):
            raise ValueError('Snapshot copy failure')
        inventory[rel] = sha(raw)
    manifest = {'record_type': kind, 'plan_sha256': plan_sha,
                'source_sha256': inventory, 'source_count': len(inventory),
                'not_immutable_or_off_device': True,
                'candidate_execution_performed': False,
                'candidate_faults_verified': False}
    raw = canonical(manifest)
    with (where / 'SNAPSHOT_MANIFEST.json').open('xb') as f:
        f.write(raw)
    print('Snapshot evidence files:', len(inventory))
    print('Snapshot manifest SHA256:', sha(raw))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group(required=True)
    for x in ('preflight', 'prepare', 'verify', 'dry-run', 'authorize', 'acquire-next', 'audit', 'snapshot-design', 'snapshot-acquisition'):
        flags.add_argument('--' + x, action='store_true')
    args = parser.parse_args()
    if args.preflight:
        result = preflight()
        print('PHASE 2H-B READ-ONLY PREFLIGHT: PASS')
        print('Frozen predecessor hashes verified:', result['verified_predecessors'])
        print('Original prompts verified:', len(result['prompts']))
        print('Phase 2H-A snapshot SHA256:', result['a_snapshot_sha256'])
        print('No files written or model/Docker/candidate/oracle calls')
    elif args.prepare:
        prepare()
    elif args.verify:
        _, digest = verify_plan()
        print('PHASE 2H-B PILOT PLAN VERIFICATION: PASS')
        print('Plan SHA256:', digest)
        print('No model, candidate or oracle execution')
    elif args.dry_run:
        dry_run()
    elif args.authorize:
        authorize()
    elif args.acquire_next:
        acquire_next()
    elif args.audit:
        audit()
    elif args.snapshot_design:
        snapshot_design()
    else:
        snapshot_acquisition()


if __name__ == '__main__':
    main()
