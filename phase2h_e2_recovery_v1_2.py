#!/usr/bin/env python3
"""Phase 2H-E2 second-timeout recovery, development-only, write-once.

Preserves unknown outcomes for 084 and 096; NEVER retries either request.
Requires human consent to continue only slots 097-100. Does not execute
candidate Python, run Docker, make oracle labels or score faults.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import phase2h_e2_unified_v1 as V1
import phase2h_e2_recovery_v1_1 as R11

V1_SHA = '7915f7c682f90a7a32c69a98ebed54059941db4b6f27572fa6faab3f7ae99577'
R11_SHA = '18943576c2ef12d63cd40b324e975d81ca64106c22be6339d150b63d13d75384'
GAP1 = 'PH2HE2-084'
GAP2 = 'PH2HE2-096'
AUTH2_NAME = 'recovery_authorization_v1_2.json'
SETTLE2_NAME = 'timeout_settlement_v1_2.json'
PHRASE = 'ACKNOWLEDGE PH2HE2-096 UNKNOWN SKIP WITHOUT RETRY CONTINUE 097-100'
SNAPSHOT_PATH = Path.home() / 'ResearchEvidence/phase2h_e2_recovered_acquisition_v1_2'


def context():
    V1.safe_read(V1.ROOT, 'phase2h_e2_unified_v1.py', V1_SHA)
    V1.safe_read(V1.ROOT, 'phase2h_e2_recovery_v1_1.py', R11_SHA)
    plan, psha = V1.verify_plan()
    auth_sha = V1.authorization(psha)
    if len(plan['attempts']) != 100 or plan['attempts'][83]['attempt_id'] != GAP1 or plan['attempts'][95]['attempt_id'] != GAP2:
        raise ValueError('Original 100-slot plan or gap positions changed')
    return plan, psha, auth_sha


def _read(rel):
    raw = V1.safe_read(V1.WORK, rel)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('Expected JSON object: ' + rel)
    return value, raw


def auth2_record(psha, original_auth, reservation_sha, first_auth_sha, first_settlement_sha):
    return {
        'record_type': 'PHASE2H_E2_SECOND_TIMEOUT_RECOVERY_AUTH_V1_2',
        'plan_sha256': psha,
        'original_authorization_sha256': original_auth,
        'original_runner_sha256': V1_SHA,
        'first_recovery_runner_sha256': R11_SHA,
        'second_recovery_runner_sha256': V1.sha(V1.safe_read(V1.ROOT, 'phase2h_e2_recovery_v1_2.py')),
        'previous_recovery_authorization_sha256': first_auth_sha,
        'previous_timeout_settlement_sha256': first_settlement_sha,
        'ambiguous_reservation_id': GAP2,
        'ambiguous_reservation_sha256': reservation_sha,
        'acknowledgement_phrase': PHRASE,
        'max_remaining_acquisition_calls': 4,
        'no_retry_of_ambiguous_post': True,
        'outcome_of_ambiguous_post': 'UNKNOWN',
        'billing_of_ambiguous_post': 'UNKNOWN',
        'semantic_testing_authorized': False,
        'scored_search_authorized': False,
    }


def settlement2_record(psha, original_auth, reservation_sha, auth2_sha, first_settlement_sha):
    return {
        'record_type': 'PHASE2H_E2_SECOND_TIMEOUT_SETTLEMENT_V1_2',
        'plan_sha256': psha,
        'attempt_id': GAP2,
        'original_authorization_sha256': original_auth,
        'reservation_sha256': reservation_sha,
        'recovery_authorization_sha256': auth2_sha,
        'previous_timeout_settlement_sha256': first_settlement_sha,
        'status': 'INDETERMINATE_TRANSPORT_TIMEOUT',
        'http_status': None,
        'response_observed': False,
        'response_sha256': None,
        'candidate_source_observed': False,
        'generation_may_have_occurred': True,
        'billing_may_have_occurred': True,
        'retry_performed': False,
        'slot_counts_toward_original_100': True,
        'not_a_program_fault': True,
    }


def ledger(*, permit_pending=True):
    plan, psha, original_auth = context()
    parent = V1.WORK / 'attempts'
    if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
        raise ValueError('Unsafe attempt directory')
    if not parent.exists():
        return plan, psha, original_auth, [], None
    dirs = {p.name for p in parent.iterdir()}
    if dirs - {item['attempt_id'] for item in plan['attempts']}:
        raise ValueError('Unexpected attempt directory')
    history = []
    prev_hash = psha
    seen_missing = False
    pending = None
    for item in plan['attempts']:
        ident = item['attempt_id']
        base = parent / ident
        if not base.exists():
            seen_missing = True
            continue
        if seen_missing:
            raise ValueError('Gap in reservation sequence')
        if base.is_symlink() or not base.is_dir():
            raise ValueError('Unsafe attempt folder: ' + ident)
        objects = list(base.iterdir())
        if any(p.is_symlink() or not p.is_file() for p in objects):
            raise ValueError('Unsafe attempt object: ' + ident)
        names = {p.name for p in objects}
        allowed = {'reservation.json', 'result.json', 'response.raw.json', 'source.raw.txt'}
        if ident == GAP1:
            allowed.add(R11.SETTLEMENT_NAME)
        if ident == GAP2:
            allowed.add(SETTLE2_NAME)
        if names - allowed:
            raise ValueError('Unexpected attempt file: ' + ident)
        reservation, reservation_bytes = _read(f'attempts/{ident}/reservation.json')
        prompt = V1.safe_read(V1.WORK, item['prompt_relative_path'], item['prompt_sha256']).decode()
        request_hash = V1.sha(V1.canonical(V1.request_body(prompt, item)))
        if (reservation.get('record_type') != 'PHASE2H_E2_GEMINI_RESERVATION_V1' or
                reservation.get('attempt_id') != ident or reservation.get('request_sha256') != request_hash or
                reservation.get('plan_sha256') != psha or
                reservation.get('authorization_sha256') != original_auth or
                reservation.get('previous_result_sha256') != prev_hash or
                reservation.get('no_retry_if_interrupted') is not True):
            raise ValueError('Reservation chain/content mismatch: ' + ident)
        if 'result.json' not in names:
            if ident == GAP1 and names == {'reservation.json', R11.SETTLEMENT_NAME}:
                a1, a1_raw = _read(R11.RECOVERY_NAME)
                wanted = R11._auth_record(psha, original_auth, V1.sha(reservation_bytes))
                if a1 != wanted or a1_raw != V1.canonical(wanted):
                    raise ValueError('Original recovery consent invalid')
                st1, st1_raw = _read(f'attempts/{ident}/{R11.SETTLEMENT_NAME}')
                wanted_st = R11._settlement_record(psha, original_auth, V1.sha(reservation_bytes), V1.sha(a1_raw))
                if st1 != wanted_st or st1_raw != V1.canonical(wanted_st):
                    raise ValueError('Original timeout settlement invalid')
                prev_hash = V1.sha(st1_raw)
                history.append({'attempt_id': ident, 'dataset': item['dataset'],
                                'status': 'INDETERMINATE_TRANSPORT_TIMEOUT',
                                'result_sha256': prev_hash, 'static_intake': None})
                continue
            if ident == GAP2 and names == {'reservation.json', SETTLE2_NAME}:
                a1, a1_raw = _read(R11.RECOVERY_NAME)
                st1_raw = V1.safe_read(V1.WORK, f'attempts/{GAP1}/{R11.SETTLEMENT_NAME}')
                a2, a2_raw = _read(AUTH2_NAME)
                wanted = auth2_record(psha, original_auth, V1.sha(reservation_bytes), V1.sha(a1_raw), V1.sha(st1_raw))
                if a2 != wanted or a2_raw != V1.canonical(wanted):
                    raise ValueError('Second recovery consent invalid')
                st2, st2_raw = _read(f'attempts/{ident}/{SETTLE2_NAME}')
                wanted_st = settlement2_record(psha, original_auth, V1.sha(reservation_bytes), V1.sha(a2_raw), V1.sha(st1_raw))
                if st2 != wanted_st or st2_raw != V1.canonical(wanted_st):
                    raise ValueError('Second timeout settlement invalid')
                prev_hash = V1.sha(st2_raw)
                history.append({'attempt_id': ident, 'dataset': item['dataset'],
                                'status': 'INDETERMINATE_TRANSPORT_TIMEOUT',
                                'result_sha256': prev_hash, 'static_intake': None})
                continue
            if not permit_pending:
                raise ValueError('AMBIGUOUS RESERVATION: do NOT retry ' + ident)
            if names != {'reservation.json'}:
                raise ValueError('Incomplete response/result files; stop and preserve')
            pending = ident
            if len(dirs) != len(history) + 1:
                raise ValueError('Later reservations found after ambiguous response')
            break
        if (R11.SETTLEMENT_NAME in names or SETTLE2_NAME in names or 'response.raw.json' not in names):
            raise ValueError('Contradictory result/settlement or missing response: ' + ident)
        raw = V1.safe_read(V1.WORK, f'attempts/{ident}/response.raw.json', limit=V1.MAX_RESPONSE_BYTES+1)
        result, result_raw = _read(f'attempts/{ident}/result.json')
        kind, source, fields = V1.parse_response(result.get('http_status'), raw)
        if (result.get('record_type') != 'PHASE2H_E2_GEMINI_RESULT_V1' or
                result.get('plan_sha256') != psha or result.get('attempt_id') != ident or
                result.get('task_id') != item['task_id'] or result.get('dataset') != item['dataset'] or
                result.get('status') != kind or result.get('raw_response_sha256') != V1.sha(raw) or
                result.get('response_fields') != fields or result.get('no_retries') is not True or
                result.get('no_semantic_testing_performed') is not True):
            raise ValueError('Result/response mismatch: ' + ident)
        if source is not None:
            saved = V1.safe_read(V1.WORK, f'attempts/{ident}/source.raw.txt', limit=260000)
            task = next(t for t in plan['selected_tasks'] if t['task_id'] == item['task_id'] and t['dataset'] == item['dataset'])
            if (saved != source or result.get('source_sha256') != V1.sha(source) or
                    result.get('static_intake') != V1.static_source(source, item['dataset'], task['entry_point'])):
                raise ValueError('Source or static result mismatch: ' + ident)
        elif ('source.raw.txt' in names or result.get('source_sha256') is not None or
              result.get('static_intake') is not None):
            raise ValueError('Unexpected candidate source: ' + ident)
        prev_hash = V1.sha(result_raw)
        result['result_sha256'] = prev_hash
        history.append(result)
    return plan, psha, original_auth, history, pending


def inspect():
    plan, psha, auth, history, pending = ledger()
    status = dict(Counter(x['status'] for x in history))
    static = dict(Counter((x.get('static_intake') or {}).get('static_category') for x in history if x.get('static_intake')))
    print('PHASE 2H-E2 v1.2 RECOVERY AUDIT:', 'BLOCKED' if pending else 'PASS')
    print('Plan SHA256:', psha, '| Original authorization SHA256:', auth)
    print('Verified settled slots:', len(history), '/ 100', '| Outstanding ambiguous:', pending or 'NONE')
    print('Status:', json.dumps(status, sort_keys=True))
    print('Static intake:', json.dumps(static, sort_keys=True))
    print('Never infer generated code or API charges from timeouts; no semantic tests.')
    return history, pending


def acknowledge():
    plan, psha, auth, history, pending = ledger()
    if pending != GAP2 or len(history) != 95:
        raise ValueError('Expected 95 settled slots and ambiguous PH2HE2-096; no changes made')
    counts = Counter(x['status'] for x in history)
    if counts != Counter({'RECEIVED': 94, 'INDETERMINATE_TRANSPORT_TIMEOUT': 1}):
        raise ValueError('Unexpected existing acquisition history; stop for review')
    if (V1.WORK / AUTH2_NAME).exists() or (V1.WORK / 'attempts' / GAP2 / SETTLE2_NAME).exists():
        raise ValueError('Second recovery files already exist; no overwrite')
    reservation_bytes = V1.safe_read(V1.WORK, f'attempts/{GAP2}/reservation.json')
    first_auth = V1.safe_read(V1.WORK, R11.RECOVERY_NAME)
    first_settlement = V1.safe_read(V1.WORK, f'attempts/{GAP1}/{R11.SETTLEMENT_NAME}')
    print('SECOND RECOVERY CONSENT REQUIRED: unknown Gemini POST at slot 096.')
    print('Slot 084 already remains UNKNOWN; slot 096 will NOT be retried.')
    print('At most four new posts can follow (097..100); additional charges may apply.')
    print('Frozen plan SHA256:', psha)
    print('Type exactly:', PHRASE)
    try:
        with open('/dev/tty', encoding='utf8') as tty:
            entered = tty.readline().strip()
    except OSError as exc:
        raise ValueError('Interactive owner consent required') from exc
    if entered != PHRASE:
        raise ValueError('Second recovery authorization declined')
    auth_raw = V1.canonical(auth2_record(psha, auth, V1.sha(reservation_bytes), V1.sha(first_auth), V1.sha(first_settlement)))
    V1.write_once(V1.WORK / AUTH2_NAME, auth_raw)
    settle = settlement2_record(psha, auth, V1.sha(reservation_bytes), V1.sha(auth_raw), V1.sha(first_settlement))
    V1.write_once(V1.WORK / 'attempts' / GAP2 / SETTLE2_NAME, V1.canonical(settle))
    check = ledger(permit_pending=False)[3]
    if len(check) != 96 or check[95]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Second timeout settlement verification failed')
    print('PHASE 2H-E2 v1.2 SECOND RECOVERY AUTHORIZATION: VERIFIED')
    print('Second recovery authorization SHA256:', V1.sha(auth_raw))
    print('Second timeout settlement SHA256:', V1.sha(V1.canonical(settle)))
    print('Slots 084 and 096 preserved as UNKNOWN. No API call was made by consent step.')


def acquire_one(*, transport=None, secret=None):
    plan, psha, auth, history, pending = ledger(permit_pending=False)
    if len(history) < 96 or history[83]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT' or history[95]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Both human-approved timeout settlements required')
    if len(history) >= 100:
        raise ValueError('All 100 slots accounted for')
    item = plan['attempts'][len(history)]
    if int(item['attempt_id'].rsplit('-', 1)[1]) < 97:
        raise ValueError('Old acquisition slots cannot be retried')
    if secret is None:
        secret = V1.api_key()
    if transport is None:
        transport = V1.transport
    prompt = V1.safe_read(V1.WORK, item['prompt_relative_path'], item['prompt_sha256']).decode()
    payload = V1.request_body(prompt, item)
    where = V1.WORK / 'attempts' / item['attempt_id']
    V1.new_dir(where)
    reservation = {'record_type': 'PHASE2H_E2_GEMINI_RESERVATION_V1',
                   'attempt_id': item['attempt_id'], 'plan_sha256': psha,
                   'authorization_sha256': auth,
                   'request_sha256': V1.sha(V1.canonical(payload)),
                   'previous_result_sha256': history[-1]['result_sha256'],
                   'reserved_at_utc': V1.utc(), 'no_retry_if_interrupted': True}
    V1.write_once(where / 'reservation.json', V1.canonical(reservation))
    # At this point, a transport exception is ambiguous: never retry this slot.
    http_status, raw = transport(payload, secret)
    if type(http_status) is not int or not isinstance(raw, bytes):
        raise ValueError('Bad transport result; reservation must be preserved')
    raw = raw[:V1.MAX_RESPONSE_BYTES+1]
    V1.write_once(where / 'response.raw.json', raw)
    kind, source, fields = V1.parse_response(http_status, raw)
    if source is not None:
        V1.write_once(where / 'source.raw.txt', source)
    task = next(x for x in plan['selected_tasks'] if x['dataset'] == item['dataset'] and x['task_id'] == item['task_id'])
    result = {'record_type': 'PHASE2H_E2_GEMINI_RESULT_V1',
              'plan_sha256': psha, 'attempt_id': item['attempt_id'],
              'dataset': item['dataset'], 'task_id': item['task_id'],
              'status': kind, 'http_status': http_status,
              'raw_response_sha256': V1.sha(raw),
              'source_sha256': V1.sha(source) if source else None,
              'response_fields': fields,
              'static_intake': V1.static_source(source, item['dataset'], task['entry_point']) if source else None,
              'no_semantic_testing_performed': True, 'no_retries': True}
    V1.write_once(where / 'result.json', V1.canonical(result))
    print('PHASE 2H-E2 v1.2 GEMINI ATTEMPT RECORDED:', item['attempt_id'], kind)
    print('Static intake:', (result['static_intake'] or {}).get('static_category', 'NO_SOURCE'))
    print('No candidate/Docker/oracle execution or scored search.')
    return result


def resume_all():
    plan, psha, auth, history, pending = ledger(permit_pending=False)
    if len(history) < 96 or history[95]['status'] != 'INDETERMINATE_TRANSPORT_TIMEOUT':
        raise ValueError('Second timeout settlement required')
    secret = V1.api_key()
    while len(history) < 100:
        rec = acquire_one(transport=V1.transport, secret=secret)
        plan, psha, auth, history, pending = ledger(permit_pending=False)
        if rec['status'] != 'RECEIVED':
            print('STOP: non-received response. Preserve evidence; no automatic retries.')
            break
    print('PHASE 2H-E2 v1.2 ACQUISITION: STOPPED OR COMPLETED')
    inspect()


def snapshot_results():
    plan, psha, auth, history, pending = ledger(permit_pending=False)
    if pending or len(history) != 100 or [x['attempt_id'] for x in history if x['status'] == 'INDETERMINATE_TRANSPORT_TIMEOUT'] != [GAP1, GAP2]:
        raise ValueError('Snapshot requires exactly 100 settled slots and two preserved unknown timeouts')
    inventory = {
        'phase2h_e2_unified_v1.py': V1.safe_read(V1.ROOT, 'phase2h_e2_unified_v1.py', V1_SHA),
        'phase2h_e2_recovery_v1_1.py': V1.safe_read(V1.ROOT, 'phase2h_e2_recovery_v1_1.py', R11_SHA),
        'phase2h_e2_recovery_v1_2.py': V1.safe_read(V1.ROOT, 'phase2h_e2_recovery_v1_2.py'),
        'results/phase2h/e2_unified_v1/plan_v1.json': V1.safe_read(V1.WORK, 'plan_v1.json'),
        'results/phase2h/e2_unified_v1/acquisition_authorization_v1.json': V1.safe_read(V1.WORK, 'acquisition_authorization_v1.json'),
        f'results/phase2h/e2_unified_v1/{R11.RECOVERY_NAME}': V1.safe_read(V1.WORK, R11.RECOVERY_NAME),
        f'results/phase2h/e2_unified_v1/{AUTH2_NAME}': V1.safe_read(V1.WORK, AUTH2_NAME),
    }
    for item in plan['selected_tasks']:
        rel = 'results/phase2h/e2_unified_v1/' + item['prompt_relative_path']
        inventory[rel] = V1.safe_read(V1.ROOT, rel, item['prompt_sha256'])
    for entry in history:
        ident = entry['attempt_id']
        prefix = f'results/phase2h/e2_unified_v1/attempts/{ident}/'
        inventory[prefix+'reservation.json'] = V1.safe_read(V1.ROOT, prefix+'reservation.json')
        if ident in (GAP1, GAP2):
            settlement_file = R11.SETTLEMENT_NAME if ident == GAP1 else SETTLE2_NAME
            inventory[prefix+settlement_file] = V1.safe_read(V1.ROOT, prefix+settlement_file)
            continue
        for f in ('result.json', 'response.raw.json'):
            inventory[prefix+f] = V1.safe_read(V1.ROOT, prefix+f)
        if entry['status'] == 'RECEIVED':
            inventory[prefix+'source.raw.txt'] = V1.safe_read(V1.ROOT, prefix+'source.raw.txt')
    V1.snapshot(SNAPSHOT_PATH, 'PHASE2H_E2_RECOVERED_ACQUISITION_SNAPSHOT_V1_2', psha, inventory)
    print('PHASE 2H-E2 v1.2 RECOVERED ACQUISITION SNAPSHOT: VERIFIED')
    print('Timeouts 084 and 096 preserved as UNKNOWN; zero semantic tests.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for item in ('inspect', 'acknowledge-timeout', 'resume-next', 'resume-all', 'snapshot-results'):
        group.add_argument('--'+item, action='store_true')
    args = parser.parse_args()
    if args.inspect:
        inspect()
    elif args.acknowledge_timeout:
        acknowledge()
    elif args.resume_next:
        acquire_one()
    elif args.resume_all:
        resume_all()
    else:
        snapshot_results()


if __name__ == '__main__':
    main()
