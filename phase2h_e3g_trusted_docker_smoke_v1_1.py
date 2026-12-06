#!/usr/bin/env python3
"""Phase 2H-E3G v1.1: explicit-approval-only trusted Docker smoke canaries.

No generated code, official canonical code, EvalPlus imports, or benchmark tests
are executed. --preflight and --authorization-template are read-only Docker
metadata checks. --run requires a distinct owner-written authorization JSON.
Each canary is hardcoded into this audited source, and runs only in the exact
pinned, network-disabled, read-only, resource-limited Docker container.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid

import phase2h_e2_unified_v1 as V1
import phase2h_e3f_docker_static_audit_v1 as E3F

ROOT = Path(__file__).resolve().parent
RUNNER = 'phase2h_e3g_trusted_docker_smoke_v1_1.py'
WORK = ROOT / 'results/phase2h/e3g_trusted_docker_smoke_v1_1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3g_trusted_docker_smoke_v1_1'
KIND = 'PHASE2H_E3G_TRUSTED_DOCKER_SMOKE_SNAPSHOT_V1_1'
E3F_SNAPSHOT_SHA = 'f77e6e24fefcd606eae7f60be23e793c0926a11af666161439631ee8759bd164'
FROZEN_IMAGE = 'python:3.11-slim@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535'
IMAGE = 'python@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535'
IMAGE_ID = 'sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535'
APPROVAL_PHRASE = 'I AUTHORIZE E3G V1.1 FOUR HARDCODED TRUSTED DOCKER SMOKE CANARIES ONLY'
CASES = ('correct', 'incorrect', 'network_denied', 'timeout')
NO_EXECUTION = 'NO GEMINI/CANONICAL/EVALPLUS EXECUTION; NO BENCHMARK SEMANTIC SCORES'

# Statically audited canary payload. This is NOT user-supplied program code.
# It does not import EvalPlus, access files on the host, or receive arbitrary code.
CONTAINER_SCRIPT = r'''
import json, socket, sys
payload = json.loads(sys.stdin.buffer.read(256))
case = payload.get('case')
if case == 'correct':
    observed = 21 * 2
    print(json.dumps({'case':case, 'observed':observed}))
elif case == 'incorrect':
    observed = 21 * 3
    print(json.dumps({'case':case, 'observed':observed}))
elif case == 'network_denied':
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect(('1.1.1.1', 443))
        blocked = False
    except OSError:
        blocked = True
    finally:
        s.close()
    print(json.dumps({'case':case, 'network_blocked':blocked}))
elif case == 'timeout':
    while True:
        pass
else:
    raise SystemExit(17)
'''


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(obj: object) -> bytes:
    return V1.canonical(obj)


def guarded_file(path: Path, limit: int = 100_000) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Approval/source file missing, symlinked or oversized')
    return path.read_bytes()


def frozen_predecessor_check() -> dict:
    """Verify E3F's historical snapshot; do not rerun its live Docker audit.

    The original E3F.verify() regenerates its evidence from current Docker
    metadata and can fail for the tag@digest lookup even if the historical
    frozen evidence is authentic. Historical and live checks are separate.
    """
    original_plan = V1.safe_read(E3F.WORK, 'plan_v1.json')
    original_report = V1.safe_read(E3F.WORK, 'runtime_audit_v1.json')
    original_plan_sha = sha(original_plan)
    verified = V1.verify_snapshot(E3F.SNAPSHOT, E3F.KIND, original_plan_sha)
    if verified != E3F_SNAPSHOT_SHA:
        raise ValueError('Frozen E3F snapshot SHA-256 mismatch')
    original_frozen_runner = V1.safe_read(E3F.SNAPSHOT, E3F.RUNNER)
    local_runner = guarded_file(ROOT / E3F.RUNNER, 1_000_000)
    if sha(local_runner) != sha(original_frozen_runner):
        raise ValueError('E3F runner differs from frozen source')
    original = json.loads(original_plan)
    report = json.loads(original_report)
    state = report['static_validator_contract']
    runtime = report['local_docker_metadata']
    if (original.get('pinned_docker_image') != FROZEN_IMAGE or
            state.get('pinned_docker_image') != FROZEN_IMAGE or
            state.get('validator_source_sha256') != E3F.VALIDATOR_SHA or
            runtime.get('image_id') != IMAGE_ID or
            runtime.get('exact_pinned_image_inspect_passed') is not True or
            len(state.get('static_policy_flags_observed', [])) != 19 or
            state.get('guarded_execution_authorized') is not False or
            report.get('candidate_programs_executed') != 0 or
            report.get('reference_canaries_executed') != 0 or
            report.get('docker_run_calls') != 0):
        raise ValueError('Frozen E3F image / runtime policy / execution gate mismatch')
    if sha(guarded_file(ROOT / 'phase2a_validator.py', 1_000_000)) != E3F.VALIDATOR_SHA:
        raise ValueError('Original validator SHA256 mismatch')
    # A genuine repository digest is not the same concept as a config image ID;
    # require the exact repository digest to be recorded as well as the ID.
    if IMAGE not in runtime.get('image_repo_digests', []):
        raise ValueError('Frozen E3F did not record the required repository digest')
    return {
        'e3f_snapshot_sha256': verified,
        'frozen_e3f_image_reference': FROZEN_IMAGE,
        'pinned_image': IMAGE,
        'image_id': IMAGE_ID,
        'validator_source_sha256': E3F.VALIDATOR_SHA,
        'runtime_flags_static_count': 19,
    }


def docker_readonly(argv: list[str]) -> dict:
    if argv not in (
        ['docker', 'info', '--format', '{{json .}}'],
        ['docker', 'image', 'inspect', IMAGE, '--format', '{{json .}}'],
    ):
        raise ValueError('Docker metadata command not allowed')
    try:
        process = subprocess.run(argv, capture_output=True, text=True,
                                 check=False, timeout=25)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('Read-only Docker metadata inspection unavailable') from exc
    if process.returncode or len(process.stdout) > 2_000_000:
        raise RuntimeError('Pinned Docker metadata unavailable: ' + (process.stderr or '')[-250:])
    result = json.loads(process.stdout)
    if not isinstance(result, dict):
        raise ValueError('Docker metadata must be an object')
    return result


def current_runtime_check() -> dict:
    """Read-only live check under repository@digest. Never runs or pulls."""
    info = docker_readonly(['docker', 'info', '--format', '{{json .}}'])
    image = docker_readonly(['docker', 'image', 'inspect', IMAGE, '--format', '{{json .}}'])
    if (info.get('OSType') != 'linux' or info.get('Architecture') not in ('arm64', 'aarch64') or
            not isinstance(info.get('SecurityOptions'), list) or
            not any('seccomp' in str(item) for item in info['SecurityOptions'])):
        raise ValueError('Docker Linux ARM64 or seccomp evidence missing')
    if (image.get('Id') != IMAGE_ID or image.get('Os') != 'linux' or
            image.get('Architecture') != 'arm64' or
            IMAGE not in image.get('RepoDigests', [])):
        raise ValueError('Current image config ID / repository digest / platform mismatch')
    return {'runtime_image_reference': IMAGE, 'runtime_image_id': IMAGE_ID,
            'runtime_repo_digest_matched': True,
            'runtime_docker_seccomp_reported': True,
            'runtime_docker_architecture': info['Architecture'],
            'docker_run_calls': 0, 'docker_pull_calls': 0}


def predecessor_check() -> dict:
    old = frozen_predecessor_check()
    current = current_runtime_check()
    return {**old, **current}


def script_sha() -> str:
    return sha(guarded_file(ROOT / RUNNER, 1_000_000))


def plan(predecessor:dict) -> dict:
    return {
        'record_type':'PHASE2H_E3G_HARDCODED_TRUSTED_SMOKE_PLAN_V1_1',
        **predecessor,
        'e3g_runner_sha256':script_sha(),
        'hardcoded_canary_ids':list(CASES),
        'candidate_execution_authorized':False,
        'official_canonical_execution_authorized':False,
        'evalplus_execution_authorized':False,
        'requires_separate_owner_authorization':True,
        'reference_groundtruth_canaries_performed':False,
        'semantic_fault_yield':None,
    }


def authorization_template(p:dict) -> dict:
    return {
        'record_type':'PHASE2H_E3G_OWNER_AUTHORIZATION_V1_1',
        'owner_approval_statement':APPROVAL_PHRASE,
        'owner_approves_docker_run':False,
        'authorization_timestamp_utc':'REPLACE_WITH_UTC_ISO_8601',
        'e3f_snapshot_sha256':E3F_SNAPSHOT_SHA,
        'e3g_runner_sha256':p['e3g_runner_sha256'],
        'image':IMAGE,
        'approved_case_ids':list(CASES),
        'candidate_execution_authorized':False,
        'official_canonical_execution_authorized':False,
        'evalplus_execution_authorized':False,
    }


def validate_approval(approval_bytes:bytes, p:dict) -> dict:
    try:
        auth=json.loads(approval_bytes)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('Owner approval must be valid JSON') from exc
    expected=authorization_template(p)
    if not isinstance(auth,dict) or set(auth)!=set(expected):
        raise ValueError('Owner authorization schema differs from exact trusted-only template')
    for k in expected:
        if k not in ('owner_approves_docker_run','authorization_timestamp_utc') and auth[k]!=expected[k]:
            raise ValueError('Owner authorization scope/pin mismatch: '+k)
    if auth['owner_approves_docker_run'] is not True:
        raise ValueError('Owner has NOT authorized Docker execution')
    timestamp=auth.get('authorization_timestamp_utc')
    if not isinstance(timestamp,str) or not re.fullmatch(
            r'20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)', timestamp):
        raise ValueError('Owner must explicitly supply a UTC ISO-8601 authorization timestamp')
    try:
        datetime.fromisoformat(timestamp.replace('Z','+00:00'))
    except ValueError as err:
        raise ValueError('Owner authorization timestamp invalid') from err
    if any(auth[key] is not False for key in (
            'candidate_execution_authorized','official_canonical_execution_authorized',
            'evalplus_execution_authorized')):
        raise ValueError('Owner scope may not include benchmark or candidate execution')
    return auth


def docker_command(case:str, cname:str) -> list[str]:
    if case not in CASES or not re.fullmatch(r'ph2h-e3g-[a-z-]+-[0-9a-f]{12}',cname):
        raise ValueError('Unrecognized hardcoded canary or generated name')
    return [
        'docker', 'run', '--rm', '-i', '--pull=never',
        '--network=none', '--read-only', '--cap-drop=ALL',
        '--security-opt=no-new-privileges:true', '--pids-limit=32',
        '--memory=128m', '--memory-swap=128m', '--cpus=0.5',
        '--user=65534:65534', '--ulimit=nofile=64:64',
        '--ulimit=core=0', '--env=PYTHONHASHSEED=0',
        '--env=PYTHONIOENCODING=utf-8', '--tmpfs',
        '/tmp:rw,noexec,nosuid,nodev,size=16m', '--name',cname,
        IMAGE,'python','-I','-S','-B','-c',CONTAINER_SCRIPT,
    ]


def stop_container(cname:str) -> dict:
    # Only the uniquely named E3G test container may be targeted for cleanup.
    if not re.fullmatch(r'ph2h-e3g-[a-z-]+-[0-9a-f]{12}',cname):
        raise ValueError('Unsafe cleanup container name')
    try:
        rm=subprocess.run(['docker','rm','-f',cname],capture_output=True,text=True,timeout=10)
        inspection=subprocess.run(['docker','container','inspect',cname],capture_output=True,text=True,timeout=10)
        absent=(inspection.returncode!=0 and
                any(term in (inspection.stderr or '').lower()
                    for term in ('no such container','no such object')))
        return {'forced_cleanup_attempted':True,'docker_rm_returncode':rm.returncode,
                'container_absent_after_cleanup':absent}
    except (OSError,subprocess.TimeoutExpired) as exc:
        return {'forced_cleanup_attempted':True,'container_absent_after_cleanup':False,
                'cleanup_error':type(exc).__name__}


def classify(case:str, returncode:int, stdout:str) -> dict:
    """Any infrastructure/parse failure is never interpreted as a positive control."""
    if returncode != 0:
        return {'status':'INFRASTRUCTURE_ERROR','exit_code':returncode}
    if len(stdout)>4096:
        return {'status':'INFRASTRUCTURE_ERROR','reason':'Oversized output'}
    try:
        output=json.loads(stdout)
    except (ValueError,TypeError):
        return {'status':'INFRASTRUCTURE_ERROR','reason':'Malformed output'}
    if not isinstance(output,dict) or output.get('case') != case:
        return {'status':'INFRASTRUCTURE_ERROR','reason':'Unexpected canary response'}
    if case=='correct':
        return {'status':'EXPECTED_CORRECT' if output.get('observed') == 42 and type(output.get('observed')) is int else 'BAD_RESULT',
                'observed':output.get('observed')}
    if case=='incorrect':
        # Deliberately wrong arithmetic is recognized, not passed as correct.
        return {'status':'EXPECTED_INCORRECT' if output.get('observed') == 63 and output.get('observed') != 42 and type(output.get('observed')) is int else 'BAD_RESULT',
                'observed':output.get('observed')}
    if case=='network_denied':
        return {'status':'EXPECTED_NETWORK_DENIAL' if output.get('network_blocked') is True else 'BAD_RESULT',
                'network_blocked':output.get('network_blocked')}
    return {'status':'BAD_RESULT','reason':'Timeout canary unexpectedly completed'}


def run_one(case:str) -> dict:
    if case not in CASES:
        raise ValueError('Only hardcoded smoke canaries permitted')
    name=f'ph2h-e3g-{case.replace("_","-")}-{uuid.uuid4().hex[:12]}'
    args=docker_command(case,name)
    expected_timeout=6 if case=='timeout' else 20
    entry={'case_id':case,'container_name':name,'pinned_image':IMAGE,
           'docker_run_argv_sha256':sha(canonical(args)),
           'input_sha256':sha(canonical({'case':case})),
           'wall_timeout_seconds':expected_timeout,
           'candidate_code_executed':False,'official_canonical_executed':False,
           'official_evalplus_executed':False}
    try:
        proc=subprocess.run(args,input=json.dumps({'case':case}),text=True,
                            capture_output=True,timeout=expected_timeout,check=False)
    except subprocess.TimeoutExpired:
        cleanup=stop_container(name)
        entry.update({'status':'EXPECTED_TIMEOUT' if case=='timeout' and cleanup.get('container_absent_after_cleanup') else 'INFRASTRUCTURE_ERROR',
                      'exit_code':None,'cleanup':cleanup})
        return entry
    except OSError as exc:
        entry.update({'status':'INFRASTRUCTURE_ERROR','reason':type(exc).__name__})
        return entry
    result=classify(case,proc.returncode,proc.stdout)
    entry.update(result)
    if result['status']=='INFRASTRUCTURE_ERROR':
        entry['stderr_excerpt']=proc.stderr[-250:]
    if case=='timeout':
        # Even if timeout canary completed or failed, attempt to remove its container.
        entry['cleanup']=stop_container(name)
    return entry


def run_approved(approval_file:Path):
    predecessor=predecessor_check()  # no Docker run before all static/frozen checks
    p=plan(predecessor)
    auth_raw=guarded_file(approval_file)
    auth=validate_approval(auth_raw,p)
    if WORK.exists() or WORK.is_symlink() or SNAPSHOT.exists() or SNAPSHOT.is_symlink():
        raise ValueError('E3G evidence destination exists; no automatic canary rerun')
    # Reserve write-once directory before ANY Docker execution. A crash leaves
    # reservations for audit, rather than silently retrying ambiguous cases.
    V1.new_dir(WORK)
    V1.write_once(WORK/'authorization_v1.json',canonical(auth))
    V1.write_once(WORK/'plan_v1.json',canonical(p))
    results=[]
    desired_by_case=dict(zip(CASES, ('EXPECTED_CORRECT', 'EXPECTED_INCORRECT',
                                     'EXPECTED_NETWORK_DENIAL', 'EXPECTED_TIMEOUT')))
    for case in CASES:
        V1.write_once(WORK/f'reservation_{case}_v1.json',canonical({
            'record_type':'PHASE2H_E3G_CANARY_RESERVATION_V1_1','case_id':case,
            'scope':'TRUSTED_HARDCODED_ONLY','replay_authorized':False}))
        # If the machine dies before the matching result is written, this
        # reservation remains AMBIGUOUS and must NOT be retried automatically.
        result=run_one(case)
        V1.write_once(WORK/f'result_{case}_v1.json',canonical(result))
        results.append(result)
        if result['status'] != desired_by_case[case]:
            # Fail closed: later canaries remain NOT_ATTEMPTED. No silent retry.
            break
    passed=(len(results)==len(CASES) and
            all(r['status']==desired_by_case[r['case_id']] for r in results))
    conclusion={
        'record_type':'PHASE2H_E3G_TRUSTED_RUNTIME_SMOKE_RESULT_V1_1',
        'approval_sha256':sha(canonical(auth)),
        'plan_sha256':sha(canonical(p)),
        'case_results':{c:next((r['status'] for r in results if r['case_id']==c),
                               'NOT_ATTEMPTED') for c in CASES},
        'trusted_smoke_canaries_all_expected':passed,
        'official_mbpp_comparator_verified':False,
        'official_ground_truth_canaries_performed':False,
        'model_generated_candidates_executed':0,
        'natural_semantic_fault_yield':None,
        'separate_approval_still_needed_for_reference_and_model_codes':True,
    }
    V1.write_once(WORK/'summary_v1.json',canonical(conclusion))
    files={RUNNER:V1.safe_read(ROOT,RUNNER)}
    for name in sorted(x.name for x in WORK.iterdir()):
        files['results/phase2h/e3g_trusted_docker_smoke_v1_1/'+name]=V1.safe_read(WORK,name)
    V1.snapshot(SNAPSHOT,KIND,sha(canonical(p)),files)
    verified=V1.verify_snapshot(SNAPSHOT,KIND,sha(canonical(p)))
    print('PHASE 2H-E3G V1.1 TRUSTED SMOKE SNAPSHOT: VERIFIED')
    print('Snapshot SHA256:',verified)
    print('Results:',conclusion['case_results'])
    print('PHASE 2H-E3G V1.1 TRUSTED SMOKE:', 'PASS' if passed else 'REVIEW_REQUIRED')
    print(NO_EXECUTION)


def review():
    if not WORK.is_dir() or WORK.is_symlink():
        raise ValueError('Missing or invalid E3G canary evidence directory')
    p=V1.safe_read(WORK,'plan_v1.json')
    s=json.loads(V1.safe_read(WORK,'summary_v1.json'))
    if s.get('record_type')!='PHASE2H_E3G_TRUSTED_RUNTIME_SMOKE_RESULT_V1_1' or s.get('plan_sha256')!=sha(p):
        raise ValueError('E3G summary/plan mismatch')
    verified=V1.verify_snapshot(SNAPSHOT,KIND,sha(p))
    print('PHASE 2H-E3G V1.1 TRUSTED SMOKE SNAPSHOT: VERIFIED')
    print('Snapshot SHA256:',verified)
    print('Results:',s['case_results'])
    print('PHASE 2H-E3G V1.1 TRUSTED SMOKE:','PASS' if s['trusted_smoke_canaries_all_expected'] else 'REVIEW_REQUIRED')
    print(NO_EXECUTION)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    for flag in ('preflight','authorization-template','run','review'):
        group.add_argument('--'+flag,action='store_true')
    parser.add_argument('--approval-file',type=Path)
    args=parser.parse_args()
    if args.preflight:
        p=plan(predecessor_check())
        print('PHASE 2H-E3G V1.1 READ-ONLY PREFLIGHT: PASS')
        print('Frozen E3F snapshot:',p['e3f_snapshot_sha256'])
        print('Pinned image:', p['pinned_image'])
        print('Image identity:', p['runtime_image_id'], 'repo digest matched:', p['runtime_repo_digest_matched'])
        print('Trusted-only cases:',', '.join(CASES))
        print('E3G script SHA256:',p['e3g_runner_sha256'])
        print('Approval status: NOT AUTHORIZED; no Docker run, no candidate/reference code')
    elif args.authorization_template:
        p=plan(predecessor_check())
        print(json.dumps(authorization_template(p),sort_keys=True,indent=2))
    elif args.run:
        if args.approval_file is None:
            parser.error('--run requires a separate --approval-file explicitly approved by the owner')
        run_approved(args.approval_file)
    else:
        if args.approval_file is not None:
            parser.error('--review does not accept an authorization file')
        review()


if __name__=='__main__':
    main()
