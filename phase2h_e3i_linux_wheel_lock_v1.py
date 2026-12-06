#!/usr/bin/env python3
"""Phase 2H-E3I: inspect and freeze a Linux ARM64 EvalPlus wheel lock.

Everything in this CLI is offline and read-only except explicit --stage, which
writes JSON, Dockerfile and requirements.lock evidence, never runs those files.
NO pip download/install, Docker build/run/pull, EvalPlus import, candidate or
canonical execution, model requests, or permission elevation occurs here.
"""
from __future__ import annotations

import argparse
from collections import Counter
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import zipfile
from importlib import metadata

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_wheel_filename

import phase2h_e2_unified_v1 as V1
import phase2h_e3h_mbpp_canary_adapter_v1 as E3H
import phase2h_e3g_trusted_docker_smoke_v1_1 as E3G

ROOT = Path(__file__).resolve().parent
SCRIPT = 'phase2h_e3i_linux_wheel_lock_v1.py'
WORK = ROOT / 'results/phase2h/e3i_linux_wheel_lock_v1'
SNAPSHOT = Path.home() / 'ResearchEvidence/phase2h_e3i_linux_wheel_lock_v1'
KIND = 'PHASE2H_E3I_LINUX_WHEEL_LOCK_SNAPSHOT_V1'
E3H_SHA = '7b8e3f3453de303dd805c39b01a1d07e5edd010161b606e20ed5cb8a2931d4ca'
ADAPTER_SHA = '9aac4b741723d8a9ab1ef2e3c5026b2cf807e00eba6c116680efca3e29afe32f'
BASE = 'python@sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535'
IMAGE_ID = 'sha256:07d4824036af339fa1b6ef769cc99d9c10a141769538b52b3b597c84f7a7b535'
EVALPLUS_PIN = '0.3.1'
EVALPLUS_PYPI_WHEEL_SHA = 'cd601debb67419113d10ac5c3317689d847f27de5d8cf3837975f3cab571b75d'
MAX_WHEELS = 400
MAX_BYTES = 8_000_000_000
MAX_ONE = 1_500_000_000


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def require_safe_file(path: Path, maxbytes: int = MAX_ONE):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Refuse missing/symlinked file: ' + str(path))
    if path.stat().st_size > maxbytes or path.stat().st_size <= 0:
        raise ValueError('File too large or empty: ' + str(path))


def predecessor() -> dict:
    """Historical E3H check; does not call E3H.evidence or execute any code."""
    plan_bytes = V1.safe_read(E3H.WORK, 'adapter_plan_v1.json')
    result = V1.verify_snapshot(E3H.SNAPSHOT, E3H.KIND, sha(plan_bytes))
    if result != E3H_SHA:
        raise ValueError('Frozen E3H snapshot SHA mismatch')
    plan = json.loads(plan_bytes)
    if (plan.get('subset_adapter_sha256') != ADAPTER_SHA or
            plan.get('runtime_image_from_trusted_smoke') != BASE or
            plan.get('selected_tasks') != 20 or
            plan.get('original_generated_candidates') != 39 or
            plan.get('official_base_inputs') != 61 or
            plan.get('official_plus_inputs') != 2119 or
            plan.get('test_execution_authorized') is not False):
        raise ValueError('Frozen E3H plan / execution boundary mismatch')
    local_adapter = ROOT / E3H.ADAPTER_FILE
    require_safe_file(local_adapter, 1_000_000)
    if file_sha(local_adapter) != ADAPTER_SHA:
        raise ValueError('Local E3H adapter code differs from frozen plan')
    if E3G.IMAGE != BASE or E3G.IMAGE_ID != IMAGE_ID:
        raise ValueError('Verified runtime identity reference changed')
    # Check packaging metadata only. Do not import EvalPlus or its dependencies.
    if metadata.version('evalplus') != EVALPLUS_PIN:
        raise ValueError('Host EvalPlus metadata changed from 0.3.1')
    return {'e3h_snapshot_sha256': E3H_SHA, 'e3h_adapter_sha256': ADAPTER_SHA,
            'base_image': BASE, 'base_image_config_id': IMAGE_ID,
            'evalplus_distribution_version': EVALPLUS_PIN,
            'target_python': 'CPython 3.11', 'target_os': 'Linux',
            'target_architecture': 'aarch64',
            'host_packages_are_not_container_packages': True,
            'reference_canaries_authorized': False,
            'generated_candidates_authorized': False,
            'container_build_authorized': False}


def target_marker_environment() -> dict[str, str]:
    env = default_environment()
    env.update({'implementation_name': 'cpython', 'python_version': '3.11',
                'python_full_version': '3.11.0', 'sys_platform': 'linux',
                'os_name': 'posix', 'platform_system': 'Linux',
                'platform_machine': 'aarch64', 'extra': ''})
    return env


def supported_tags(tags: set) -> bool:
    for tag in tags:
        abi = tag.abi
        inter = tag.interpreter
        plat = tag.platform
        if plat == 'any':
            if (inter in ('py3', 'py311', 'py310', 'py39') or
                    (inter.startswith('cp3') and abi == 'abi3')):
                return True
        if (plat.startswith('manylinux') and plat.endswith('_aarch64') and
                ((inter == 'cp311' and abi in ('cp311', 'abi3', 'none')) or
                 (abi == 'abi3' and inter.startswith('cp3') and
                  int(inter[2:]) <= 311))):
            return True
    return False


def wheel_metadata(path: Path, name: str, version: str) -> tuple[list[str], str]:
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if len(names) > 150000:
                raise ValueError('Wheel archive has excessive members')
            for member in names:
                parts = member.split('/')
                if (member.startswith('/') or '\\' in member or
                        '..' in parts or not member or '\x00' in member):
                    raise ValueError('Unsafe wheel archive member')
            candidates = [x for x in names if x.endswith('.dist-info/METADATA')]
            if len(candidates) != 1:
                raise ValueError('Wheel must have exactly one METADATA')
            info = z.getinfo(candidates[0])
            if info.file_size > 3_000_000:
                raise ValueError('Wheel METADATA unusually large')
            raw = z.read(candidates[0])
            meta = BytesParser().parsebytes(raw)
            if canonicalize_name(meta.get('Name', '')) != name or meta.get('Version') != version:
                raise ValueError('Wheel METADATA identity differs from filename')
            requires_python = meta.get('Requires-Python', '')
            if requires_python and '3.11' not in SpecifierSet(requires_python):
                raise ValueError('Wheel rejects Python 3.11')
            return meta.get_all('Requires-Dist', []), sha(raw)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError('Invalid wheel ZIP: ' + path.name) from exc


def inspect_wheelhouse(folder: Path) -> tuple[dict, bytes, bytes]:
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Wheelhouse is missing or symlinked')
    paths = sorted(folder.iterdir(), key=lambda x: x.name)
    if not paths or len(paths) > MAX_WHEELS:
        raise ValueError('Wheelhouse empty or too many files')
    by_name = {}
    total = 0
    for path in paths:
        if not path.name.endswith('.whl'):
            raise ValueError('Wheelhouse must contain wheel files ONLY: ' + path.name)
        require_safe_file(path)
        total += path.stat().st_size
        if total > MAX_BYTES:
            raise ValueError('Wheelhouse exceeds file size policy')
        try:
            name, version, build, tags = parse_wheel_filename(path.name)
        except (ValueError, TypeError) as exc:
            raise ValueError('Invalid wheel filename: ' + path.name) from exc
        if not supported_tags(tags):
            raise ValueError('Wheel is not an accepted Linux ARM64 / CPython 3.11 wheel: ' + path.name)
        if name in by_name:
            raise ValueError('Multiple wheels for one distribution: ' + name)
        raw_reqs, meta_sha = wheel_metadata(path, name, str(version))
        h = file_sha(path)
        if name == 'evalplus':
            if str(version) != EVALPLUS_PIN or h != EVALPLUS_PYPI_WHEEL_SHA:
                raise ValueError('EvalPlus wheel differs from the official 0.3.1 PyPI wheel pin')
        by_name[name] = {'name': name, 'version': str(version), 'filename': path.name,
                         'sha256': h, 'size': path.stat().st_size,
                         'metadata_sha256': meta_sha, 'requires_dist': raw_reqs}
    if 'evalplus' not in by_name:
        raise ValueError('Official evalplus==0.3.1 wheel missing')
    env = target_marker_environment()
    edges = 0
    for name, entry in by_name.items():
        for text in entry['requires_dist']:
            try:
                req = Requirement(text)
                if req.marker and not req.marker.evaluate(env):
                    continue
                dep_name = canonicalize_name(req.name)
                dep = by_name.get(dep_name)
                if dep is None:
                    raise ValueError(f'Active dependency missing: {name} -> {dep_name} ({text})')
                if req.specifier and dep['version'] not in req.specifier:
                    raise ValueError(f'Active dependency mismatch: {name} -> {dep_name} ({text})')
                edges += 1
            except Exception as exc:
                if isinstance(exc, ValueError):
                    raise
                raise ValueError(f'Cannot evaluate requirement for {name}: {text}') from exc
    lock_lines = [f"{entry['name']}=={entry['version']} --hash=sha256:{entry['sha256']}"
                  for entry in sorted(by_name.values(), key=lambda v: v['name'])]
    lock = ('# Locked Linux ARM64 / CPython 3.11 wheels. Generated from verified wheel bytes.\n'
            '# Install only with --no-index --require-hashes --only-binary=:all:.\n'
            + '\n'.join(lock_lines) + '\n').encode()
    report = {'record_type': 'PHASE2H_E3I_WHEELHOUSE_AUDIT_V1',
              'target': 'CPython 3.11 Linux aarch64', 'wheel_count': len(by_name),
              'total_wheel_bytes': total, 'active_dependency_edges': edges,
              'official_evalplus_wheel_sha256': EVALPLUS_PYPI_WHEEL_SHA,
              'wheels': [{k:v for k,v in row.items() if k != 'requires_dist'}
                         for row in sorted(by_name.values(), key=lambda v:v['name'])],
              'offline_install_tested': False, 'docker_build_authorized': False,
              'benchmark_or_reference_executed': False}
    return report, lock, dockerfile()


def dockerfile() -> bytes:
    # Dockerfile is GENERATED FOR FUTURE OWNER-APPROVED BUILD, not executed here.
    return f'''# syntax=docker/dockerfile:1.6
# Phase 2H-E3I frozen offline recipe. Do NOT build without separate owner approval.
FROM {BASE} AS wheel_install
ENV PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN --network=none python -m venv /opt/evalplus-venv
COPY requirements.lock /tmp/requirements.lock
COPY wheels/ /tmp/wheels/
RUN --network=none /opt/evalplus-venv/bin/python -m pip install --no-index --no-cache-dir --only-binary=:all: --require-hashes --find-links=/tmp/wheels -r /tmp/requirements.lock && /opt/evalplus-venv/bin/python -m pip check
FROM {BASE}
COPY --from=wheel_install /opt/evalplus-venv /opt/evalplus-venv
ENV PATH="/opt/evalplus-venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PIP_NO_INDEX=1
USER 65534:65534
CMD ["python", "-V"]
'''.encode()


def canonical(obj) -> bytes:
    return V1.canonical(obj)


def evidence(folder: Path) -> dict[str, bytes]:
    predecessor_data = predecessor()
    report, lock, recipe = inspect_wheelhouse(folder)
    plan = {**predecessor_data, 'record_type': 'PHASE2H_E3I_LINUX_WHEEL_LOCK_PLAN_V1',
            'wheelhouse_report_sha256': sha(canonical(report)),
            'requirements_lock_sha256': sha(lock),
            'dockerfile_sha256': sha(recipe),
            'build_recipe_is_not_executed': True, 'build_requires_separate_owner_authorization': True,
            'reference_canaries_not_executed': True,
            'gemini_candidates_not_executed': True,
            'container_runtime_compatibility_verified': False}
    manifest = {'record_type': KIND, 'plan_sha256': sha(canonical(plan)),
                'wheel_count': report['wheel_count'],
                'wheelhouse_report_sha256': sha(canonical(report)),
                'lock_sha256': sha(lock), 'dockerfile_sha256': sha(recipe),
                'files_pinned_externally_by_sha256': True,
                'docker_build_calls': 0, 'container_runs': 0,
                'semantic_scores': None, 'execution_authorized': False}
    return {'plan_v1.json': canonical(plan), 'wheelhouse_report_v1.json': canonical(report),
            'requirements.lock': lock, 'Dockerfile': recipe,
            'manifest_v1.json': canonical(manifest)}


def verify_snapshot(folder: Path, items: dict[str,bytes]) -> str:
    if WORK.is_symlink() or not WORK.is_dir() or {p.name for p in WORK.iterdir()} != set(items):
        raise ValueError('E3I work directory contents mismatch')
    for filename, expected in items.items():
        if V1.safe_read(WORK, filename, limit=MAX_ONE) != expected:
            raise ValueError('E3I frozen result changed: ' + filename)
    return V1.verify_snapshot(SNAPSHOT, KIND, sha(items['plan_v1.json']))


def print_report(items: dict[str,bytes]):
    report = json.loads(items['wheelhouse_report_v1.json'])
    plan = json.loads(items['plan_v1.json'])
    print('PHASE 2H-E3I LINUX ARM64 WHEELHOUSE: OFFLINE AUDIT PASS')
    print('Frozen E3H snapshot:', plan['e3h_snapshot_sha256'])
    print('Python / platform:', report['target'])
    print('Wheels:',report['wheel_count'],'Dependency edges:',report['active_dependency_edges'])
    print('Pinned source image:',plan['base_image'])
    print('Official EvalPlus wheel hash:',report['official_evalplus_wheel_sha256'])
    print('Wheelhouse report SHA256:',sha(items['wheelhouse_report_v1.json']))
    print('Requirements lock SHA256:',sha(items['requirements.lock']))
    print('Plan SHA256:',sha(items['plan_v1.json']))
    print('NO pip/network/Docker/build/benchmark/canary/candidate execution.')
    print('BUILD/EXECUTION: BLOCKED_UNTIL_SEPARATE_OWNER_APPROVAL')


def stage(folder: Path):
    items = evidence(folder)
    V1.new_dir(WORK)
    for name, value in items.items():
        V1.write_once(WORK/name, value)
    verified = evidence(folder)
    if verified != items:
        raise ValueError('Wheelhouse changed during E3I preparation')
    snapshot_files = {SCRIPT: V1.safe_read(ROOT,SCRIPT,limit=1_000_000)}
    snapshot_files.update({'results/phase2h/e3i_linux_wheel_lock_v1/'+name:data
                           for name,data in items.items()})
    V1.snapshot(SNAPSHOT, KIND, sha(items['plan_v1.json']), snapshot_files)
    print_report(items)
    print('PHASE 2H-E3I LOCK SNAPSHOT: VERIFIED; BUILD AND EXECUTION BLOCKED')


def download_plan():
    print('OFFLINE PLAN ONLY. This command does not download anything.')
    print('Use the following separately on your Mac to acquire PyPI wheels (network required):')
    print('''\ncd /Users/jo/projects/Research
mkdir -p "$HOME/ResearchEvidence/official_wheels/e3i_linux_arm64/wheels"
.venv/bin/python -m pip download --only-binary=:all: \\
  --implementation cp --python-version 311 --abi cp311 \\
  --platform manylinux_2_17_aarch64 --platform manylinux2014_aarch64 \\
  --platform manylinux_2_28_aarch64 --platform manylinux_2_34_aarch64 \\
  --dest "$HOME/ResearchEvidence/official_wheels/e3i_linux_arm64/wheels" \\
  'evalplus==0.3.1'
''')
    print('If download/resolution fails, preserve the error and do not substitute sdists or a host/macOS wheel.')
    print('DO NOT run docker build or evalplus evaluation; this is not execution approval.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for mode in ('preflight','download-plan','audit-wheelhouse','stage','review'):
        group.add_argument('--'+mode, action='store_true')
    parser.add_argument('--wheelhouse',type=Path)
    args = parser.parse_args()
    if args.download_plan:
        download_plan()
        return
    if args.preflight:
        state=predecessor()
        print('PHASE 2H-E3I HISTORICAL E3H + HOST METADATA: READ-ONLY PASS')
        print(json.dumps(state,sort_keys=True,indent=2))
        print('NO container image build/run, package installation, model or benchmark execution.')
        return
    if args.wheelhouse is None:
        parser.error('--wheelhouse is required for wheelhouse audit, stage or review')
    if args.audit_wheelhouse:
        print_report(evidence(args.wheelhouse))
    elif args.stage:
        stage(args.wheelhouse)
    elif args.review:
        items=evidence(args.wheelhouse)
        manifest_sha=verify_snapshot(args.wheelhouse,items)
        print_report(items)
        print('Snapshot manifest SHA256:',manifest_sha)
        print('PHASE 2H-E3I LOCK SNAPSHOT: VERIFIED; BUILD AND EXECUTION BLOCKED')

if __name__ == '__main__':
    main()
