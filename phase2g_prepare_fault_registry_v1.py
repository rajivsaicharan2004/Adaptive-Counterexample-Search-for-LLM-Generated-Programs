#!/usr/bin/env python3
"""Phase 2G: source-only, development-only fault/oracle registry preparation.

Never imports untrusted candidate modules, executes programs, calls a model, or
accesses validation/heldout data. This tool writes only NEW draft 2G files.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

COHORT_SHA = '7ee24e3e21158355aa96d0ea9c9162a81fd6502af9cbe86451862ee5ed9e93cb'
SUMMARY_SHA = 'ee2bc22bfd7c660930c2913feec92a28722f1a18535d15d684ef0f100734f460'
SUMMARY_REL = 'results/phase2f/phase2f_evaluation_summary_v1.json'
COHORT_REL = 'results/phase2f/primary_acquisition_cohort_manifest_v1.json'
ORACLE_REL = 'phase2f_oracles_v1.py'
MUTANT_REL = 'phase2f_mutant_calibration_v1.py'
OUTPUT_REL = 'results/phase2g/phase2g_oracle_fault_registry_draft_v1.json'
CHECKLIST_REL = 'results/phase2g/phase2g_oracle_review_checklist_v1.md'
TASKS = ('HumanEval/129', 'HumanEval/69', 'HumanEval/112', 'HumanEval/90',
         'HumanEval/111', 'HumanEval/74', 'HumanEval/148', 'HumanEval/150')
METHODS = ('sampling', 'diverse', 'boundary')

REVIEW = {
    'HumanEval/129': {
        'entry_point': 'minPath',
        'domain_from_frozen_oracle': 'Permutation square grids 2..4, k 1..8',
        'review_risks': ['Path revisits and k greater than number of cells', 'Lexicographic minimization and starting-cell interpretation', 'Generalization beyond grid size four'],
        'proposed_fault_families': ['incorrect visit restrictions', 'off-by-one path length', 'locally greedy versus globally minimal path'],
        'proposed_metamorphic_checks': ['Permuting irrelevant representation should not change the optimal value sequence unless adjacency changes; must formalize before use'],
    },
    'HumanEval/69': {
        'entry_point': 'search',
        'domain_from_frozen_oracle': 'Positive integer list length 1..60, elements 1..100',
        'review_risks': ['Candidate value versus occurrence threshold', 'Highest qualifying value versus lowest', 'Values above list length'],
        'proposed_fault_families': ['wrong max/min choice', 'off-by-one frequency threshold', 'incorrect default -1'],
        'proposed_metamorphic_checks': ['Input permutation invariance; verify semantic assumptions'],
    },
    'HumanEval/112': {
        'entry_point': 'reverse_delete',
        'domain_from_frozen_oracle': 'Two ASCII strings, each at most 80 characters',
        'review_risks': ['Removing all occurrences of any character in c', 'Case-sensitive matching', 'Empty-string palindrome interpretation'],
        'proposed_fault_families': ['remove only first occurrence', 'incorrect empty palindrome', 'incorrect character membership'],
        'proposed_metamorphic_checks': ['Reordering or duplicating characters of c should not change the result'],
    },
    'HumanEval/90': {
        'entry_point': 'next_smallest',
        'domain_from_frozen_oracle': 'Integer list up to 80 elements, values -100..100',
        'review_risks': ['Second distinct value versus second positional value', 'Negative integers and duplicates', 'Missing second distinct value'],
        'proposed_fault_families': ['duplicate-min bug', 'bad sentinel for negatives', 'incorrect missing-value return'],
        'proposed_metamorphic_checks': ['Input permutation invariance; adding an existing duplicate should not change the answer'],
    },
    'HumanEval/111': {
        'entry_point': 'histogram',
        'domain_from_frozen_oracle': 'Single-space-separated lowercase character tokens, at most 80 tokens, or empty string',
        'review_risks': ['All tied most frequent tokens must be retained', 'Single-space-only restricted domain', 'Empty input'],
        'proposed_fault_families': ['drop tied maxima', 'incorrect whitespace treatment', 'empty-case crash'],
        'proposed_metamorphic_checks': ['Token permutation invariance'],
    },
    'HumanEval/74': {
        'entry_point': 'total_match',
        'domain_from_frozen_oracle': 'Two ASCII string lists, each at most 20 strings of length up to 40',
        'review_risks': ['Return first list on equal total lengths', 'Empty strings and empty lists', 'Count characters not number of strings'],
        'proposed_fault_families': ['tie-breaking error', 'compare list sizes instead of string lengths', 'wrong branch condition'],
        'proposed_metamorphic_checks': ['Reordering strings within a list does not change branch selection; output order must be considered'],
    },
    'HumanEval/148': {
        'entry_point': 'bf',
        'domain_from_frozen_oracle': 'Two strings at most 30 characters; recognized solar-system planet names',
        'review_risks': ['Reverse-order endpoints', 'Invalid names return empty tuple', 'Same endpoint and exclusive bounds'],
        'proposed_fault_families': ['incorrect reverse traversal', 'inclusive endpoints', 'invalid-name crash'],
        'proposed_metamorphic_checks': ['Reversing the two valid endpoints yields the same intermediate planet tuple'],
    },
    'HumanEval/150': {
        'entry_point': 'x_or_y',
        'domain_from_frozen_oracle': 'n in 0..10000; branch values -1000..1000',
        'review_risks': ['0 and 1 are nonprime', 'Edge primes and pseudoprimes', 'Existing synthetic mutant sensitivity was only 1/128'],
        'proposed_fault_families': ['1-is-prime error', 'incorrect divisor upper bound', 'parity-only prime shortcut'],
        'proposed_metamorphic_checks': ['Changing x and y alters selected value but never primality decision'],
    },
}


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def checked_path(root: Path, rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute() or not p.parts or '..' in p.parts:
        raise ValueError(f'Unsafe relative path: {rel!r}')
    target = root / p
    if not target.resolve().is_relative_to(root):
        raise ValueError(f'Path escapes project: {rel!r}')
    if not target.is_file() or target.is_symlink():
        raise ValueError(f'Missing or symlinked source: {rel!r}')
    return target


def checked_read(root: Path, rel: str, expected: str | None = None) -> bytes:
    payload = checked_path(root, rel).read_bytes()
    if expected is not None and digest(payload) != expected:
        raise ValueError(f'Integrity mismatch: {rel}')
    return payload


def json_read(root: Path, rel: str, expected: str) -> dict:
    return json.loads(checked_read(root, rel, expected))


def inspect_python_source(data: bytes, required: set[str], rel: str) -> dict:
    # AST parsing does NOT execute or import this code.
    tree = ast.parse(data.decode('utf-8'), filename=rel)
    functions = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    missing = required - functions
    if missing:
        raise ValueError(f'{rel} missing required functions: {sorted(missing)}')
    return {'sha256': digest(data), 'functions_checked': sorted(required), 'static_ast_parse_only': True}


def validate_and_build(root: Path) -> dict:
    summary = json_read(root, SUMMARY_REL, SUMMARY_SHA)
    cohort = json_read(root, COHORT_REL, COHORT_SHA)
    if summary.get('record_type') != 'PHASE2F_FROZEN_DEVELOPMENT_EVALUATION_SUMMARY_V1':
        raise ValueError('Unexpected Phase 2F summary type')
    if summary.get('scope') != 'researcher_self_attested_development_only':
        raise ValueError('Incorrect scope')
    if summary.get('cohort_manifest_sha256') != COHORT_SHA:
        raise ValueError('Summary links to wrong cohort')
    expected_totals = {'primary_candidates': 24, 'executed': 22, 'duplicates_skipped': 2,
                       'passed_comparisons': 2816, 'failed_comparisons': 0}
    if summary.get('totals') != expected_totals:
        raise ValueError('Phase 2F summary totals changed')
    if len(summary.get('tasks', [])) != 8:
        raise ValueError('Expected eight task results')
    if cohort.get('record_type') != 'PHASE2F_PRIMARY_ACQUISITION_COHORT_V1':
        raise ValueError('Unexpected cohort record type')
    if len(cohort.get('primary_cohort', [])) != 24 or len(cohort.get('excluded_extra_attempts', [])) != 1:
        raise ValueError('Unexpected primary/excluded cohort size')
    if set(t['task_id'] for t in summary['tasks']) != set(TASKS):
        raise ValueError('Unexpected development task IDs')
    files = cohort.get('artifacts_sha256', {})
    if len(files) != 147:
        raise ValueError('Expected 147 frozen acquisition artifacts')
    for rel, sha in files.items():
        checked_read(root, rel, sha)
    records = summary.get('evaluation_evidence_sha256', {})
    if len(records) != 16 or sum(k.endswith('_run_intent.json') for k in records) != 8:
        raise ValueError('Expected eight reports and eight run intents')
    for rel, sha in records.items():
        checked_read(root, rel, sha)
    if digest(checked_read(root, 'phase2f_primary_cohort_eval_v1.py')) != summary['runner_sha256']:
        raise ValueError('Evaluation runner hash mismatch')
    archived = Path.home() / 'ResearchEvidence/phase2f_evaluation_v1' / SUMMARY_REL
    if not archived.is_file() or archived.is_symlink() or digest(archived.read_bytes()) != SUMMARY_SHA:
        raise ValueError('Preserved Phase 2F evaluation summary is absent/mismatched')

    oracle = inspect_python_source(checked_read(root, ORACLE_REL),
        {'check_args', 'oracle_pair', 'exhaustively_selfcheck', 'random_case', 'make_cases', 'minpath_exhaustive'}, ORACLE_REL)
    mutants = inspect_python_source(checked_read(root, MUTANT_REL),
        {'mutant', 'main'}, MUTANT_REL)

    primary_by_task = {t: [] for t in TASKS}
    for item in cohort['primary_cohort']:
        task = item['task_id']
        if task not in primary_by_task or item['method'] not in METHODS:
            raise ValueError('Unexpected task/method in cohort')
        primary_by_task[task].append(item)

    task_records = []
    for task in TASKS:
        entries = primary_by_task[task]
        if len(entries) != 3 or {x['method'] for x in entries} != set(METHODS):
            raise ValueError(f'Unexpected candidate records for {task}')
        task_records.append({
            'task_id': task,
            **REVIEW[task],
            'frozen_primary_candidate_ids': {x['method']: x['candidate_id'] for x in entries},
            'frozen_source_sha256_by_method': {x['method']: x['source_sha256'] for x in entries},
            'frozen_source_duplicates': [x['method'] for x in entries if x['byte_duplicate_on_task']],
            'existing_synthetic_control': 'one handwritten mutant from phase2f_mutant_calibration_v1.py (calibration only)',
            'real_llm_defect_status': 'NOT_ESTABLISHED',
            'real_llm_defect_evidence': [],
            'oracle_review_status': 'PENDING_HUMAN_REVIEW',
            'oracle_approval_for_new_inputs': False,
            'proposed_inputs_authorized_for_execution': False,
        })
    return {
        'record_type': 'PHASE2G_ORACLE_AND_FAULT_REGISTRY_DRAFT_V1',
        'status': 'DRAFT_REVIEW_REQUIRED_NO_EXECUTION_AUTHORIZATION',
        'scope': 'researcher_self_attested_development_only',
        'phase2f_summary_sha256': SUMMARY_SHA,
        'phase2f_cohort_sha256': COHORT_SHA,
        'oracle_source_provenance': oracle,
        'existing_mutant_control_provenance': mutants,
        'tasks': task_records,
        'fault_benchmark_policy_proposal': {
            'primary_goal': 'Find verified real LLM program failures on development inputs',
            'real_vs_synthetic': 'Always report separately; never infer real bug detection from synthetic controls',
            'require_witness_for_each_fault': True,
            'witness_fields': ['task_id', 'program_source_sha256', 'input', 'trusted_expected_output',
                               'observed_output', 'oracle_evidence', 'failure_category', 'witness_reproduction_sha256'],
            'avoid_test_selection_bias': 'Predeclare task, mutant, seed and budget selection before search',
            'oracle_policy': 'Dual-oracle agreement is necessary but not sufficient; independently review task semantics and hard cases',
            'benchmark_scale': 'Eight tasks are engineering pilot; plan broader task-disjoint development benchmarking',
        },
        'proposed_next_actions': [
            'Review eight task specifications and constrained input domains',
            'Independently examine oracle agreement and metamorphic claims',
            'Design a separately versioned development-only counterexample search protocol',
            'Predeclare selection and budgets for natural faulty programs vs controlled mutants',
            'Authorize and implement guarded, cohort-scoped evaluation only after protocol review'
        ],
        'authorization': {
            'new_model_calls': False,
            'new_program_executions': False,
            'validation_or_heldout_access': False,
            'v3_changes': False,
            'phase2f_evidence_changes': False,
        },
    }


def checklist_text(registry: dict) -> str:
    lines = [
        '# Phase 2G: Oracle and fault benchmark review', '',
        '**Status:** DRAFT; development-only. No model calls or candidate executions authorized.', '',
        f'Frozen Phase 2F evaluation SHA-256: `{SUMMARY_SHA}`',
        f'Frozen primary-cohort SHA-256: `{COHORT_SHA}`',
        '',
        'Review each task specification against the original task text, not just oracle agreement.',
        'For each task, explicitly distinguish verified real LLM defects from hand-injected synthetic mutants.',
        'Do not mutate any Phase 2F files or inspect official validation/held-out inputs.', ''
    ]
    for task in registry['tasks']:
        lines.extend([f'## {task["task_id"]}: `{task["entry_point"]}`', '',
            f'Allowed Phase 2F development oracle domain: {task["domain_from_frozen_oracle"]}', '',
            'Potential oracle risks:'])
        lines.extend(f'- {risk}' for risk in task['review_risks'])
        lines.extend(['', 'Proposed failure categories:'])
        lines.extend(f'- {category}' for category in task['proposed_fault_families'])
        lines.extend(['', '- [ ] Original specification independently checked',
                      '- [ ] Two oracle implementations reviewed for shared assumptions',
                      '- [ ] Valid input domain and expected output semantics documented',
                      '- [ ] Controlled mutant is demonstrably non-equivalent on a reviewed witness',
                      '- [ ] At least one natural LLM defect sought and classified (not yet claimed)',
                      '- [ ] Any new metamorphic property reviewed before use', ''])
    lines.extend(['## Protocol review gate', '',
      '- [ ] Freeze search-test budgets before looking at new outcomes',
      '- [ ] Separate oracle development, search tuning, and final task-disjoint comparisons',
      '- [ ] Verify pinned sandbox and no network for any later untrusted code execution',
      '- [ ] Record costs, attempted failures, seeds and run intents even on crashes',
      '- [ ] Preserve V3 and all original 2F evidence unchanged',
      '- [ ] Require explicit protocol authorization before execution', ''])
    return '\n'.join(lines)


def create_exclusive(path: Path, data: bytes) -> None:
    # Do not follow preexisting destination symlinks or clobber old drafts.
    if path.exists() or path.is_symlink():
        raise FileExistsError(f'Output already exists: {path}')
    with path.open('xb') as f:
        f.write(data)
    if digest(path.read_bytes()) != digest(data):
        raise RuntimeError(f'Post-write integrity mismatch: {path}')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preflight', action='store_true', help='Read-only evidence and static-oracle checks')
    mode.add_argument('--create-draft', action='store_true', help='Create new draft registry and review checklist')
    args = parser.parse_args()
    root = Path.cwd().resolve()
    registry = validate_and_build(root)
    print('PHASE 2G PREPARATION PREFLIGHT: PASS')
    print('Verified acquisition evidence:', 147)
    print('Verified Phase 2F run intents/reports:', 16)
    print('Reviewed task entries prepared:', len(registry['tasks']))
    print('Oracle source SHA256:', registry['oracle_source_provenance']['sha256'])
    print('Synthetic mutant source SHA256:', registry['existing_mutant_control_provenance']['sha256'])
    if args.preflight:
        print('READ-ONLY: no files written, no imports of candidate code, no model calls.')
        return
    output = root / OUTPUT_REL
    checklist = root / CHECKLIST_REL
    if output.exists() or output.is_symlink() or checklist.exists() or checklist.is_symlink():
        raise FileExistsError('Draft output already exists; do not overwrite it')
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(registry, indent=2, sort_keys=True, ensure_ascii=False) + '\n').encode()
    markdown = checklist_text(registry).encode()
    create_exclusive(output, payload)
    create_exclusive(checklist, markdown)
    print('PHASE 2G DRAFT REGISTRY CREATED')
    print('Registry:', OUTPUT_REL)
    print('Registry SHA256:', digest(payload))
    print('Checklist:', CHECKLIST_REL)
    print('Checklist SHA256:', digest(markdown))
    print('DRAFT ONLY: no candidate execution or new data accessed.')


if __name__ == '__main__':
    main()
