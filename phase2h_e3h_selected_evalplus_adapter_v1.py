#!/usr/bin/env python3
"""Dependency-injected, selected-task EvalPlus adapter (NO CLI, NO auto-execution).

These functions intentionally do not import EvalPlus, execute source, open a cache,
or run a subprocess. They are intended for a future separately authorized and
isolated Linux container. Unit tests pass fake callbacks only.

CALLING compute_reference_in_memory / check_canary WITH REAL OFFICIAL CALLBACKS
WILL EXECUTE PYTHON SOURCE. Do not invoke on the host, or without separate owner
approval, sandbox attestation, and a frozen dependency lock.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping
from typing import Any

MAX_SELECTED = 20
NEGATIVE_MARKER = 'E3H_INTENTIONAL_NEGATIVE_CANARY'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def check_selected(problems: Mapping[str, dict], ids: list[str]) -> dict[str, dict]:
    if not isinstance(ids, list) or len(ids) != MAX_SELECTED or len(set(ids)) != MAX_SELECTED:
        raise ValueError('Exactly 20 distinct selected development task IDs required')
    if set(problems) != set(ids):
        raise ValueError('Evaluator must receive exactly the 20 selected tasks, no heldouts')
    for task_id, task in problems.items():
        if task.get('task_id') != task_id or not re.fullmatch(r'Mbpp/[0-9]+', task_id):
            raise ValueError('Invalid task identifier')
        if not isinstance(task.get('entry_point'), str) or not task['entry_point'].isidentifier():
            raise ValueError('Non-callable task entry point')
        if not isinstance(task.get('prompt'), str) or not isinstance(task.get('canonical_solution'), str):
            raise ValueError('Missing official reference source')
        if not isinstance(task.get('base_input'), list) or not isinstance(task.get('plus_input'), list):
            raise ValueError('Missing official base or plus inputs')
        if not task['base_input'] or not task['plus_input']:
            raise ValueError('Selected task lacks test coverage')
        if 'atol' not in task:
            raise ValueError('Official comparison tolerance missing')
    return dict(problems)


def negative_control_source(entry_point: str) -> str:
    if not isinstance(entry_point, str) or not entry_point.isidentifier():
        raise ValueError('Invalid entry point for negative canary')
    # Deliberate, deterministic failure; no model text or candidate program.
    return (f'def {entry_point}(*args, **kwargs):\n'
            f'    raise RuntimeError("{NEGATIVE_MARKER}")\n')


def compute_reference_in_memory(
    selected: Mapping[str, dict],
    trusted_exec: Callable[..., tuple[Any, list[float]]],
    output_not_none_entries: set[str],
) -> dict[str, dict]:
    """MUST run only in approved restricted container.

    Uses official EvalPlus trusted_exec when injected. Does NOT call
    get_groundtruth and therefore does NOT use its shared pickle cache.
    The official callback is responsible for native input decoding and timing.
    """
    if not callable(trusted_exec) or not isinstance(output_not_none_entries, set):
        raise ValueError('Official trusted_exec callback and oracle set required')
    if len(selected) != MAX_SELECTED:
        raise ValueError('Must supply exactly the verified selected 20 tasks')
    expected = {}
    for task_id in sorted(selected):
        p = selected[task_id]
        code = p['prompt'] + p['canonical_solution']
        row = {}
        for scope, key in (('base', 'base_input'), ('plus', 'plus_input')):
            output, times = trusted_exec(
                code, p[key], p['entry_point'],
                record_time=True,
                output_not_none=p['entry_point'] in output_not_none_entries,
            )
            if len(output) != len(p[key]) or len(times) != len(p[key]):
                raise ValueError('Official reference output/time lengths mismatch')
            row[scope] = output
            row[scope + '_time'] = times
        expected[task_id] = row
    return expected


def check_canary(
    task: dict,
    expected: dict,
    solution: str,
    check_correctness: Callable[..., dict],
    identifier: str,
) -> dict:
    """MUST run only in approved restricted container, not through E3H CLI.

    Mirrors the official check_correctness interface, for one task at a time.
    It does not bypass the official comparator or execute any other task.
    """
    if not callable(check_correctness) or not isinstance(solution, str):
        raise ValueError('Official check callback and literal source required')
    if not isinstance(identifier, str) or not identifier.startswith('E3H-CANARY-'):
        raise ValueError('Canary-only identifier required')
    for key in ('base', 'plus', 'base_time', 'plus_time'):
        if key not in expected:
            raise ValueError('Missing official reference output or timing')
    if len(expected['base']) != len(task['base_input']) or len(expected['plus']) != len(task['plus_input']):
        raise ValueError('Reference output/input count mismatch')
    # Deliberately no cache access, task expansion, candidate lookup, or CLI.
    result = check_correctness(
        'mbpp', 0, task, solution, expected,
        base_only=False, fast_check=False, identifier=identifier,
    )
    if not isinstance(result, dict) or result.get('task_id') != task['task_id']:
        raise ValueError('Unexpected official result task ID')
    return result


def classify_canary(result: dict, kind: str, pass_status: str, fail_status: str) -> str:
    """Treat TIMEOUT/ERROR/UNKNOWN as inconclusive, never a successful negative."""
    if kind not in ('positive', 'negative') or pass_status == fail_status:
        raise ValueError('Invalid canary type or official PASS/FAIL sentinels')
    if not isinstance(result, dict):
        raise ValueError('Official result must be object')
    states = []
    for scope in ('base', 'plus'):
        item = result.get(scope)
        if (not isinstance(item, (tuple, list)) or len(item) != 2 or
                isinstance(item[1], (str, bytes, dict)) or
                not hasattr(item[1], '__len__') or not hasattr(item[1], '__iter__')):
            raise ValueError('Official result has unexpected status/details shape')
        states.append(item[0])
    if kind == 'positive' and states == [pass_status, pass_status]:
        return 'EXPECTED_POSITIVE_PASS'
    if kind == 'negative' and states == [fail_status, fail_status]:
        return 'EXPECTED_NEGATIVE_FAIL'
    return 'CANARY_REVIEW_REQUIRED'
