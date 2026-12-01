#!/usr/bin/env python3
"""Phase 2G: protocol-bound, Docker-isolated validation of 8 trusted synthetic-mutant witnesses.

--preflight: READ ONLY. --run requires a separately reviewed authorization file.
Does not execute any LLM-generated candidate code. Does not access validation/heldout data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

PROTOCOL_REL = "results/phase2g/phase2g_witness_validation_protocol_draft_v1.json"
WITNESS_REL = "results/phase2g/phase2g_mutant_witness_review_draft_v1.json"
AUTH_REL = "results/phase2g/phase2g_witness_validation_authorization_v1.json"
INTENT_REL = "results/phase2g/phase2g_witness_validation_v1_run_intent.json"
REPORT_REL = "results/phase2g/phase2g_witness_validation_v1_report.json"
FROZEN = {
    PROTOCOL_REL: "fda98b3f46d7b18dbdd267635ce3c4be59afebb5c47c008add3ae304aafa1768",
    WITNESS_REL: "269d7e3a9641806ef9cd43b44e777eccb8643187ffcc6d6aa3a734505e12ec3a",
    "phase2f_oracles_v1.py": "40eb9647e85d514442868de8fcf9da5c5a96e9b56d78aeb652a424fad07b7833",
    "phase2f_mutant_calibration_v1.py": "d49946a684616e1ed7208fac37a1de3876e6991abaf5aaf634a1a9a51bc5cd70",
    "results/phase2f/phase2f_evaluation_summary_v1.json": "ee2bc22bfd7c660930c2913feec92a28722f1a18535d15d684ef0f100734f460",
    "results/phase2f/primary_acquisition_cohort_manifest_v1.json": "7ee24e3e21158355aa96d0ea9c9162a81fd6502af9cbe86451862ee5ed9e93cb",
    "results/phase2g/phase2g_oracle_fault_registry_draft_v1.json": "ed06b009d6d294d76fb4d268ade36b785fe6fedb65ccc04fa2dfb9c8114303a3",
}
TASKS = ["HumanEval/129", "HumanEval/69", "HumanEval/112", "HumanEval/90", "HumanEval/111", "HumanEval/74", "HumanEval/148", "HumanEval/150"]
IMAGE = "python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535"

# Executed inside Docker only AFTER explicit authorization. Every invocation is a
# predetermined witness; only two hash-pinned, trusted Python source files are mounted.
WORKER = r'''
import json, signal, sys
sys.path.insert(0, '/work')

def alarm_handler(signum, frame):
    raise TimeoutError('The five-second per-witness execution budget was exceeded')
signal.signal(signal.SIGALRM, alarm_handler)
signal.setitimer(signal.ITIMER_REAL, 5.0)
payload = json.loads(sys.argv[1])
from phase2f_oracles_v1 import ORACLES, check_args
from phase2f_mutant_calibration_v1 import mutant
name, arguments = payload['task_id'], payload['args']
check_args(name, arguments)
first, second = ORACLES[name]

def encode(value):
    return {'type': type(value).__name__, 'value': value}

result = {
    'task_id': name,
    'oracle_a': encode(first(*arguments)),
    'oracle_b': encode(second(*arguments)),
    'mutant': encode(mutant(name, arguments))
}
print(json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False), flush=True)
signal.setitimer(signal.ITIMER_REAL, 0)
'''


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked_path(root: Path, relative: str) -> Path:
    p = Path(relative)
    if p.is_absolute() or ".." in p.parts or str(p) != relative:
        raise ValueError(f"Unsafe relative path: {relative}")
    target = root / p
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes project: {relative}")
    if target.is_symlink() or not target.is_file():
        raise ValueError(f"Missing or unsafe file: {relative}")
    for parent in [target.parent, *target.parents]:
        if parent == root or parent == root.parent:
            break
        if parent.is_symlink():
            raise ValueError(f"Symlinked parent: {relative}")
    return target


def checked_hash(root: Path, relative: str, expected: str) -> str:
    actual = digest_bytes(checked_path(root, relative).read_bytes())
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch: {relative}")
    return actual


def validate_witnesses(entries: list) -> None:
    if not isinstance(entries, list) or len(entries) != 8:
        raise ValueError("Exactly eight witnesses required")
    if [x.get('task_id') for x in entries if isinstance(x, dict)] != TASKS:
        raise ValueError("Witness task IDs/order changed")
    allowed = {'int', 'list', 'tuple', 'dict', 'NoneType', 'bool', 'str'}
    for e in entries:
        if not isinstance(e.get('args'), list):
            raise ValueError(f"Malformed witness args: {e.get('task_id')}")
        for kind in ('expected', 'mutant'):
            result = e.get(kind)
            if not isinstance(result, dict) or set(result) != {'type', 'value'} or result['type'] not in allowed:
                raise ValueError(f"Malformed witness output: {e.get('task_id')}")
        if e['expected'] == e['mutant']:
            raise ValueError(f"Non-discriminating witness: {e['task_id']}")
        json.dumps(e, allow_nan=False)  # json serializability check


def preflight(root: Path) -> tuple[dict, dict]:
    for relative, expected in FROZEN.items():
        checked_hash(root, relative, expected)
    p = json.loads((root / PROTOCOL_REL).read_text(encoding='utf-8'))
    w = json.loads((root / WITNESS_REL).read_text(encoding='utf-8'))
    if p['record_type'] != 'PHASE2G_WITNESS_VALIDATION_PROTOCOL_DRAFT_V1' or p['status'] != 'DRAFT_NOT_AUTHORIZED_FOR_EXECUTION':
        raise ValueError('Unexpected protocol identity/status')
    if p['planned_witnesses'] != 8 or p['maximum_function_invocations'] != 24:
        raise ValueError('Unexpected invocation budget')
    if p['witness_task_ids'] != TASKS:
        raise ValueError('Unexpected task set')
    if p['planned_checks_per_witness'] != {'oracle_a': 1, 'oracle_b': 1, 'synthetic_mutant': 1}:
        raise ValueError('Unexpected function invocation plan')
    requirements = p['execution_requirements']
    if requirements['docker_image'] != IMAGE or requirements['docker_network'] != 'none' or requirements['read_only_container'] is not True:
        raise ValueError('Docker safety plan changed')
    if requirements['maximum_memory'] != '256m' or requirements['maximum_cpus'] != 1 or requirements['maximum_seconds_per_witness'] != 5:
        raise ValueError('Resource budget changed')
    for key in ('no_generated_candidate_execution', 'no_model_calls', 'no_validation_or_heldout_access', 'original_v3_unchanged', 'phase2f_evidence_unchanged'):
        if requirements[key] is not True:
            raise ValueError(f'Safeguard not enabled: {key}')
    if w['record_type'] != 'PHASE2G_MUTANT_WITNESS_REVIEW_DRAFT_V1' or w['execution_verified'] is not False or w['approved_for_blind_evaluation'] is not False:
        raise ValueError('Unexpected witness record identity/status')
    if w['mutant_origin'] != 'hand_injected_synthetic':
        raise ValueError('Unexpected mutant origin')
    if w['source_artifacts_sha256'] != p['source_sha256'] and not all(w['source_artifacts_sha256'].get(k) == v for k, v in p['source_sha256'].items() if k in w['source_artifacts_sha256']):
        raise ValueError('Source provenance mismatch')
    for relative, expected in p['source_sha256'].items():
        checked_hash(root, relative, expected)
    validate_witnesses(w['witnesses'])
    if [x['task_id'] for x in w['witnesses']] != p['witness_task_ids']:
        raise ValueError('Witness task order differs from protocol')
    return p, w


def check_authorization(root: Path, runner_hash: str) -> dict:
    """Authorization is intentionally a separate, later-created and reviewable artifact."""
    auth_path = checked_path(root, AUTH_REL)
    a = json.loads(auth_path.read_text(encoding='utf-8'))
    required = {
        'record_type': 'PHASE2G_WITNESS_VALIDATION_AUTHORIZATION_V1',
        'protocol_sha256': FROZEN[PROTOCOL_REL],
        'witness_record_sha256': FROZEN[WITNESS_REL],
        'runner_sha256': runner_hash,
        'approved_scope': 'development_only',
        'approved_witnesses': 8,
        'max_top_level_function_calls': 24,
        'owner_reviewed': True,
        'execute_only_trusted_oracles_and_synthetic_mutants': True,
        'no_generated_candidates': True,
        'no_validation_or_heldout_access': True,
    }
    for key, value in required.items():
        if a.get(key) != value:
            raise ValueError(f'Authorization absent or inconsistent at: {key}')
    return a


def docker_command(root: Path, witness: dict) -> list[str]:
    cmd = [
        'docker', 'run', '--rm', '--pull=never', '--platform', 'linux/arm64',
        '--network', 'none', '--read-only', '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges', '--pids-limit', '64',
        '--memory', '256m', '--memory-swap', '256m', '--cpus', '1',
        '--user', '65534:65534', '--workdir', '/work',
        '--tmpfs', '/tmp:rw,noexec,nosuid,size=16m',
        '--env', 'PYTHONDONTWRITEBYTECODE=1',
    ]
    for filename in ('phase2f_oracles_v1.py', 'phase2f_mutant_calibration_v1.py'):
        source = checked_path(root, filename)
        cmd += ['--mount', f'type=bind,src={source},dst=/work/{filename},readonly']
    cmd += [IMAGE, 'python3', '-I', '-B', '-c', WORKER,
            json.dumps({'task_id': witness['task_id'], 'args': witness['args']}, separators=(',', ':'), allow_nan=False)]
    return cmd


def execute(root: Path, p: dict, witness_record: dict) -> None:
    runner_hash = digest_bytes(checked_path(root, Path(__file__).name).read_bytes())
    authorization = check_authorization(root, runner_hash)
    intent = root / INTENT_REL
    report_path = root / REPORT_REL
    if intent.exists() or intent.is_symlink() or report_path.exists() or report_path.is_symlink():
        raise RuntimeError('Existing run intent/report: STOP; do not rerun or delete it')
    # Only predeclared, reviewed evidence is eligible. No automatic Docker pull.
    subprocess.run(['docker', 'image', 'inspect', IMAGE], check=True, stdout=subprocess.DEVNULL, timeout=10)
    payload = {
        'record_type': 'PHASE2G_WITNESS_VALIDATION_RUN_INTENT_V1',
        'protocol_sha256': FROZEN[PROTOCOL_REL],
        'witness_record_sha256': FROZEN[WITNESS_REL],
        'runner_sha256': runner_hash,
        'authorization_sha256': digest_bytes((root / AUTH_REL).read_bytes()),
        'witness_task_ids': TASKS,
        'maximum_top_level_invocations': 24,
        'container_image': IMAGE,
        'scope': 'development_only',
    }
    with intent.open('xb') as f:
        f.write((json.dumps(payload, sort_keys=True, indent=2) + '\n').encode())
    print('RUN INTENT CREATED:', INTENT_REL)
    outcomes = []
    try:
        for witness in witness_record['witnesses']:
            task = witness['task_id']
            print('CHECKING CALIBRATION WITNESS:', task, flush=True)
            proc = subprocess.run(docker_command(root, witness), capture_output=True,
                                  text=True, timeout=20, check=False)
            if proc.returncode != 0:
                raise RuntimeError(f'Container error on {task}: exit={proc.returncode}, stderr={proc.stderr[:1500]!r}')
            # Worker prints exactly one JSON record, no unrelated stdout.
            lines = proc.stdout.strip().splitlines()
            if len(lines) != 1:
                raise RuntimeError(f'Unexpected worker stdout on {task}: {proc.stdout[:1000]!r}')
            actual = json.loads(lines[0])
            if actual.get('task_id') != task:
                raise AssertionError(f'Wrong task result: {task}')
            verified = (actual.get('oracle_a') == witness['expected'] and
                        actual.get('oracle_b') == witness['expected'] and
                        actual.get('mutant') == witness['mutant'] and
                        actual['mutant'] != actual['oracle_a'])
            outcome = {'task_id': task, 'pass': verified, 'observed': actual,
                       'predeclared': {'expected': witness['expected'], 'mutant': witness['mutant']}}
            outcomes.append(outcome)
            if not verified:
                raise AssertionError(f'Witness mismatch: {task}')
            print('CALIBRATION WITNESS VERIFIED:', task, flush=True)
        status = 'PASS'
        error = None
    except Exception as exc:
        status = 'FAILED_OR_INCOMPLETE'
        error = f'{type(exc).__name__}: {exc}'
    report = {
        'record_type': 'PHASE2G_WITNESS_VALIDATION_REPORT_V1',
        'status': status,
        'error': error,
        'run_intent_sha256': digest_bytes(intent.read_bytes()),
        'protocol_sha256': FROZEN[PROTOCOL_REL],
        'witness_record_sha256': FROZEN[WITNESS_REL],
        'authorization_sha256': digest_bytes((root / AUTH_REL).read_bytes()),
        'outcomes': outcomes,
        'witnesses_verified': sum(bool(x['pass']) for x in outcomes),
        'max_top_level_function_calls': 24,
        'no_candidate_code_executed': True,
        'heldout_or_validation_data_used': False,
    }
    report_blob = (json.dumps(report, sort_keys=True, indent=2) + '\n').encode()
    with report_path.open('xb') as f:
        f.write(report_blob)
    print('REPORT:', REPORT_REL)
    print('REPORT SHA256:', digest_bytes(report_blob))
    print('STATUS:', status)
    if error:
        print('ERROR:', error, file=sys.stderr)
        raise SystemExit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preflight', action='store_true', help='Verify hashes and protocol ONLY; no Docker, no writes')
    mode.add_argument('--run', action='store_true', help='Requires a separately reviewed authorization record')
    args = ap.parse_args()
    root = Path.cwd().resolve()
    try:
        protocol, witnesses = preflight(root)
        print('PHASE 2G WITNESS PREFLIGHT: PASS')
        print('Frozen protocol SHA256:', FROZEN[PROTOCOL_REL])
        print('Frozen witness SHA256:', FROZEN[WITNESS_REL])
        print('Witness count:', len(witnesses['witnesses']))
        print('Trusted function calls budget:', protocol['maximum_function_invocations'])
        if args.preflight:
            print('READ ONLY: no code executed, no Docker or model calls, no files written.')
        else:
            execute(root, protocol, witnesses)
    except (KeyError, ValueError, FileNotFoundError, RuntimeError, subprocess.SubprocessError) as exc:
        print('STOP:', type(exc).__name__, str(exc), file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
