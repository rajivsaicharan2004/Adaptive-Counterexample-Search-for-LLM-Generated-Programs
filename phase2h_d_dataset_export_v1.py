#!/usr/bin/env python3
"""Phase 2H-D: opt-in, networked PUBLIC DATASET EXPORTER only.

This file imports trusted benchmark loaders when --fetch-source or --fetch-all
is explicitly invoked. It NEVER executes benchmark source, candidate code,
benchmark tests, ground-truth solutions, model calls, Docker, or scoring.
It drops private tests/canonical solutions from local task-selection exports.
Network fetches can be large, especially LiveCodeBench; prefer metered Wi-Fi.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from importlib import metadata as package_metadata

ROOT = Path(__file__).resolve().parent
DEST = ROOT / 'datasets/phase2h_d_raw_v1'
EIGHT = ('HumanEval/129','HumanEval/69','HumanEval/112','HumanEval/90',
         'HumanEval/111','HumanEval/74','HumanEval/148','HumanEval/150')
DATASETS = ('humaneval_plus','mbpp_plus','livecodebench','bigcodebench_hard')
MAX_EXPORT_CASES = 512
MAX_STREAM_ROWS = {'livecodebench': 48, 'bigcodebench_hard': 32}
EVALPLUS_RELEASES = {'humaneval_plus': 'v0.1.10', 'mbpp_plus': 'v0.2.0'}
HF_OPTIONS = {
    'livecodebench': ('livecodebench/code_generation_lite', 'release_v2', 'test'),
    'bigcodebench_hard': ('bigcode/bigcodebench-hard', None, 'v0.1.4'),
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(o) -> bytes:
    return (json.dumps(o, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


def json_safe(value):
    """Accept JSON primitives and containers only; reject binary/tuple/set/custom values."""
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not (-float('inf') < value < float('inf')):
            raise TypeError('nonfinite')
        return value
    if type(value) is list:
        return [json_safe(x) for x in value]
    if type(value) is dict and all(type(k) is str for k in value):
        return {k: json_safe(v) for k, v in value.items()}
    raise TypeError('Unsupported non-JSON input type: ' + type(value).__name__)


def export_args(raw_cases):
    """Convert only the OUTERMOST tuple of positional arguments to a list."""
    items = []
    skipped = 0
    for frame in raw_cases:
        if type(frame) not in (tuple, list):
            skipped += 1
            continue
        try:
            cleaned = json_safe(list(frame))
            if len(canonical(cleaned)) > 65536:
                raise TypeError('oversize')
        except (TypeError, ValueError, OverflowError):
            skipped += 1
            continue
        items.append(cleaned)
    items.sort(key=lambda x: sha(canonical(x)))
    # Preserve duplicate arguments as given by source for honest overlap reporting.
    return items[:MAX_EXPORT_CASES], {'source_test_inputs': len(raw_cases),
                    'unserializable_skipped': skipped, 'capped_to': MAX_EXPORT_CASES,
                    'selected': min(len(items), MAX_EXPORT_CASES),
                    'sampling_policy': 'sort_by_SHA256_of_JSON_args_then_select_first_N'}


def evalplus_rows(dataset: str):
    try:
        import evalplus
        from evalplus.data import (get_human_eval_plus, get_mbpp_plus,
                                   get_human_eval_plus_hash, get_mbpp_plus_hash)
    except ImportError as exc:
        raise RuntimeError('Install benchmark export dependencies: pip install evalplus') from exc
    version = EVALPLUS_RELEASES[dataset]
    if dataset == 'humaneval_plus':
        all_items = get_human_eval_plus(version=version)
        official_digest = get_human_eval_plus_hash(version=version)
        selected = [all_items[x] for x in EIGHT]
    else:
        all_items = get_mbpp_plus(version=version)
        official_digest = get_mbpp_plus_hash(version=version)
        selected = [all_items[x] for x in sorted(all_items)]
    results = []
    stat = {}
    for row in selected:
        task_id = row['task_id']
        inputs, counts = export_args(row['plus_input'])
        if dataset == 'humaneval_plus' and task_id not in EIGHT:
            raise ValueError('HumanEval task scope invalid')
        results.append({'task_id': task_id, 'prompt': row['prompt'],
                        'entry_point': row['entry_point'], 'plus_inputs': inputs})
        stat[task_id] = counts
    provenance = {'source_repository': 'evalplus/' + ('humanevalplus_release' if dataset == 'humaneval_plus' else 'mbppplus_release'),
                  'resolved_revision': version,
                  'official_evalplus_dataset_hash_md5': official_digest,
                  'evalplus_installed_version': getattr(evalplus, '__version__', 'not_exposed'),
                  'plus_inputs_export_metadata': stat,
                  'selection_policy': 'all_eight_frozen_tasks' if dataset == 'humaneval_plus' else 'all_versioned_MBPP_plus_tasks'}
    return results, provenance


def hf_rows(dataset: str):
    try:
        from huggingface_hub import HfApi
        from datasets import load_dataset
    except ImportError as exc:
        raise RuntimeError('Install benchmark export dependencies: pip install datasets huggingface_hub') from exc
    repo, config, split = HF_OPTIONS[dataset]
    # Resolve unpinned main exactly once, then request data using the immutable SHA.
    revision = HfApi().dataset_info(repo, revision='main').sha
    if (not isinstance(revision, str) or len(revision) != 40 or
            any(char not in '0123456789abcdef' for char in revision)):
        raise RuntimeError('Could not resolve exact Hugging Face dataset commit')
    kw = {'path': repo, 'split': split, 'revision': revision, 'streaming': True,
          }
    if config is not None:
        kw['name'] = config
    stream = load_dataset(**kw)
    selected = []
    max_count = MAX_STREAM_ROWS[dataset]
    for record in stream:
        if dataset == 'livecodebench':
            selected.append({'question_id': record['question_id'],
                             'question_content': record['question_content'],
                             'difficulty': record.get('difficulty', ''),
                             'contest_date': record.get('contest_date', ''),
                             'platform': record.get('platform', ''),
                             'starter_code': record.get('starter_code', '') or ''})
        else:
            selected.append({'task_id': record['task_id'],
                             'instruct_prompt': record['instruct_prompt'],
                             'entry_point': record['entry_point'],
                             'libs': record.get('libs', '')})
        if len(selected) == max_count:
            break
    if len(selected) < max_count:
        raise RuntimeError(f'Not enough streamed {dataset} rows: {len(selected)}')
    provenance = {'source_repository': repo, 'resolved_revision': revision,
                  'dataset_configuration': config, 'dataset_split': split,
                  'selection_policy': f'first_{max_count}_stream_rows_nonrandom_temporally_biased',
                  'private_and_canonical_and_test_fields_dropped': True}
    return selected, provenance


def write_export(dataset: str, rows: list, provenance: dict):
    if dataset not in DATASETS or not rows:
        raise ValueError('Unknown or empty dataset')
    if DEST.is_symlink() or (DEST.parent.exists() and DEST.parent.is_symlink()):
        raise ValueError('Unsafe/symlinked dataset export directory')
    if not DEST.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Dataset exports must remain within project root')
    DEST.mkdir(parents=True, exist_ok=True)
    raw = b''.join(json.dumps(x, sort_keys=True, ensure_ascii=True, allow_nan=False,
                             separators=(',', ':')).encode() + b'\n' for x in rows)
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError('Export exceeds 32MB pilot limit')
    data_path = DEST / (dataset + '.jsonl')
    prov_path = DEST / (dataset + '.provenance.json')
    if data_path.exists() or data_path.is_symlink() or prov_path.exists() or prov_path.is_symlink():
        raise ValueError('Export is write-once; existing records must be reviewed: ' + dataset)
    versions = {}
    for package in ('evalplus','datasets','huggingface_hub'):
        try:
            versions[package] = package_metadata.version(package)
        except package_metadata.PackageNotFoundError:
            continue
    info = {'record_type': 'PHASE2HD_EXPORT_PROVENANCE_V1', 'dataset': dataset,
            'installed_loader_versions': versions,
            'export_utc': datetime.now(timezone.utc).isoformat(),
            'exporter_sha256': sha((ROOT / 'phase2h_d_dataset_export_v1.py').read_bytes()),
            'data_sha256': sha(raw), 'row_count': len(rows),
            'no_model_or_candidate_execution': True, 'not_a_blind_benchmark': True,
            **provenance}
    with data_path.open('xb') as f:
        f.write(raw)
    with prov_path.open('xb') as f:
        f.write(canonical(info))
    print('EXPORTED:', dataset, 'records:', len(rows))
    print('Revision:', info['resolved_revision'])
    print('SHA256:', sha(raw))
    print('No model/candidate/oracle/Docker execution.')


def fetch_one(dataset: str):
    rows, provenance = (evalplus_rows(dataset) if dataset in EVALPLUS_RELEASES else hf_rows(dataset))
    write_export(dataset, rows, provenance)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--fetch-all', action='store_true')
    group.add_argument('--fetch-source', choices=DATASETS)
    group.add_argument('--status', action='store_true')
    a = p.parse_args()
    if a.status:
        print('OFFLINE DATASET EXPORT STATUS')
        for ds in DATASETS:
            files = (DEST / (ds + '.jsonl'), DEST / (ds + '.provenance.json'))
            print(ds, 'EXPORTED' if all(x.is_file() for x in files) else 'MISSING')
        print('Source versions: EvalPlus H+ v0.1.10; MBPP+ v0.2.0; HF exact SHA captured on opt-in fetch')
        print('No network or files written.')
    elif a.fetch_source:
        fetch_one(a.fetch_source)
    else:
        print('Fetching four PUBLIC datasets sequentially; LiveCodeBench can download substantial data.')
        print('No Google API/model or Docker calls. Existing source exports will never be overwritten.')
        for ds in DATASETS:
            path = DEST / (ds + '.jsonl')
            if path.exists():
                raise ValueError('Existing export encountered; use --status and review before resuming: ' + ds)
            fetch_one(ds)
        print('PHASE 2H-D FOUR DATASET EXPORTS: COMPLETE')


if __name__ == '__main__':
    main()
