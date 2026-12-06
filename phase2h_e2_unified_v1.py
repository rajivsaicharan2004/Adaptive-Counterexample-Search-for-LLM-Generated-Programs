#!/usr/bin/env python3
"""Phase 2H-E2 A-D unified research workflow, development-only.

A: offline prompt review and frozen design.
B: explicitly authorized, write-once Google Gemini REST acquisition (max 100).
C: static screening and per-benchmark semantic-execution READINESS only.
D: honest reporting; cannot claim fault yield without independently authorized
   benchmark-native oracle/test evidence and isolated execution.

NO untrusted generated program is imported or executed by this tool.
NO Docker execution or scored benchmarking is implemented or authorized.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'results/phase2h/e2_unified_v1'
DESIGN_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e2_unified_design_v1'
ACQUISITION_SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e2_unified_acquisition_v1'
D_SNAPSHOT_SHA = 'ebba95133a2d5fa8b63cd16b54017533891402db499e0a61b241b11c529b6e85'
D_PLAN_SHA = 'e79192f868b97e9df9c0578df1ed7a8b105de9c150e94e8959d5ff4713655cc0'
D_SCRIPT_SHA = '853db84c8d5d091e6ca708e47ab7c1efda0a828b034457f010850b98bfb7ecf3'
E1_RESULTS_SHA = '7f8df921a0e129bb8f6ede90e085089997ab097c98bf7385e0a7b221ce22fb46'
E1_SCRIPT_SHA = '17d95138fd394038cd793a4eb2548019cf501798bd56665148def33ca54aa7ed'
E1_PLAN_SHA = '63039c785e8bed2888ac6fc4933fbad5df35ebf5ad2b8924e5559d467cdd6da8'
MODEL = 'gemini-3.8-flash'  # Preserves user's previously used actual Gemini API model identifier.
API_URL = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent'
DATASETS = ('mbpp_plus', 'livecodebench', 'bigcodebench_hard')
COUNTS = {'mbpp_plus': 20, 'livecodebench': 20, 'bigcodebench_hard': 10}
MAX_ATTEMPTS = 100
MAX_OUTPUT_TOKENS = 8192
MAX_PROMPT_BYTES = 80000
MAX_RESPONSE_BYTES = 3_000_000
TIMEOUT_SECONDS = 90
AUTH_PHRASE = 'AUTHORIZE PHASE 2H-E2 100 GEMINI ACQUISITIONS'
BASE_INSTRUCTION = (
    'Produce a complete correct Python 3.11 solution to the programming problem below. '
    'Return ONLY Python code, without markdown code fences or explanation. '
    'Use only the problem description supplied. Do not invent test or reference outputs.\n'
)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + '\n').encode('utf-8')


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_read(base: Path, rel: str, digest: str | None = None, limit=32_000_000) -> bytes:
    if not isinstance(rel, str) or not rel or '\\' in rel or '\x00' in rel:
        raise ValueError('Unsafe relative path')
    parts = PurePosixPath(rel)
    if parts.is_absolute() or not parts.parts or any(x in ('.','..') for x in parts.parts):
        raise ValueError('Unsafe relative path')
    p = base.joinpath(*parts.parts)
    if base.is_symlink() or p.is_symlink() or not p.is_file() or p.stat().st_size > limit:
        raise ValueError('Missing, oversized or symlinked file: ' + str(p))
    if not p.resolve().is_relative_to(base.resolve()):
        raise ValueError('File escapes base')
    for parent in p.parents:
        if parent == base:
            break
        if parent.is_symlink():
            raise ValueError('Symlink ancestor')
    raw = p.read_bytes()
    if digest and sha(raw) != digest:
        raise ValueError('SHA-256 integrity mismatch: ' + rel)
    return raw


def write_once(path: Path, raw: bytes) -> None:
    if path.is_symlink() or not path.parent.is_dir() or path.parent.is_symlink():
        raise ValueError('Unsafe write-once path: ' + str(path))
    with path.open('xb') as fp:
        fp.write(raw)


def new_dir(path: Path) -> None:
    if path.exists() or path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Destination exists/unsafe; do not delete or overwrite: ' + str(path))
    path.mkdir(parents=True, exist_ok=False)


def pinned_snapshot(folder: Path, expect_digest: str, record_type: str, expect_plan: str, count: int) -> dict:
    mraw = safe_read(folder, 'SNAPSHOT_MANIFEST.json', expect_digest)
    meta = json.loads(mraw)
    inventory = meta.get('source_sha256')
    if (meta.get('record_type') != record_type or meta.get('plan_sha256') != expect_plan
            or meta.get('source_count') != count or not isinstance(inventory, dict)
            or len(inventory) != count):
        raise ValueError('Predecessor snapshot identity/inventory mismatch')
    for rel, expected in inventory.items():
        safe_read(folder, rel, expected)
        safe_read(ROOT, rel, expected)
    return meta


def predecessor() -> tuple[dict, dict]:
    """Read-only, on the actual Mac verifies BOTH predecessor experiment snapshots."""
    safe_read(ROOT, 'phase2h_d_unified_design_v1_1.py', D_SCRIPT_SHA)
    safe_read(ROOT, 'phase2h_e1_fault_yield_v1.py', E1_SCRIPT_SHA)
    pinned_snapshot(Path.home() / 'ResearchEvidence/phase2h_d_unified_design_v1_1',
                    D_SNAPSHOT_SHA, 'PHASE2HD_UNIFIED_DESIGN_SNAPSHOT_V1_1', D_PLAN_SHA, 14)
    e1_evidence = pinned_snapshot(Path.home() / 'ResearchEvidence/phase2h_e1_fault_yield_results_v1',
                    E1_RESULTS_SHA, 'PHASE2H_E1_RESULTS_SNAPSHOT_V1', E1_PLAN_SHA, 37)
    import phase2h_d_unified_design_v1_1 as D  # exact pinned source
    plan, _, d_sha = D.verify_design()
    if d_sha != D_PLAN_SHA:
        raise ValueError('Phase 2H-D plan altered')
    if (plan.get('acquisition_authorized') is not False or
            plan.get('scored_evaluation_authorized') is not False):
        raise ValueError('Phase 2H-D permissions altered')
    # Verify the archived report bytes, rather than re-running 1270 trusted oracles
    # during each future Gemini attempt. The E1 snapshot was audited on freezing.
    reports = []
    for i in range(1, 17):
        rel = f'results/phase2h/e1_fault_yield_v1/attempts/PH2HG-{i:03d}/result_v1.json'
        if rel not in e1_evidence['source_sha256']:
            raise ValueError('Missing pinned E1 candidate result')
        rep = json.loads(safe_read(ROOT, rel, e1_evidence['source_sha256'][rel]))
        if (rep.get('attempt_id') != f'PH2HG-{i:03d}' or
                rep.get('status') != 'no_failure_detected_in_finite_screening' or
                rep.get('replay_calls') != 0 or rep.get('scored_faults') != 0):
            raise ValueError('Phase 2H-E1 frozen result unexpected')
        reports.append(rep)
    if sum(r['candidate_calls'] for r in reports) != 2540:
        raise ValueError('Phase 2H-E1 frozen screening total changed')
    return plan, {'d_snapshot_sha256': D_SNAPSHOT_SHA, 'd_plan_sha256': D_PLAN_SHA,
                  'e1_results_sha256': E1_RESULTS_SHA, 'e1_candidate_reports': len(reports)}


def generation_prompt(dataset: str, row: dict) -> str:
    content = row['prompt']
    if not isinstance(content, str) or not content.strip():
        raise ValueError('Empty original prompt')
    if dataset == 'mbpp_plus':
        extras = ('Implement the requested function named ' + row['entry_point'] + '. '\
                  'Preserve the documented argument/return behavior.\n')
    elif dataset == 'livecodebench':
        starter = row.get('starter_code', '')
        if not isinstance(starter, str) or len(starter) > 20000:
            raise ValueError('Invalid LiveCodeBench starter code')
        extras = ('Use the input/output and entry-point conventions of the problem exactly; '
                  'some tasks use stdin/stdout, while others supply a class or function starter.\n')
        if starter.strip():
            extras += '\nProvided starter code:\n' + starter + '\n'
    elif dataset == 'bigcodebench_hard':
        extras = ('Implement the function named ' + row['entry_point'] + '. '
                  'Use libraries only if the task requires them; do not install packages or make network requests.\n')
    else:
        raise ValueError('Unknown dataset')
    prompt = (BASE_INSTRUCTION + extras + '\nProblem:\n' + content.strip() + '\n')
    if len(prompt.encode('utf-8')) > MAX_PROMPT_BYTES:
        raise ValueError('Prompt exceeds cap')
    return prompt


def blueprint(dplan: dict) -> tuple[dict, dict]:
    """Deterministic plan from frozen D *development* list; no reserved tasks."""
    files = {}
    attempts = []
    tasks = []
    for dataset in DATASETS:
        section = dplan['benchmarks'][dataset]
        dev = section['development_tasks']
        if len(dev) != COUNTS[dataset] or section.get('reserved_unseen_count') != 5:
            raise ValueError('Frozen task selection count mismatch: ' + dataset)
        if not isinstance(section.get('data_sha256'), str) or not isinstance(section.get('provenance_sha256'), str):
            raise ValueError('Source provenance missing')
        for row in dev:
            tid = row['task_id']
            if row.get('phase') != 'DEVELOPMENT_ONLY' or row.get('generation_authorized') is not False:
                raise ValueError('Unexpected development task scope')
            if sha(row['prompt'].encode()) != row['prompt_sha256']:
                raise ValueError('Original problem prompt SHA differs')
            if not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}', tid):
                raise ValueError('Unsafe task identifier')
            prompt = generation_prompt(dataset, row)
            rel = 'prompts/task_%03d.txt' % (len(tasks) + 1)
            raw = prompt.encode()
            files[rel] = raw
            info = {'dataset': dataset, 'task_id': tid, 'prompt_relative_path': rel,
                    'prompt_sha256': sha(raw), 'dataset_prompt_sha256': row['prompt_sha256'],
                    'entry_point': row.get('entry_point'),
                    'difficulty': row.get('difficulty', None), 'contest_date': row.get('contest_date', None),
                    'libraries': row.get('libraries', None),
                    'starter_code_present': bool(row.get('starter_code', '')),
                    'development_only': True,
                    'semantic_evaluator_ready': False}
            tasks.append(info)
            for replicate in (1, 2):
                attempts.append({'attempt_id': f'PH2HE2-{len(attempts)+1:03d}', 'dataset': dataset,
                                 'task_id': tid, 'prompt_relative_path': rel,
                                 'prompt_sha256': sha(raw), 'replicate': replicate,
                                 'temperature': 0.8 if replicate == 1 else 1.0,
                                 'max_output_tokens': MAX_OUTPUT_TOKENS})
    if len(tasks) != 50 or len(attempts) != MAX_ATTEMPTS or len(files) != 50:
        raise ValueError('Wrong task/attempt count')
    if len({(t['dataset'], t['task_id']) for t in tasks}) != 50:
        raise ValueError('Duplicate task')
    plan = {'record_type': 'PHASE2H_E2_MULTIBENCHMARK_ACQUISITION_PLAN_V1',
            'scope': 'development_only_no_reserved_tasks', 'dataset_plan_sha256': D_PLAN_SHA,
            'dataset_snapshot_sha256': D_SNAPSHOT_SHA, 'e1_results_snapshot_sha256': E1_RESULTS_SHA,
            'provider': 'Google Gemini Developer API', 'model': MODEL, 'api_url': API_URL,
            'model_revision_if_known': None, 'generation_limit': MAX_ATTEMPTS,
            'output_token_limit_per_attempt': MAX_OUTPUT_TOKENS, 'api_retries_allowed': 0,
            'estimated_dollar_limit_enforced': False,
            'seed_policy': 'replicate is a local identifier, not a transmitted Google seed',
            'no_candidate_or_oracle_execution': True, 'scored_search_authorized': False,
            'no_heldout_execution': True,
            'selected_subset_representative': False,
            'selected_tasks': tasks, 'attempts': attempts,
            'verification_status': {
                'mbpp_plus': 'NEEDS_PINNED_REFERENCE_OUTPUTS_AND_ORACLE_SPECIAL_CASES',
                'livecodebench': 'NEEDS_PINNED_TEST_IO_AND_IO_RUNNER',
                'bigcodebench_hard': 'NEEDS_PINNED_TESTS_DEPENDENCIES_AND_RESTRICTED_IMAGE'},
            'approval_policy': 'A frozen first; B explicit interactive authorization; C/D require separate verified oracle and Docker authorization',
            'limitations': ['All source prompts are public and may be in model training data.',
                            'LCB export is only 48 records from a release; BCB-Hard export only 32 records.',
                            'The D task ordering is SHA-sorted within a capped export, not stratified by difficulty.',
                            'Gemini may generate incomplete/invalid programs; all outcomes retained, no reruns.',
                            'No semantic correctness or fault-yield claims without verified test oracles.',
                            'Docker isolation does not provide formal security guarantees.']}
    return plan, files


def preflight() -> tuple[dict, dict]:
    dplan, evidence = predecessor()
    plan, files = blueprint(dplan)
    print('PHASE 2H-E2 READ-ONLY PREFLIGHT: PASS')
    print('Frozen D design:', D_PLAN_SHA)
    print('Frozen E1 results:', E1_RESULTS_SHA)
    print('Tasks:', len(plan['selected_tasks']), 'Planned Gemini attempts:', len(plan['attempts']))
    print('No network, generation, Docker or new writes.')
    return plan, files


def prepare():
    plan, files = preflight()
    new_dir(WORK)
    new_dir(WORK/'prompts')
    for rel, raw in files.items():
        write_once(WORK/rel, raw)
    write_once(WORK/'plan_v1.json', canonical(plan))
    print('PHASE 2H-E2 PLAN: PREPARED')
    print('Plan SHA256:', sha(canonical(plan)))
    print('Prompt files:', len(files), 'API calls: 0')


def verify_plan() -> tuple[dict, str]:
    actual_plan, files = preflight()
    b = safe_read(WORK, 'plan_v1.json')
    if b != canonical(actual_plan):
        raise ValueError('Prepared plan differs from frozen predecessor-derived plan')
    if (WORK/'prompts').is_symlink() or set(x.name for x in (WORK/'prompts').iterdir()) != set(Path(r).name for r in files):
        raise ValueError('Prompt directory changed')
    for rel, raw in files.items():
        if safe_read(WORK, rel) != raw:
            raise ValueError('Prompt changed')
    return actual_plan, sha(b)


def verify_snapshot(folder: Path, kind: str, plan_sha: str) -> str:
    raw = safe_read(folder, 'SNAPSHOT_MANIFEST.json')
    meta = json.loads(raw)
    mapping = meta.get('source_sha256')
    if (meta.get('record_type') != kind or meta.get('plan_sha256') != plan_sha
            or not isinstance(mapping, dict) or meta.get('source_count') != len(mapping)):
        raise ValueError('Snapshot type or plan mismatch')
    for rel, value in mapping.items():
        safe_read(folder, rel, value)
        safe_read(ROOT, rel, value)
    return sha(raw)


def snapshot(destination: Path, kind: str, plan_sha: str, items: dict[str, bytes]) -> str:
    if destination.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Snapshot must be stored outside active project')
    new_dir(destination)
    mapping = {}
    for rel, raw in sorted(items.items()):
        if not isinstance(rel, str) or not rel or '..' in PurePosixPath(rel).parts or PurePosixPath(rel).is_absolute():
            raise ValueError('Unsafe snapshot relative path')
        p = destination.joinpath(*PurePosixPath(rel).parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        write_once(p, raw)
        mapping[rel] = sha(raw)
    manifest = canonical({'record_type': kind, 'plan_sha256': plan_sha,
                          'source_count': len(mapping), 'source_sha256': mapping,
                          'local_evidence_copy_not_immutable_or_off_device': True})
    write_once(destination/'SNAPSHOT_MANIFEST.json', manifest)
    assert verify_snapshot(destination, kind, plan_sha) == sha(manifest)
    print('Snapshot manifest SHA256:', sha(manifest))
    print('Evidence files:', len(mapping))
    print('Location:', destination)
    return sha(manifest)


def snapshot_design():
    plan, psha = verify_plan()
    files = {'phase2h_e2_unified_v1.py': safe_read(ROOT, 'phase2h_e2_unified_v1.py'),
             'results/phase2h/e2_unified_v1/plan_v1.json': safe_read(WORK, 'plan_v1.json')}
    for task in plan['selected_tasks']:
        rel = 'results/phase2h/e2_unified_v1/' + task['prompt_relative_path']
        files[rel] = safe_read(ROOT, rel, task['prompt_sha256'])
    snapshot(DESIGN_SNAPSHOT, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', psha, files)
    print('PHASE 2H-E2 DESIGN SNAPSHOT: VERIFIED')


def authorize_record(psha: str, ssha: str, script_sha: str) -> dict:
    return {'record_type': 'PHASE2H_E2_ACQUISITION_AUTHORIZATION_V1',
            'plan_sha256': psha, 'design_snapshot_sha256': ssha, 'runner_sha256': script_sha,
            'provider': 'Google Gemini Developer API', 'model': MODEL,
            'max_requests': MAX_ATTEMPTS, 'max_output_tokens_each': MAX_OUTPUT_TOKENS,
            'api_retries_allowed': 0, 'allow_docker_execution': False,
            'allow_scored_search': False, 'explicit_owner_phrase': AUTH_PHRASE,
            'api_cost_ceiling_enforced': False}


def authorization(psha: str) -> str:
    snapshot_sha = verify_snapshot(DESIGN_SNAPSHOT, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', psha)
    script_sha = sha(safe_read(ROOT, 'phase2h_e2_unified_v1.py'))
    want = canonical(authorize_record(psha, snapshot_sha, script_sha))
    if safe_read(WORK, 'acquisition_authorization_v1.json') != want:
        raise ValueError('Acquisition authorization invalid or modified')
    return sha(want)


def authorize_acquisition():
    _, psha = verify_plan()
    if (WORK/'acquisition_authorization_v1.json').exists():
        raise ValueError('Already authorized; do not repeat')
    design_sha = verify_snapshot(DESIGN_SNAPSHOT, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', psha)
    code_sha = sha(safe_read(ROOT, 'phase2h_e2_unified_v1.py'))
    print('PHASE 2H-E2 EXPLICIT GOOGLE GEMINI ACQUISITION AUTHORIZATION')
    print('Plan:', psha, '\nSnapshot:', design_sha)
    print('Exact model:', MODEL, '| 50 development tasks | 2 attempts each')
    print('Max 100 billable calls, 8192 output tokens each, NO retries. Price ceiling NOT enforced.')
    print('NO candidate execution, no Docker, no verification, no held-out or scored search.')
    print('Type exactly:', AUTH_PHRASE)
    try:
        with open('/dev/tty', encoding='utf-8') as tty:
            phrase = tty.readline().strip()
    except OSError as exc:
        raise ValueError('Interactive terminal required for owner authorization') from exc
    if phrase != AUTH_PHRASE:
        raise ValueError('Authorization declined')
    raw = canonical(authorize_record(psha, design_sha, code_sha))
    write_once(WORK/'acquisition_authorization_v1.json', raw)
    print('PHASE 2H-E2 ACQUISITION AUTHORIZATION: CREATED')
    print('Authorization SHA256:', sha(raw))
    print('No API call made.')


def api_key() -> str:
    a = os.environ.get('GOOGLE_API_KEY', '').strip()
    b = os.environ.get('GEMINI_API_KEY', '').strip()
    if a and b and a != b:
        raise ValueError('Conflicting GOOGLE_API_KEY and GEMINI_API_KEY')
    candidate = a or b
    # Optional process-only use of existing local .env; never print or persist secrets.
    if not candidate and (ROOT/'.env').is_file() and not (ROOT/'.env').is_symlink():
        try:
            from dotenv import dotenv_values
        except ImportError as exc:
            raise ValueError('Install python-dotenv for .env loading or export GOOGLE_API_KEY') from exc
        vals = dotenv_values(ROOT/'.env')
        a = (vals.get('GOOGLE_API_KEY') or '').strip()
        b = (vals.get('GEMINI_API_KEY') or '').strip()
        if a and b and a != b:
            raise ValueError('Conflicting keys in .env')
        candidate = a or b
    if len(candidate) < 12 or '\r' in candidate or '\n' in candidate:
        raise ValueError('No valid Google API key in environment or .env; never paste key into chat')
    return candidate


def request_body(prompt: str, item: dict) -> dict:
    return {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
            'generationConfig': {'temperature': item['temperature'], 'topP': 1.0,
                                 'maxOutputTokens': item['max_output_tokens']}}


def transport(payload: dict, secret: str) -> tuple[int, bytes]:
    request = urllib.request.Request(API_URL, method='POST',
        data=json.dumps(payload, separators=(',', ':')).encode(),
        headers={'x-goog-api-key': secret, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return int(response.status), response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as err:
        return int(err.code), err.read(MAX_RESPONSE_BYTES + 1)


def parse_response(http_status: int, raw: bytes) -> tuple[str, bytes | None, dict]:
    fields = {'http_status': http_status, 'finish_reason': None, 'model_version': None,
              'response_id': None, 'prompt_tokens': None, 'output_tokens': None,
              'thinking_tokens': None, 'error_kind': None}
    if len(raw) > MAX_RESPONSE_BYTES:
        fields['error_kind'] = 'OVERSIZED_RESPONSE_TRUNCATED'
        return 'API_ERROR', None, fields
    try:
        data = json.loads(raw)
    except (UnicodeError, ValueError):
        fields['error_kind'] = 'INVALID_JSON'
        return 'API_ERROR', None, fields
    if not isinstance(data, dict):
        fields['error_kind'] = 'NOT_JSON_OBJECT'
        return 'API_ERROR', None, fields
    if isinstance(data.get('modelVersion'), str):
        fields['model_version'] = data['modelVersion']
    if isinstance(data.get('responseId'), str):
        fields['response_id'] = data['responseId']
    usage = data.get('usageMetadata', {})
    if isinstance(usage, dict):
        for key, name in (('promptTokenCount','prompt_tokens'), ('candidatesTokenCount','output_tokens'),
                          ('thoughtsTokenCount','thinking_tokens')):
            v = usage.get(key)
            if type(v) is int and v >= 0:
                fields[name] = v
    if http_status != 200:
        fields['error_kind'] = 'HTTP_' + str(http_status)
        return 'API_ERROR', None, fields
    items = data.get('candidates')
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        fields['error_kind'] = 'NO_CANDIDATES'
        return 'NO_OUTPUT', None, fields
    cand = items[0]
    fields['finish_reason'] = cand.get('finishReason')
    content = cand.get('content')
    parts = content.get('parts') if isinstance(content, dict) else None
    if not isinstance(parts, list):
        fields['error_kind'] = 'NO_CONTENT_PARTS'
        return 'NO_OUTPUT', None, fields
    texts = [v['text'] for v in parts if isinstance(v, dict) and v.get('thought') is not True
             and isinstance(v.get('text'), str)]
    raw_code = ''.join(texts).encode('utf-8')
    if not raw_code or len(raw_code) > 250000:
        fields['error_kind'] = 'EMPTY_OR_OVERSIZED_SOURCE'
        return 'NO_OUTPUT', None, fields
    # Preserve even incomplete output; static checks independently classify it.
    return 'RECEIVED', raw_code, fields


def strip_code(raw: bytes) -> tuple[bytes, str]:
    txt = raw.decode('utf-8')
    fence = re.fullmatch(r'\s*```(?:python|py)?\s*\n(.*?)\n```\s*', txt, flags=re.I | re.S)
    if fence:
        return (fence.group(1) + '\n').encode(), 'single_outer_markdown_fence_stripped'
    return raw, 'raw_unmodified'


def static_source(raw: bytes, dataset: str, entry: str | None) -> dict:
    code, transform = strip_code(raw)
    ret = {'raw_sha256': sha(raw), 'extracted_sha256': sha(code), 'transform': transform,
           'syntax_valid': False, 'expected_entry_present': None,
           'top_level_imports': [], 'ast_sha256': None, 'static_category': None}
    try:
        tree = ast.parse(code.decode('utf-8'), feature_version=(3, 11))
    except (SyntaxError, UnicodeError, ValueError):
        ret['static_category'] = 'SYNTAX_OR_ENCODING_ERROR'
        return ret
    ret['syntax_valid'] = True
    ret['ast_sha256'] = sha(ast.dump(tree, annotate_fields=True, include_attributes=False).encode())
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(x.name.split('.')[0] for x in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module.split('.')[0])
    ret['top_level_imports'] = sorted(set(imports))[:100]
    if dataset in ('mbpp_plus', 'bigcodebench_hard'):
        if not entry or not entry.isidentifier():
            raise ValueError('Malformed entry point from frozen task plan')
        funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        ret['expected_entry_present'] = entry in funcs
        ret['static_category'] = 'STATIC_SHAPE_OK' if entry in funcs else 'ENTRY_POINT_NOT_TOP_LEVEL'
    else:
        ret['static_category'] = 'PYTHON_SYNTAX_OK_IO_CONTRACT_UNCHECKED'
    return ret


def attempts_completed(plan: dict, psha: str) -> list:
    """Full audit, including response/derived source, handles interrupted reservations."""
    attempts = plan['attempts']
    parent = WORK/'attempts'
    if not parent.exists():
        return []
    if parent.is_symlink() or not parent.is_dir():
        raise ValueError('Unsafe attempts folder')
    if set(p.name for p in parent.iterdir()) - {x['attempt_id'] for x in attempts}:
        raise ValueError('Unexpected attempt directory')
    entries = []
    missing = False
    for item in attempts:
        ident = item['attempt_id']
        base = parent/ident
        if not base.exists():
            missing = True
            continue
        if missing:
            raise ValueError('Gap in attempt sequence')
        if base.is_symlink() or not base.is_dir():
            raise ValueError('Unsafe attempt directory')
        reservation = json.loads(safe_read(WORK, f'attempts/{ident}/reservation.json'))
        want_sha = sha(canonical(request_body(safe_read(WORK, item['prompt_relative_path'],
                                              item['prompt_sha256']).decode(), item)))
        if (reservation.get('record_type') != 'PHASE2H_E2_GEMINI_RESERVATION_V1' or
                reservation.get('attempt_id') != ident or reservation.get('request_sha256') != want_sha or
                reservation.get('plan_sha256') != psha or
                reservation.get('previous_result_sha256') != (entries[-1]['result_sha256'] if entries else psha)):
            raise ValueError('Reservation chain mismatch')
        if not (base/'result.json').is_file():
            raise ValueError('AMBIGUOUS RESERVATION: stop, do NOT retry ' + ident)
        raw = safe_read(WORK, f'attempts/{ident}/response.raw.json', limit=MAX_RESPONSE_BYTES+1)
        result_raw = safe_read(WORK, f'attempts/{ident}/result.json')
        result = json.loads(result_raw)
        kind, source, extra = parse_response(result.get('http_status'), raw)
        if (result.get('record_type') != 'PHASE2H_E2_GEMINI_RESULT_V1' or
                result.get('attempt_id') != ident or result.get('task_id') != item['task_id'] or
                result.get('dataset') != item['dataset'] or result.get('status') != kind or
                result.get('raw_response_sha256') != sha(raw) or
                result.get('response_fields') != extra or result.get('plan_sha256') != psha):
            raise ValueError('Result metadata or raw-response mismatch')
        if source is not None:
            recorded_source = safe_read(WORK, f'attempts/{ident}/source.raw.txt', limit=260000)
            if recorded_source != source or result.get('source_sha256') != sha(source):
                raise ValueError('Source differs from API response')
            plan_task = next(t for t in plan['selected_tasks'] if t['task_id'] == item['task_id'] and
                             t['dataset'] == item['dataset'])
            expected_static = static_source(source, item['dataset'], plan_task['entry_point'])
            if result.get('static_intake') != expected_static:
                raise ValueError('Static intake changed')
        elif (base/'source.raw.txt').exists() or result.get('source_sha256') is not None or result.get('static_intake') is not None:
            raise ValueError('Unexpected source for failed response')
        result['result_sha256'] = sha(result_raw)
        entries.append(result)
    return entries


def acquire_next(custom_transport=None, secret: str | None = None) -> dict:
    plan, psha = verify_plan()
    auth = authorization(psha)
    previous = attempts_completed(plan, psha)
    if len(previous) == MAX_ATTEMPTS:
        raise ValueError('All 100 slots already attempted')
    item = plan['attempts'][len(previous)]
    prompt = safe_read(WORK, item['prompt_relative_path'], item['prompt_sha256']).decode()
    payload = request_body(prompt, item)
    if secret is None:
        secret = api_key()  # before reserving
    if custom_transport is None:
        custom_transport = transport
    if not (WORK/'attempts').exists():
        new_dir(WORK/'attempts')
    where = WORK/'attempts'/item['attempt_id']
    new_dir(where)
    write_once(where/'reservation.json', canonical({
        'record_type': 'PHASE2H_E2_GEMINI_RESERVATION_V1', 'attempt_id': item['attempt_id'],
        'plan_sha256': psha, 'authorization_sha256': auth, 'request_sha256': sha(canonical(payload)),
        'previous_result_sha256': previous[-1]['result_sha256'] if previous else psha,
        'reserved_at_utc': utc(), 'no_retry_if_interrupted': True}))
    # From here on an exception must NOT be retried. The reservation will remain.
    status, raw = custom_transport(payload, secret)
    if type(status) is not int or not isinstance(raw, bytes):
        raise ValueError('Bad transport return; ambiguous reservation preserved')
    raw = raw[:MAX_RESPONSE_BYTES+1]
    write_once(where/'response.raw.json', raw)
    kind, source, fields = parse_response(status, raw)
    if source is not None:
        write_once(where/'source.raw.txt', source)
    task = next(x for x in plan['selected_tasks'] if x['dataset'] == item['dataset'] and x['task_id'] == item['task_id'])
    result = {'record_type': 'PHASE2H_E2_GEMINI_RESULT_V1', 'plan_sha256': psha,
              'attempt_id': item['attempt_id'], 'dataset': item['dataset'],
              'task_id': item['task_id'], 'status': kind, 'http_status': status,
              'raw_response_sha256': sha(raw), 'source_sha256': sha(source) if source else None,
              'response_fields': fields,
              'static_intake': static_source(source, item['dataset'], task['entry_point']) if source else None,
              'no_semantic_testing_performed': True, 'no_retries': True}
    write_once(where/'result.json', canonical(result))
    print('PHASE 2H-E2 GEMINI ATTEMPT: RECORDED', item['attempt_id'], item['dataset'], kind)
    print('Static intake:', result['static_intake']['static_category'] if source else 'NO_SOURCE')
    print('No candidate execution, no oracle, no scored faults.')
    return result


def acquire_all():
    plan, psha = verify_plan()
    authorization(psha)
    history = attempts_completed(plan, psha)
    # Validates key before any new reservation, but no network until loop runs.
    secret = api_key()
    while len(history) < MAX_ATTEMPTS:
        report = acquire_next(secret=secret)
        history = attempts_completed(plan, psha)
        if report['status'] != 'RECEIVED':
            print('STOP: API error/no output; retain evidence; no automatic retry or future requests.')
            break
    print('PHASE 2H-E2 ACQUISITION: STOPPED OR COMPLETE')
    audit()


def audit():
    plan, psha = verify_plan()
    a_hash = authorization(psha)
    history = attempts_completed(plan, psha)
    counts = Counter(x['status'] for x in history)
    statics = Counter(x['static_intake']['static_category'] for x in history if x['static_intake'])
    seen_ast = set()
    duplicated_ast = 0
    for item in history:
        fingerprint = (item['dataset'], item['task_id'], (item.get('static_intake') or {}).get('ast_sha256'))
        if fingerprint[2] is None:
            continue
        if fingerprint in seen_ast:
            duplicated_ast += 1
        seen_ast.add(fingerprint)
    print('PHASE 2H-E2 ACQUISITION AUDIT: PASS')
    print('Plan SHA256:', psha, 'Authorization SHA256:', a_hash)
    print('Attempts:', len(history), '/', MAX_ATTEMPTS, 'Status:', json.dumps(dict(counts), sort_keys=True))
    print('Static intake:', json.dumps(dict(statics), sort_keys=True))
    print('Same-task AST duplicates among acquired sources:', duplicated_ast, '(retained, not silently removed)')
    print('Semantic verification: NOT STARTED; scored faults: NOT AUTHORIZED')
    return history


def verification_readiness(history: list, plan: dict) -> dict:
    per_ds = {}
    for dataset in DATASETS:
        subset = [x for x in history if x['dataset'] == dataset]
        per_ds[dataset] = {
            'planned_tasks': COUNTS[dataset],
            'attempts_completed': len(subset),
            'received_sources': sum(x['status'] == 'RECEIVED' for x in subset),
            'syntax_valid_sources': sum(bool((x.get('static_intake') or {}).get('syntax_valid')) for x in subset),
            'semantic_verifier_ready': False,
            'actual_docker_case_executions': 0,
            'confirmed_natural_faults': None,
            'missing_prerequisite': plan['verification_status'][dataset],
        }
    return {'record_type': 'PHASE2H_E2_SEMANTIC_VERIFICATION_READINESS_V1',
            'development_only': True, 'all_benchmarks_supported_for_acquisition': True,
            'candidate_execution_authorized': False, 'scored_evaluation_authorized': False,
            'per_dataset': per_ds, 'semantic_fault_yield': None,
            'interpretation': 'NOT MEASURED, not zero; no reference-oracle/test runner evidence or guarded approval'}


def review_tasks(plan: dict) -> dict:
    by_ds = {}
    for dataset in DATASETS:
        rows = [t for t in plan['selected_tasks'] if t['dataset'] == dataset]
        if len(rows) != COUNTS[dataset]:
            raise ValueError('Review task count changed')
        block = {'task_count': len(rows),
                 'missing_entry_point': sum(not t.get('entry_point') for t in rows)
                     if dataset != 'livecodebench' else None}
        if dataset == 'livecodebench':
            block['difficulty_distribution'] = dict(sorted(Counter(str(t.get('difficulty') or 'UNSPECIFIED') for t in rows).items()))
            block['starter_code_present'] = sum(t['starter_code_present'] for t in rows)
            block['missing_contest_date'] = sum(not t.get('contest_date') for t in rows)
        if dataset == 'bigcodebench_hard':
            block['library_metadata_present'] = sum(bool(t.get('libraries')) for t in rows)
            block['unknown_dependency_compatibility'] = len(rows)
        by_ds[dataset] = block
    return by_ds


def review():
    plan, psha = verify_plan()
    print('PHASE 2H-E2 FROZEN TASK AND PROMPT REVIEW')
    print('Plan SHA256:', psha)
    for ds, value in review_tasks(plan).items():
        print(ds + ':', json.dumps(value, sort_keys=True))
    print('All tasks are selected from source-capped public exports, not representative of full datasets.')
    print('Inspect the 50 generated prompt files in results/phase2h/e2_unified_v1/prompts before authorization.')
    print('No candidate execution, oracle outputs, Docker or model API calls.')


def report():
    plan, psha = verify_plan()
    if not (WORK/'acquisition_authorization_v1.json').is_file():
        history = []
        print('ACQUISITION NOT AUTHORIZED; no model calls performed by this package.')
    else:
        history = audit()
    readiness = verification_readiness(history, plan)
    print('PHASE 2H-E2 UNIFIED DEVELOPMENT REPORT')
    print('Task selection:', 'MBPP+ 20; LiveCodeBench 20; BigCodeBench-Hard 10')
    print('Total planned acquisition:', 100, 'attempts completed:', len(history))
    for k, info in readiness['per_dataset'].items():
        print(k + ':', info['attempts_completed'], 'attempts;', info['received_sources'], 'received;',
              info['syntax_valid_sources'], 'syntax valid; SEMANTIC VALIDATION BLOCKED:', info['missing_prerequisite'])
    print('Natural semantic fault yield: NOT MEASURED (not zero).')
    print('NO code execution, no scored search, no claim of benchmark pass rate.')
    return readiness


def snapshot_acquisition():
    plan, psha = verify_plan()
    authorization(psha)
    done = attempts_completed(plan, psha)
    if len(done) != MAX_ATTEMPTS:
        raise ValueError('All 100 attempted slots required for final acquisition snapshot')
    inventory = {'phase2h_e2_unified_v1.py': safe_read(ROOT, 'phase2h_e2_unified_v1.py'),
                 'results/phase2h/e2_unified_v1/plan_v1.json': safe_read(WORK, 'plan_v1.json'),
                 'results/phase2h/e2_unified_v1/acquisition_authorization_v1.json': safe_read(WORK, 'acquisition_authorization_v1.json')}
    for task in plan['selected_tasks']:
        rel = 'results/phase2h/e2_unified_v1/' + task['prompt_relative_path']
        inventory[rel] = safe_read(ROOT, rel)
    for entry in done:
        prefix = 'results/phase2h/e2_unified_v1/attempts/' + entry['attempt_id'] + '/'
        for name in ('reservation.json', 'result.json', 'response.raw.json'):
            inventory[prefix+name] = safe_read(ROOT, prefix+name)
        if entry['status'] == 'RECEIVED':
            inventory[prefix+'source.raw.txt'] = safe_read(ROOT, prefix+'source.raw.txt')
    snapshot(ACQUISITION_SNAPSHOT, 'PHASE2H_E2_ACQUISITION_SNAPSHOT_V1', psha, inventory)
    print('PHASE 2H-E2 ACQUISITION SNAPSHOT: VERIFIED')


def setup_all():
    """One offline preparation command; still does not authorize model acquisition."""
    prepare()
    _, psha = verify_plan()
    review()
    snapshot_design()
    print('PHASE 2H-E2 A — ALL OFFLINE PREPARATION COMPLETE')
    print('Frozen plan SHA256:', psha)
    print('NEXT GATE: separately authorize Google Gemini requests; no API calls made.')


def finalize_acquisition():
    """Requires 100 settled slots; never retries or reruns any acquisition."""
    audit()
    report()
    snapshot_acquisition()
    print('PHASE 2H-E2 B — ACQUISITION EVIDENCE COMPLETE; C/D NOT AUTHORIZED')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    args = ap.add_mutually_exclusive_group(required=True)
    for name in ('preflight','prepare','verify','review','snapshot-design','setup-all','authorize-acquisition',
                 'acquire-next','acquire-all','audit','report','verification-readiness',
                 'snapshot-acquisition','finalize-acquisition','dry-run'):
        args.add_argument('--'+name, action='store_true')
    a = ap.parse_args()
    if a.preflight:
        preflight()
    elif a.prepare:
        prepare()
    elif a.verify:
        _, digest = verify_plan()
        print('PHASE 2H-E2 DESIGN VERIFICATION: PASS\nPlan SHA256:', digest)
    elif a.review:
        review()
    elif a.dry_run:
        plan, _ = preflight()
        print('PHASE 2H-E2 DRY RUN: PASS')
        print('Tasks', len(plan['selected_tasks']), 'Gemini requests', len(plan['attempts']))
        print('Max output token allotment', len(plan['attempts'])*MAX_OUTPUT_TOKENS)
        print('Not an API cost ceiling; no model, Docker or oracle execution.')
    elif getattr(a, 'snapshot_design'):
        snapshot_design()
    elif getattr(a, 'setup_all'):
        setup_all()
    elif getattr(a, 'authorize_acquisition'):
        authorize_acquisition()
    elif getattr(a, 'acquire_next'):
        acquire_next()
    elif getattr(a, 'acquire_all'):
        acquire_all()
    elif a.audit:
        audit()
    elif a.report:
        report()
    elif getattr(a, 'finalize_acquisition'):
        finalize_acquisition()
    elif getattr(a, 'verification_readiness'):
        report()
    else:
        snapshot_acquisition()


if __name__ == '__main__':
    main()
