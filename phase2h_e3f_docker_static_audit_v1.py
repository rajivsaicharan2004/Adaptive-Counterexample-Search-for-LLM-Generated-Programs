#!/usr/bin/env python3
"""Phase 2H-E3F: READ-ONLY audit of existing pinned Docker validator.

No docker run, image pull, user code execution, reference execution, network,
Gemini API or Python import of phase2a_validator. This is NOT a canary runner.
The only subprocess invocations are Docker metadata inspection commands.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent
RUNNER = 'phase2h_e3f_docker_static_audit_v1.py'
WORK = ROOT / 'results/phase2h/e3f_docker_static_audit_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3f_docker_static_audit_v1'
KIND = 'PHASE2H_E3F_DOCKER_STATIC_AUDIT_SNAPSHOT_V1'
VALIDATOR = ROOT / 'phase2a_validator.py'
VALIDATOR_SHA = '3caa9b9ac001b6dbf27a965def79ecf9ccaddf56496d16ff0bcf736e253bd13c'
E3E_SNAPSHOT_SHA = '05e32b6001ef1f55b7e84a69cbdd315d70c893fa17f68772a1e685e80408e121'
E3E_EVIDENCE_KIND = 'PHASE2H_E3E_MBPP_SUBSET_CANARY_GATE_SNAPSHOT_V1'
DOCKER_TIMEOUT = 25
MAX_INSPECT_OUTPUT = 2_000_000
REQUIRED_ARGS = {
    '--rm', '-i', '--pull=never', '--network=none', '--read-only',
    '--cap-drop=ALL', '--security-opt=no-new-privileges:true',
    '--pids-limit=32', '--memory=128m', '--memory-swap=128m',
    '--cpus=0.5', '--user=65534:65534', '--ulimit=nofile=64:64',
    '--ulimit=core=0', '--env=PYTHONHASHSEED=0',
    '--env=PYTHONIOENCODING=utf-8',
    '/tmp:rw,noexec,nosuid,nodev,size=16m',
}
REQUIRED_SPLIT_ARGS = {'--tmpfs', '--name'}
PROHIBITED_ARGS = {'--privileged', '--network=host', '--pid=host',
                   '--ipc=host', '--device', '--mount', '--volume', '-v'}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, ensure_ascii=True, indent=2,
                       allow_nan=False) + '\n').encode('ascii')


def read_regular(path: Path, *, max_bytes: int = 1_000_000) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > max_bytes:
        raise ValueError('Missing, symlinked or oversized file: ' + str(path))
    return path.read_bytes()


def string_literal(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return string_literal(node.left) + string_literal(node.right)
    raise ValueError('Pinned IMAGE must be a static string literal')


def static_validator_contract(source: bytes) -> dict:
    """Never imports validator, uses AST as inert data and verifies its pinned hash."""
    if sha(source) != VALIDATOR_SHA:
        raise ValueError('phase2a_validator.py changed from frozen Phase 2H-C pin')
    tree = ast.parse(source.decode('utf-8'), filename='phase2a_validator.py')
    image_nodes = [n for n in tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'IMAGE' for t in n.targets)]
    if len(image_nodes) != 1:
        raise ValueError('Pinned Docker image assignment missing or ambiguous')
    image = string_literal(image_nodes[0].value)
    if not re.fullmatch(r'python:3\.11-slim@sha256:[0-9a-f]{64}', image):
        raise ValueError('Validator image is not a digest-pinned python:3.11-slim ref')
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if not {'docker_execute', 'ensure_docker'} <= set(fns):
        raise ValueError('Pinned validator Docker functions are missing')
    values = {n.value for n in ast.walk(fns['docker_execute'])
              if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    absent = sorted((REQUIRED_ARGS | REQUIRED_SPLIT_ARGS) - values)
    if absent:
        raise ValueError('Pinned Docker run policy missing literal flags: ' + ','.join(absent))
    if PROHIBITED_ARGS & values:
        raise ValueError('Forbidden Docker run option detected')
    # These are audit observations, not a dynamic demonstration of isolation.
    timeout_nodes = [n for n in tree.body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == 'CASE_TIMEOUT' for t in n.targets)]
    if len(timeout_nodes) != 1 or not isinstance(timeout_nodes[0].value, ast.Constant) or timeout_nodes[0].value.value != 3:
        raise ValueError('Case timeout changed from 3 seconds')
    return {
        'validator_source_sha256': sha(source),
        'pinned_docker_image': image,
        'pinned_docker_image_digest': image.split('@sha256:', 1)[1],
        'static_policy_flags_observed': sorted(REQUIRED_ARGS | REQUIRED_SPLIT_ARGS),
        'case_timeout_seconds': 3,
        'imports_validator': False,
        'guarded_execution_authorized': False,
        'runtime_restrictions_dynamically_proven': False,
    }


def docker_readonly(command: list[str]) -> str:
    # This allowlist is explicit. No docker pull/run/exec/create/build/cp/ps actions.
    if command[:2] not in (["docker", "info"], ["docker", "image"]):
        raise ValueError('Docker inspection command not in allowlist')
    if command[:2] == ['docker', 'info']:
        if command != ['docker', 'info', '--format', '{{json .}}']:
            raise ValueError('Only docker info JSON inspection permitted')
    else:
        if len(command) != 6 or command[2] != 'inspect' or command[4:] != ['--format', '{{json .}}']:
            raise ValueError('Only digest-addressed docker image inspect permitted')
        if not re.fullmatch(r'python:3\.11-slim@sha256:[0-9a-f]{64}', command[3]):
            raise ValueError('Docker image inspect ref is not pinned')
    try:
        p = subprocess.run(command, capture_output=True, text=True,
                           timeout=DOCKER_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise RuntimeError('Docker metadata inspection unavailable') from err
    if p.returncode:
        raise RuntimeError('Docker metadata inspect failed (no pull attempted): ' + (p.stderr or '')[-300:])
    if len(p.stdout) > MAX_INSPECT_OUTPUT:
        raise ValueError('Docker metadata inspection output too large')
    return p.stdout


def inspect_metadata(image: str) -> dict:
    info = json.loads(docker_readonly(['docker', 'info', '--format', '{{json .}}']))
    img = json.loads(docker_readonly(['docker', 'image', 'inspect', image, '--format', '{{json .}}']))
    if not isinstance(info, dict) or not isinstance(img, dict):
        raise ValueError('Docker inspect JSON object expected')
    architecture = info.get('Architecture', '')
    if info.get('OSType') != 'linux' or architecture not in ('aarch64', 'arm64'):
        raise ValueError('Expected Linux ARM64 Docker server')
    security = info.get('SecurityOptions')
    if not isinstance(security, list) or not any('seccomp' in x for x in security if isinstance(x, str)):
        raise ValueError('Docker server did not report seccomp')
    if img.get('Os') != 'linux' or img.get('Architecture') != 'arm64':
        raise ValueError('Pinned Docker image not Linux ARM64')
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', img.get('Id', '')):
        raise ValueError('Docker image ID missing or malformed')
    return {
        'server_os': info['OSType'],
        'server_architecture': architecture,
        'server_security_options': sorted(str(x) for x in security),
        'server_version': info.get('ServerVersion', 'UNKNOWN'),
        'image_os': img['Os'], 'image_architecture': img['Architecture'],
        'image_id': img['Id'],
        'image_repo_digests': sorted(str(x) for x in (img.get('RepoDigests') or []) if isinstance(x, str)),
        'exact_pinned_image_inspect_passed': True,
        'docker_run_calls': 0,
        'docker_pull_calls': 0,
    }


def verify_predecessor() -> dict:
    # This is an integrity check on frozen evidence, not a rerun of E3E computation.
    import phase2h_e2_unified_v1 as V1
    snapshot = Path.home() / 'ResearchEvidence/phase2h_e3e_mbpp_subset_canary_gate_v1'
    work = ROOT / 'results/phase2h/e3e_mbpp_subset_canary_gate_v1'
    raw = V1.safe_read(work, 'manifest_v1.json')
    manifest = json.loads(raw)
    if (manifest.get('record_type') is not None and
        manifest['record_type'] != 'PHASE2H_E3E_MBPP_SELECTED_TASK_OFFLINE_MANIFEST_V1'):
        raise ValueError('Unexpected E3E record type')
    if (manifest.get('selected_tasks') != 20 or manifest.get('staged_candidates') != 39
            or manifest.get('semantic_execution_authorized') is not False
            or manifest.get('official_canary_passed') is not False):
        raise ValueError('Frozen E3E counts / execution gate mismatch')
    verified_sha = V1.verify_snapshot(snapshot, E3E_EVIDENCE_KIND, sha(raw))
    if verified_sha != E3E_SNAPSHOT_SHA:
        raise ValueError('E3E snapshot hash mismatch')
    local_runner = read_regular(ROOT / 'phase2h_e3e_mbpp_subset_canary_gate_v1.py')
    frozen_runner = V1.safe_read(snapshot, 'phase2h_e3e_mbpp_subset_canary_gate_v1.py')
    if local_runner != frozen_runner:
        raise ValueError('Frozen E3E runner changed on disk')
    return {'e3e_snapshot_sha256': verified_sha, 'e3e_manifest_sha256': sha(raw),
            'selected_tasks': 20, 'staged_candidates': 39,
            'official_canary_passed': False}


def evidence() -> dict[str, bytes]:
    predecessor = verify_predecessor()
    static = static_validator_contract(read_regular(VALIDATOR))
    metadata = inspect_metadata(static['pinned_docker_image'])
    report = {
        'record_type': 'PHASE2H_E3F_DOCKER_READONLY_RUNTIME_AUDIT_V1',
        'predecessor': predecessor,
        'static_validator_contract': static,
        'local_docker_metadata': metadata,
        'remaining_execution_blockers': [
            'OWNER_REFERENCE_CANARY_AUTHORIZATION_NOT_GRANTED',
            'OFFICIAL_EVALPLUS_COMPARATOR_NOT_CANARY_VALIDATED',
            'SELECTED_TASK_EVALPLUS_ADAPTER_NOT_EXECUTION_VALIDATED',
            'SEPARATE_GEMINI_CANDIDATE_AUTHORIZATION_NOT_GRANTED',
            'DOCKER_RUNTIME_ISOLATION_NOT_DYNAMICALLY_ATTESTED',
        ],
        'semantic_fault_yield': None,
        'reference_canaries_executed': 0,
        'candidate_programs_executed': 0,
        'docker_run_calls': 0,
        'network_calls': 0,
    }
    return {'runtime_audit_v1.json': canonical(report),
            'plan_v1.json': canonical({
                'record_type': 'PHASE2H_E3F_DOCKER_STATIC_AUDIT_PLAN_V1',
                'e3e_snapshot_sha256': E3E_SNAPSHOT_SHA,
                'phase2a_validator_sha256': VALIDATOR_SHA,
                'pinned_docker_image': static['pinned_docker_image'],
                'image_id': metadata['image_id'],
                'untrusted_code_execution_authorized': False,
                'oracle_execution_authorized': False,
                'next_stage': 'Separate canary-runner review, authorization and restricted execution',
            })}


def summary(items: dict[str, bytes]):
    r = json.loads(items['runtime_audit_v1.json'])
    c = r['static_validator_contract']; m = r['local_docker_metadata']
    print('PHASE 2H-E3F READ-ONLY DOCKER AUDIT: PASS')
    print('Frozen E3E snapshot SHA256:',r['predecessor']['e3e_snapshot_sha256'])
    print('Original pinned validator SHA256:',c['validator_source_sha256'])
    print('Required Docker image:',c['pinned_docker_image'])
    print('Local image ID:',m['image_id'])
    print('Docker OS/Architecture:',m['server_os'],m['server_architecture'])
    print('Docker seccomp reported:',True)
    print('Static runtime policy flags verified:',len(c['static_policy_flags_observed']))
    print('Reference/candidate canaries executed: 0; Docker run/pull: 0')
    print('CANARY EXECUTION: BLOCKED, explicit separate owner authorization required')
    print('Plan SHA256:',sha(items['plan_v1.json']))


def verify() -> dict[str, bytes]:
    import phase2h_e2_unified_v1 as V1
    items = evidence()
    if not WORK.is_dir() or WORK.is_symlink() or set(p.name for p in WORK.iterdir()) != set(items):
        raise ValueError('Existing E3F preparation inventory differs from expected')
    for name, data in items.items():
        if V1.safe_read(WORK, name) != data:
            raise ValueError('Existing E3F evidence changed: '+name)
    return items


def setup_all():
    import phase2h_e2_unified_v1 as V1
    items = evidence()
    V1.new_dir(WORK)
    for name, data in items.items():
        V1.write_once(WORK / name, data)
    print('PHASE 2H-E3F WRITE-ONCE PREPARATION: VERIFIED')
    checked = verify()
    snapshot_files = {RUNNER: V1.safe_read(ROOT, RUNNER)}
    snapshot_files.update({'results/phase2h/e3f_docker_static_audit_v1/'+name: data
                           for name, data in checked.items()})
    V1.snapshot(SNAPSHOT, KIND, sha(checked['plan_v1.json']), snapshot_files)
    summary(checked)
    print('PHASE 2H-E3F DOCKER RUNTIME AUDIT SNAPSHOT: VERIFIED; EXECUTION BLOCKED')


def review():
    import phase2h_e2_unified_v1 as V1
    checked = verify()
    summary(checked)
    digest = V1.verify_snapshot(SNAPSHOT, KIND, sha(checked['plan_v1.json']))
    print('Snapshot manifest SHA256:', digest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    for opt in ('preflight','setup-all','review'):
        group.add_argument('--'+opt, action='store_true')
    args = p.parse_args()
    if args.preflight:
        summary(evidence())
    elif args.setup_all:
        setup_all()
    else:
        review()


if __name__ == '__main__':
    main()
