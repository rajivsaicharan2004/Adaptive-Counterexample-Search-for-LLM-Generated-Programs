#!/usr/bin/env python3
"""Write-once Phase 2H-E2 timeout recovery, development-only.

Never retries the ambiguous Google Gemini POST. Preserves the original 100-slot
plan and authorization; closes PH2HE2-084 as response UNKNOWN, not API_ERROR.
Runs at most unreserved requests PH2HE2-085..100 after additional owner consent.
Does NOT run generated Python, call Docker, run oracles, or score correctness.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import phase2h_e2_unified_v1 as V1

ORIGINAL_RUNNER_SHA = '7915f7c682f90a7a32c69a98ebed54059941db4b6f27572fa6faab3f7ae99577'
GAP_ID = 'PH2HE2-084'
RECOVERY_NAME = 'recovery_authorization_v1_1.json'
SETTLEMENT_NAME = 'timeout_settlement_v1_1.json'
PHRASE = 'ACKNOWLEDGE PH2HE2-084 UNKNOWN SKIP WITHOUT RETRY CONTINUE 085-100'
SNAPSHOT_PATH = Path.home() / 'ResearchEvidence/phase2h_e2_recovered_acquisition_v1_1'


def context():
    V1.safe_read(V1.ROOT, 'phase2h_e2_unified_v1.py', ORIGINAL_RUNNER_SHA)
    plan, psha = V1.verify_plan()
    original_auth_sha = V1.authorization(psha)
    if len(plan['attempts']) != 100 or plan['attempts'][83]['attempt_id'] != GAP_ID:
        raise ValueError('Original frozen attempt ordering changed')
    return plan, psha, original_auth_sha


def _read_json(rel: str) -> tuple[dict, bytes]:
    raw = V1.safe_read(V1.WORK, rel)
    val = json.loads(raw)
    if not isinstance(val, dict):
        raise ValueError('JSON record is not an object: ' + rel)
    return val, raw


def _auth_record(psha: str, old_auth: str, reservation_sha: str) -> dict:
    return {'record_type': 'PHASE2H_E2_TIMEOUT_RECOVERY_AUTH_V1_1',
            'plan_sha256': psha, 'original_authorization_sha256': old_auth,
            'original_runner_sha256': ORIGINAL_RUNNER_SHA,
            'ambiguous_reservation_id': GAP_ID,
            'ambiguous_reservation_sha256': reservation_sha,
            'acknowledgement_phrase': PHRASE,
            'max_remaining_acquisition_calls': 16,
            'no_retry_of_ambiguous_post': True,
            'outcome_of_ambiguous_post': 'UNKNOWN',
            'billing_of_ambiguous_post': 'UNKNOWN',
            'semantic_testing_authorized': False, 'scored_search_authorized': False}


def _settlement_record(psha: str, old_auth: str, reservation_sha: str,
                       recovery_auth_sha: str) -> dict:
    return {'record_type': 'PHASE2H_E2_TIMEOUT_SETTLEMENT_V1_1',
            'plan_sha256': psha, 'attempt_id': GAP_ID,
            'original_authorization_sha256': old_auth,
            'reservation_sha256': reservation_sha,
            'recovery_authorization_sha256': recovery_auth_sha,
            'status': 'INDETERMINATE_TRANSPORT_TIMEOUT',
            'http_status': None, 'response_observed': False,
            'response_sha256': None, 'candidate_source_observed': False,
            'generation_may_have_occurred': True,
            'billing_may_have_occurred': True,
            'retry_performed': False, 'slot_counts_toward_original_100': True,
            'not_a_program_fault': True}


def ledger(*, permit_pending=True):
    plan, psha, auth_sha = context()
    parent = V1.WORK/'attempts'
    if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
        raise ValueError('Unsafe attempt parent')
    if not parent.exists():
        return plan, psha, auth_sha, [], None
    expected_ids = {x['attempt_id'] for x in plan['attempts']}
    observed_ids = {x.name for x in parent.iterdir()}
    if observed_ids - expected_ids:
        raise ValueError('Unrecognized attempt directory')
    history, missing = [], False
    pending = None
    prev_hash = psha
    for item in plan['attempts']:
        ident = item['attempt_id']
        base = parent/ident
        if not base.exists():
            missing = True
            continue
        if missing:
            raise ValueError('Gap in reservation sequence: ' + ident)
        if base.is_symlink() or not base.is_dir():
            raise ValueError('Unsafe attempt folder: ' + ident)
        names = {p.name for p in base.iterdir()}
        if any(p.is_symlink() or not p.is_file() for p in base.iterdir()):
            raise ValueError('Unexpected or symlinked attempt object: ' + ident)
        expected_names = {'reservation.json', 'result.json', 'response.raw.json',
                          'source.raw.txt', SETTLEMENT_NAME}
        if names - expected_names:
            raise ValueError('Unexpected attempt file: ' + ident)
        reservation, reservation_raw = _read_json(f'attempts/{ident}/reservation.json')
        prompt = V1.safe_read(V1.WORK, item['prompt_relative_path'], item['prompt_sha256']).decode()
        req_hash = V1.sha(V1.canonical(V1.request_body(prompt, item)))
        if (reservation.get('record_type') != 'PHASE2H_E2_GEMINI_RESERVATION_V1' or
            reservation.get('attempt_id') != ident or
            reservation.get('request_sha256') != req_hash or
            reservation.get('plan_sha256') != psha or
            reservation.get('authorization_sha256') != auth_sha or
            reservation.get('previous_result_sha256') != prev_hash or
            reservation.get('no_retry_if_interrupted') is not True):
            raise ValueError('Reservation chain/content mismatch: ' + ident)
        if 'result.json' not in names:
            if ident == GAP_ID and names == {'reservation.json', SETTLEMENT_NAME}:
                rec, rr = _read_json(RECOVERY_NAME)
                want_rec = _auth_record(psha, auth_sha, V1.sha(reservation_raw))
                if rec != want_rec or rr != V1.canonical(want_rec):
                    raise ValueError('Recovery owner consent invalid')
                st, sr = _read_json(f'attempts/{ident}/{SETTLEMENT_NAME}')
                want_st = _settlement_record(psha, auth_sha, V1.sha(reservation_raw), V1.sha(rr))
                if st != want_st or sr != V1.canonical(want_st):
                    raise ValueError('Timeout settlement invalid')
                prev_hash = V1.sha(sr)
                history.append({'attempt_id': ident, 'dataset': item['dataset'],
                                'status': 'INDETERMINATE_TRANSPORT_TIMEOUT',
                                'result_sha256': prev_hash, 'static_intake': None})
                continue
            if not permit_pending:
                raise ValueError('AMBIGUOUS RESERVATION: do not retry ' + ident)
            if names != {'reservation.json'}:
                raise ValueError('Incomplete response/result: stop; not a clean timeout reservation')
            pending = ident
            if len(observed_ids) != len(history) + 1:
                raise ValueError('Later reservations after unknown outcome')
            break
        if SETTLEMENT_NAME in names:
            raise ValueError('Result and timeout settlement both present: ' + ident)
        if 'response.raw.json' not in names:
            raise ValueError('Result missing raw response: ' + ident)
        raw = V1.safe_read(V1.WORK, f'attempts/{ident}/response.raw.json', limit=V1.MAX_RESPONSE_BYTES+1)
        result, rr = _read_json(f'attempts/{ident}/result.json')
        kind, source, fields = V1.parse_response(result.get('http_status'), raw)
        if (result.get('record_type') != 'PHASE2H_E2_GEMINI_RESULT_V1' or
            result.get('plan_sha256') != psha or result.get('attempt_id') != ident or
            result.get('task_id') != item['task_id'] or result.get('dataset') != item['dataset'] or
            result.get('status') != kind or result.get('raw_response_sha256') != V1.sha(raw) or
            result.get('response_fields') != fields or result.get('no_retries') is not True or
            result.get('no_semantic_testing_performed') is not True):
            raise ValueError('Result/response tamper: ' + ident)
        if source is not None:
            saved = V1.safe_read(V1.WORK, f'attempts/{ident}/source.raw.txt', limit=260000)
            task = next(t for t in plan['selected_tasks'] if t['task_id'] == item['task_id'] and
                        t['dataset'] == item['dataset'])
            if (saved != source or result.get('source_sha256') != V1.sha(source) or
                    result.get('static_intake') != V1.static_source(source, item['dataset'], task['entry_point'])):
                raise ValueError('Source/static analysis differs from response: ' + ident)
        elif ('source.raw.txt' in names or result.get('source_sha256') is not None or
              result.get('static_intake') is not None):
            raise ValueError('Unexpected source for non-received response: ' + ident)
        prev_hash = V1.sha(rr)
        result['result_sha256'] = prev_hash
        history.append(result)
    return plan, psha, auth_sha, history, pending


def inspect():
    plan, psha, auth, history, pending = ledger()
    counts = dict(Counter(r['status'] for r in history))
    static = dict(Counter((r.get('static_intake') or {}).get('static_category')
                          for r in history if r.get('static_intake')))
    print('PHASE 2H-E2 v1.1 RECOVERY AUDIT:', 'BLOCKED' if pending else 'PASS')
    print('Plan SHA256:', psha, '| Original authorization SHA256:', auth)
    print('Verified settled slots:', len(history), '/ 100', '| Outstanding ambiguous:', pending or 'NONE')
    print('Status:', json.dumps(counts, sort_keys=True))
    print('Static intake:', json.dumps(static, sort_keys=True))
    print('Never infer a model program or API charge from a timeout. No semantic tests performed.')
    return history, pending


def acknowledge():
    plan, psha, old_auth, history, pending = ledger()
    if pending != GAP_ID or len(history) != 83:
        raise ValueError('Expected exactly 83 settled slots and unresolved PH2HE2-084')
    where = V1.WORK/'attempts'/GAP_ID
    rraw = V1.safe_read(V1.WORK, f'attempts/{GAP_ID}/reservation.json')
    if (V1.WORK/RECOVERY_NAME).exists() or (where/SETTLEMENT_NAME).exists():
        raise ValueError('Recovery already created; no overwrite')
    print('RECOVERY CONSENT REQUIRED: one UNKNOWN Gemini POST (slot 084).')
    print('It may have been processed/billed. Slot 084 will NOT be retried.')
    print('Only 085..100 may be sent (at most 16 new requests, within original 100-slot authorization).')
    print('Original plan SHA256:', psha)
    print('Type exactly:', PHRASE)
    try:
        with open('/dev/tty', encoding='utf8') as f:
            entered = f.readline().strip()
    except OSError as exc:
        raise ValueError('Interactive owner consent via terminal required') from exc
    if entered != PHRASE:
        raise ValueError('Recovery authorization declined')
    raw_auth = V1.canonical(_auth_record(psha, old_auth, V1.sha(rraw)))
    V1.write_once(V1.WORK/RECOVERY_NAME, raw_auth)
    settlement = _settlement_record(psha, old_auth, V1.sha(rraw), V1.sha(raw_auth))
    V1.write_once(where/SETTLEMENT_NAME, V1.canonical(settlement))
    updated = ledger(permit_pending=False)[3]
    if len(updated) != 84 or updated[-1]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Recovery closure failed integrity check')
    print('PHASE 2H-E2 v1.1 RECOVERY AUTHORIZATION: VERIFIED')
    print('Recovery authorization SHA256:', V1.sha(raw_auth))
    print('Timeout settlement SHA256:', V1.sha(V1.canonical(settlement)))
    print('Slot 084: UNKNOWN and skipped; no Gemini request made during recovery consent.')


def acquire_one(*, transport=None, secret=None):
    plan, psha, auth, history, pending = ledger(permit_pending=False)
    if len(history) < 84 or history[83]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Owner recovery acknowledgment/settlement required')
    if len(history) >= 100:
        raise ValueError('All 100 original acquisition slots closed')
    item = plan['attempts'][len(history)]
    if int(item['attempt_id'].split('-')[-1]) < 85:
        raise ValueError('Must never retry original slots')
    if secret is None:
        secret = V1.api_key()
    payload = V1.request_body(V1.safe_read(V1.WORK, item['prompt_relative_path'],
                                          item['prompt_sha256']).decode(), item)
    if transport is None:
        transport = V1.transport
    where = V1.WORK/'attempts'/item['attempt_id']
    V1.new_dir(where)
    reservation = {'record_type': 'PHASE2H_E2_GEMINI_RESERVATION_V1',
                   'attempt_id': item['attempt_id'], 'plan_sha256': psha,
                   'authorization_sha256': auth,
                   'request_sha256': V1.sha(V1.canonical(payload)),
                   'previous_result_sha256': history[-1]['result_sha256'],
                   'reserved_at_utc': V1.utc(), 'no_retry_if_interrupted': True}
    V1.write_once(where/'reservation.json', V1.canonical(reservation))
    # From here, any timeout or interruption is terminally ambiguous; no retry.
    status, raw = transport(payload, secret)
    if type(status) is not int or not isinstance(raw, bytes):
        raise ValueError('Bad transport result; reservation preserved as ambiguous')
    raw = raw[:V1.MAX_RESPONSE_BYTES+1]
    V1.write_once(where/'response.raw.json', raw)
    kind, source, fields = V1.parse_response(status, raw)
    if source is not None:
        V1.write_once(where/'source.raw.txt', source)
    task = next(x for x in plan['selected_tasks'] if x['dataset'] == item['dataset'] and
                x['task_id'] == item['task_id'])
    result = {'record_type': 'PHASE2H_E2_GEMINI_RESULT_V1', 'plan_sha256': psha,
              'attempt_id': item['attempt_id'], 'dataset': item['dataset'],
              'task_id': item['task_id'], 'status': kind, 'http_status': status,
              'raw_response_sha256': V1.sha(raw),
              'source_sha256': V1.sha(source) if source else None,
              'response_fields': fields,
              'static_intake': V1.static_source(source, item['dataset'], task['entry_point']) if source else None,
              'no_semantic_testing_performed': True, 'no_retries': True}
    V1.write_once(where/'result.json', V1.canonical(result))
    print('PHASE 2H-E2 v1.1 GEMINI ATTEMPT RECORDED:', item['attempt_id'], kind)
    print('Static intake:', (result['static_intake'] or {}).get('static_category', 'NO_SOURCE'))
    print('No candidate execution, oracle, Docker or scored search.')
    return result


def resume_all():
    plan, psha, auth, history, pending = ledger(permit_pending=False)
    if len(history) < 84 or history[83]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Unknown slot 084 must be settled first')
    secret = V1.api_key()
    while len(history) < 100:
        result = acquire_one(transport=V1.transport, secret=secret)
        plan, psha, auth, history, pending = ledger(permit_pending=False)
        if result['status'] != 'RECEIVED':
            print('STOP: non-received result. Preserve evidence; no automatic retries.')
            break
    print('PHASE 2H-E2 v1.1 ACQUISITION: STOPPED OR COMPLETED')
    inspect()


def snapshot_results():
    plan, psha, auth, history, pending = ledger(permit_pending=False)
    if pending or len(history) != 100 or history[83]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Snapshot requires all 100 original slots to be accounted for')
    inventory = {
        'phase2h_e2_unified_v1.py': V1.safe_read(V1.ROOT, 'phase2h_e2_unified_v1.py', ORIGINAL_RUNNER_SHA),
        'phase2h_e2_recovery_v1_1.py': V1.safe_read(V1.ROOT, 'phase2h_e2_recovery_v1_1.py'),
        'results/phase2h/e2_unified_v1/plan_v1.json': V1.safe_read(V1.WORK, 'plan_v1.json'),
        'results/phase2h/e2_unified_v1/acquisition_authorization_v1.json': V1.safe_read(V1.WORK, 'acquisition_authorization_v1.json'),
        f'results/phase2h/e2_unified_v1/{RECOVERY_NAME}': V1.safe_read(V1.WORK, RECOVERY_NAME)
    }
    for item in plan['selected_tasks']:
        rel = 'results/phase2h/e2_unified_v1/' + item['prompt_relative_path']
        inventory[rel] = V1.safe_read(V1.ROOT, rel, item['prompt_sha256'])
    for entry in history:
        ident = entry['attempt_id']
        prefix = 'results/phase2h/e2_unified_v1/attempts/' + ident + '/'
        inventory[prefix+'reservation.json'] = V1.safe_read(V1.ROOT, prefix+'reservation.json')
        if ident == GAP_ID:
            inventory[prefix+SETTLEMENT_NAME] = V1.safe_read(V1.ROOT, prefix+SETTLEMENT_NAME)
            continue
        for name in ('result.json','response.raw.json'):
            inventory[prefix+name] = V1.safe_read(V1.ROOT, prefix+name)
        if entry['status'] == 'RECEIVED':
            inventory[prefix+'source.raw.txt'] = V1.safe_read(V1.ROOT, prefix+'source.raw.txt')
    V1.snapshot(SNAPSHOT_PATH, 'PHASE2H_E2_RECOVERED_ACQUISITION_SNAPSHOT_V1_1', psha, inventory)
    print('PHASE 2H-E2 v1.1 RECOVERED ACQUISITION SNAPSHOT: VERIFIED')
    print('One unknown Gemini request preserved, no semantic testing performed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    for choice in ('inspect', 'acknowledge-timeout', 'resume-next', 'resume-all', 'snapshot-results'):
        selection.add_argument('--'+choice, action='store_true')
    a = parser.parse_args()
    if a.inspect:
        inspect()
    elif getattr(a, 'acknowledge_timeout'):
        acknowledge()
    elif getattr(a, 'resume_next'):
        acquire_one()
    elif getattr(a, 'resume_all'):
        resume_all()
    else:
        snapshot_results()


if __name__ == '__main__':
    main()
