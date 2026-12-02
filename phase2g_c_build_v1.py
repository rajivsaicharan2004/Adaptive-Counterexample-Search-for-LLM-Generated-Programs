#!/usr/bin/env python3
"""Phase 2G-C: one-shot, development-only benchmark design (no executions)."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'results' / 'phase2g'
SNAP = Path.home() / 'ResearchEvidence'
EXPECTED = {
 'phase2f_oracles_v1.py': '40eb9647e85d514442868de8fcf9da5c5a96e9b56d78aeb652a424fad07b7833',
 'phase2f_mutant_calibration_v1.py': 'd49946a684616e1ed7208fac37a1de3876e6991abaf5aaf634a1a9a51bc5cd70',
 'results/phase2g/phase2g_oracle_fault_registry_draft_v1.json': 'ed06b009d6d294d76fb4d268ade36b785fe6fedb65ccc04fa2dfb9c8114303a3',
 'results/phase2g/phase2g_mutant_witness_review_draft_v1.json': '269d7e3a9641806ef9cd43b44e777eccb8643187ffcc6d6aa3a734505e12ec3a',
 'results/phase2g/phase2g_witness_validation_protocol_draft_v1.json': 'fda98b3f46d7b18dbdd267635ce3c4be59afebb5c47c008add3ae304aafa1768',
 'results/phase2g/phase2g_witness_validation_authorization_v1.json': '034f24276c3974970a97948f697e5545430a3ad8a0ccfa1a1f2a4b1f7cff2809',
 'results/phase2g/phase2g_witness_validation_v1_report.json': 'ef1087d5563cf63e89cee8c802f341ae25ad5ac60abef6d066fb31b1d8586276',
 'results/phase2f/phase2f_evaluation_summary_v1.json': 'ee2bc22bfd7c660930c2913feec92a28722f1a18535d15d684ef0f100734f460',
 'results/phase2f/primary_acquisition_cohort_manifest_v1.json': '7ee24e3e21158355aa96d0ea9c9162a81fd6502af9cbe86451862ee5ed9e93cb',
}
CALIBRATION_SNAPSHOT_SHA = '0014e5b820bca210bc42d448c019262a97d9fd7eacbe3cff4e8672a2e18d2183'
STATUS = 'DRAFT_DESIGN_ONLY_NOT_EXECUTION_AUTHORIZED'
TASKS = {
 'HumanEval/129': {'entrypoint':'minPath', 'domain':'permutation square grid N=2..4, k=1..8', 'edges':['k=1','k>N*N','revisits','corners']},
 'HumanEval/69': {'entrypoint':'search', 'domain':'positive integer list length 1..60, values 1..100', 'edges':['no qualifying value','several qualifying values','duplicate counts']},
 'HumanEval/112': {'entrypoint':'reverse_delete', 'domain':'two ASCII strings each length 0..80', 'edges':['delete all','empty','palindrome after deletion','case']},
 'HumanEval/90': {'entrypoint':'next_smallest', 'domain':'list length 0..80, integers -100..100', 'edges':['empty','all equal','duplicate minima','negative']},
 'HumanEval/111': {'entrypoint':'histogram', 'domain':'empty or 1..80 lowercase single-character tokens joined by one space', 'edges':['empty','ties','unique max','many repetitions']},
 'HumanEval/74': {'entrypoint':'total_match', 'domain':'two lists length 0..20; ASCII string length 0..40', 'edges':['equal summed lengths','empty lists','different list sizes']},
 'HumanEval/148': {'entrypoint':'bf', 'domain':'two planet/invalid-name strings length <=30', 'edges':['reversed order','same planet','adjacent','invalid']},
 'HumanEval/150': {'entrypoint':'x_or_y', 'domain':'n int 0..10000, x/y int -1000..1000; no bool', 'edges':['zero/one','prime/composite','square','x=y']},
}
BASELINES = ['uniform_domain_random','specification_boundary','type_aware_input_mutation','coverage_guided']
SEEDS = [202701,202702,202703,202704,202705]
BUDGET = 128

def sha(data): return hashlib.sha256(data).hexdigest()
def as_json(value): return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True)+'\n').encode()
def read(path):
    if not path.is_file() or path.is_symlink(): raise RuntimeError(f'Missing or symlinked file: {path}')
    return path.read_bytes()

def check_sources():
    for relative, digest in EXPECTED.items():
        if sha(read(ROOT / relative)) != digest: raise RuntimeError(f'FROZEN SOURCE MISMATCH: {relative}')
    report = json.loads(read(ROOT / 'results/phase2g/phase2g_witness_validation_v1_report.json'))
    assert report['status'] == 'PASS' and report['witnesses_verified'] == 8
    assert len(report['outcomes']) == 8 and all(o['pass'] for o in report['outcomes'])
    assert (OUT / 'phase2g_witness_validation_v1_run_intent.json').is_file()
    cal = SNAP / 'phase2g_witness_validation_v1' / 'SNAPSHOT_MANIFEST.json'
    assert sha(read(cal)) == CALIBRATION_SNAPSHOT_SHA
    info = json.loads(read(cal))
    assert len(info['files_sha256']) == 12 and info['witnesses_verified'] == 8
    for name, digest in info['files_sha256'].items():
        rel = Path(name)
        assert not rel.is_absolute() and '..' not in rel.parts
        assert sha(read(cal.parent / rel)) == digest
    witnesses = json.loads(read(ROOT / 'results/phase2g/phase2g_mutant_witness_review_draft_v1.json'))
    assert sorted(w['task_id'] for w in witnesses['witnesses']) == sorted(TASKS)


def plan():
    design = {
      'record_type':'PHASE2G_C_BENCHMARK_DESIGN_DRAFT_V1', 'status':STATUS,
      'objective':'Compare cost-aware counterexample discovery on prospectively acquired faulty programs.',
      'tasks':TASKS, 'tasks_count':8, 'scope':'development_only',
      'population':{'calibration_mutants':8,'calibration_scored':False,'scored_faults_current':0,
        'development_target_proposal':40,'target_minimum_per_task':5,
        'recruitment_sources':['new_model_generated_candidates','new_noncalibration_mutations'],
        'deduplication':['exact_source_hash','AST_normalized_hash','behavior_signature'],
        'predeclare_recruitment_before_observing_method_performance':True,
        'retain_nonfaulty_candidates_for_selection_bias_analysis':True},
      'sampling':{'methods':BASELINES,'paired_seeds':SEEDS,'per_fault_method_seed_candidate_calls':BUDGET,
        'validity_gate':'Registered check_args before candidate evaluation',
        'random':'Document exact task-specific sampling distributions',
        'boundary':'Derive from task grammar, never preload eight known witness inputs',
        'mutation':'Start from valid in-scope inputs; log/reject invalid mutations',
        'coverage':'Instrument only inside a separately approved guarded sandbox; log overhead',
        'stop_on_first_verified_failure':True},
      'oracle_and_failure_policy':{
        'oracle_requirement':'two oracle implementations agree on value AND type',
        'disagreement':'quarantine trial, never label candidate faulty',
        'mismatch':'valid input plus oracle agreement and candidate result mismatch',
        'exceptions_and_timeouts':'classify separately, not automatically as semantic bugs',
        'known_witnesses':'excluded as scored samples and initial seeds'},
      'metrics':{'primary':'per-fault detection probability by 128 candidate calls',
        'secondary':['calls_to_first_failure (right-censored)','wall_seconds_to_first_failure',
          'valid_input_fraction','oracle_calls','instrumentation_overhead','anytime detection curves'],
        'analysis':'paired by faulty program and seed; cluster uncertainty by task when adequate tasks; report small-sample limits'},
      'study_separation':{'calibration_only':'eight known handwritten mutants and eight disclosed witnesses',
        'development':'same eight tasks, exploratory; no blind generalization',
        'future_blind':'new task-disjoint programs after distinct freeze/approval; no current access',
        'validation_and_heldout_access':False,'phase2f_rerun':False,'v3_policy_change':False},
      'open_review_items':['confirm exact registered check_args domains (especially ASCII and planet invalid names)',
        'specify generator distributions and coverage cost accounting',
        'recruit and validate prospective fault programs with separately authorized protocol',
        'freeze cohort, seeds, code hashes and stopping rules before scored execution',
        'secure additional task-disjoint tasks for blind evaluation'],
      'execution_authorized':False,'model_calls_authorized':False,'candidate_calls_authorized':False,
      'pinned_evidence_sha256':EXPECTED,'calibration_snapshot_manifest_sha256':CALIBRATION_SNAPSHOT_SHA,
    }
    cohort = {'record_type':'PHASE2G_C_FAULT_COHORT_DRAFT_V1','status':STATUS,
      'calibration_only_tasks':sorted(TASKS),'known_calibration_mutants':8,
      'scored_development_faults':[],'scored_blind_faults':[],
      'required_fault_metadata':['fault_id','task_id','origin','code_sha256','provenance','fault_family',
        'independent_reviewer_status','verification_reference','duplicate_cluster','leakage_assessment'],
      'recruitment_authorized':False}
    budget = {'record_type':'PHASE2G_C_BUDGET_DRAFT_V1','status':STATUS,
      'baselines':BASELINES,'seeds':SEEDS,'per_fault_method_seed_calls':BUDGET,
      'candidate_calls_per_fault_all_methods':BUDGET*len(BASELINES)*len(SEEDS),
      'hypothetical_faults':40,
      'hypothetical_total_candidate_calls':40*BUDGET*len(BASELINES)*len(SEEDS),
      'safety':'Planning estimates ONLY, not execution authorization',
      'cost_items':['candidate calls','oracle calls','invalid input proposals','elapsed time','CPU','coverage overhead'],
      'sandbox':'Pinned Docker, no network, readonly, no project mount, explicit new review and authorization'}
    markdown = '\n'.join([
      '# Phase 2G-C: search benchmark design — DRAFT', '',
      '**Status: DESIGN ONLY; no new execution authorized.**', '',
      '## Methods', *['- '+s for s in BASELINES], '',
      '## Prospective study',
      '- Recruit fresh faulty programs before measuring baseline outcomes; target >=40 across eight development tasks is a proposal.',
      '- All eight verified Phase 2F synthetic mutants and their known witnesses are calibration-only, **not scored**.',
      '- Current scored-fault cohort: **0 programs**. Existing Phase 2F model candidates had no detected faults on the frozen tests.',
      f'- Five paired seeds, {BUDGET} candidate calls per fault / method / seed. Budget for 40 faults: 102,400 calls **not authorized**.',
      '- Compare verified detection rates at equal candidate calls, then wall clock, valid-input fraction and search overhead.',
      '- Both oracles must agree on return value and type. Quarantine disagreements; classify timeouts separately.', '',
      '## Scope and leakage',
      '- No known witness arguments as scored samples or search seeds.',
      '- Development-only results cannot establish task-disjoint generalization.',
      '- Additional tasks, locked access separation, and a new authorization are required for blind evaluation.',
      '- No access to validation / heldout; no Docker, candidate or model executions; V3 unchanged.', '',
      '## Items required before Phase 2G-D freeze',
      *['- [ ] '+item for item in design['open_review_items']], '',
    ]).encode()
    return {'design':as_json(design),'cohort':as_json(cohort),'budget':as_json(budget),'review':markdown}

FILES = {
 'design':'phase2g_c_benchmark_design_draft_v1.json',
 'cohort':'phase2g_c_fault_cohort_draft_v1.json',
 'budget':'phase2g_c_budget_draft_v1.json',
 'review':'phase2g_c_review_checklist_draft_v1.md',
 'manifest':'phase2g_c_design_manifest_v1.json',
}
KIT = ['phase2g_c_build_v1.py', 'test_phase2g_c_build_v1.py', 'README_PHASE2G_C.md']

def build():
    check_sources()
    if not OUT.is_dir() or OUT.is_symlink(): raise RuntimeError('Phase 2G directory missing or symlinked')
    for name in FILES.values():
        if (OUT / name).exists() or (OUT / name).is_symlink():
            raise RuntimeError(f'EXISTING OUTPUT: {name}; do not overwrite or rerun')
    for name in KIT: read(ROOT / name)
    docs = plan()
    generated = {}
    for role, payload in docs.items():
        target = OUT / FILES[role]
        with target.open('xb') as f: f.write(payload)
        generated[FILES[role]] = sha(read(target))
    record = {
      'record_type':'PHASE2G_C_DESIGN_MANIFEST_V1', 'status':STATUS,
      'sources_sha256':EXPECTED,
      'calibration_snapshot_sha256':CALIBRATION_SNAPSHOT_SHA,
      'design_artifacts_sha256':generated,
      'kit_sha256':{name:sha(read(ROOT / name)) for name in KIT},
      'no_execution_or_blind_data_access':True,
    }
    data = as_json(record)
    with (OUT / FILES['manifest']).open('xb') as f: f.write(data)
    print('PHASE 2G-C DESIGN: CREATED')
    for name, hashval in generated.items(): print('SHA256', hashval, name)
    print('DESIGN MANIFEST SHA256:', sha(data))
    print('STATUS:',STATUS)


def verify():
    check_sources()
    manifest_raw = read(OUT / FILES['manifest'])
    record = json.loads(manifest_raw)
    assert record['record_type'] == 'PHASE2G_C_DESIGN_MANIFEST_V1'
    assert record['status'] == STATUS and record['sources_sha256'] == EXPECTED
    assert record['calibration_snapshot_sha256'] == CALIBRATION_SNAPSHOT_SHA
    assert set(record['design_artifacts_sha256']) == {FILES[x] for x in ('design','cohort','budget','review')}
    for name, digest in record['design_artifacts_sha256'].items():
        assert name in FILES.values() and sha(read(OUT / name)) == digest
    for name, digest in record['kit_sha256'].items():
        assert name in KIT and sha(read(ROOT / name)) == digest
    assert set(record['kit_sha256']) == set(KIT)
    design = json.loads(read(OUT / FILES['design']))
    cohort = json.loads(read(OUT / FILES['cohort']))
    budget = json.loads(read(OUT / FILES['budget']))
    assert design['status'] == cohort['status'] == budget['status'] == STATUS
    assert design['execution_authorized'] is False and design['study_separation']['validation_and_heldout_access'] is False
    assert cohort['scored_development_faults'] == cohort['scored_blind_faults'] == []
    assert budget['hypothetical_total_candidate_calls'] == 102400
    print('PHASE 2G-C DESIGN VERIFICATION: PASS')
    print('Development tasks:',len(design['tasks']))
    print('Proposed baseline methods:',len(budget['baselines']))
    print('Scored fault programs:',len(cohort['scored_development_faults']))
    print('DESIGN MANIFEST SHA256:',sha(manifest_raw))
    print('No model, Docker, candidate or validation/heldout access.')
    return record


def snapshot():
    verify()
    target = SNAP / 'phase2g_c_benchmark_design_v1'
    if SNAP.is_symlink() or not SNAP.is_dir(): raise RuntimeError('Evidence directory missing/symlinked')
    if target.exists() or target.is_symlink(): raise RuntimeError('Snapshot exists: do not overwrite')
    items = {name:read(ROOT/name) for name in KIT}
    items.update({'results/phase2g/'+name:read(OUT/name) for name in FILES.values()})
    target.mkdir(mode=0o700)
    for relative, contents in items.items():
        dest = target / relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('xb') as f: f.write(contents)
        assert sha(read(dest)) == sha(contents)
    manifest = as_json({'record_type':'PHASE2G_C_DESIGN_SNAPSHOT_V1',
        'status':STATUS,'files_sha256':{name:sha(data) for name,data in items.items()},
        'calibration_snapshot_sha256':CALIBRATION_SNAPSHOT_SHA})
    with (target/'SNAPSHOT_MANIFEST.json').open('xb') as f: f.write(manifest)
    print('PHASE 2G-C DESIGN SNAPSHOT: VERIFIED')
    print('Location:',target)
    print('Evidence files:',len(items))
    print('Snapshot manifest SHA256:',sha(manifest))


def main():
    import argparse
    arg = argparse.ArgumentParser(description=__doc__)
    ops = arg.add_mutually_exclusive_group(required=True)
    for name in ['preflight','create','verify','snapshot']:
        ops.add_argument('--'+name, action='store_true')
    args = arg.parse_args()
    if args.preflight:
        check_sources()
        print('PHASE 2G-C READ-ONLY PREFLIGHT: PASS')
        print('Frozen source hashes verified:',len(EXPECTED))
        print('Calibrated faults:',8)
        print('No files written, no candidate/LLM/Docker executions.')
    elif args.create: build()
    elif args.verify: verify()
    else: snapshot()

if __name__ == '__main__': main()
