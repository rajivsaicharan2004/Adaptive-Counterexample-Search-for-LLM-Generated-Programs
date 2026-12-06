#!/usr/bin/env python3
"""Mock-only tests for second timeout recovery. No network or candidate execution."""
import contextlib
import io
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

import phase2h_e2_unified_v1 as V1
import phase2h_e2_recovery_v1_1 as R11
import phase2h_e2_recovery_v1_2 as R12
import test_phase2h_e2_recovery_v1_1 as T11
from test_phase2h_e2_unified_v1 import response


class SecondRecoveryTests(TestCase):
    def setUp(self):
        T11.RecoveryTests.setUp(self)
        (self.root/'phase2h_e2_recovery_v1_2.py').write_bytes(Path(R12.__file__).read_bytes())
        p = patch.object(R12, 'SNAPSHOT_PATH', self.snap)
        p.start()
        self.addCleanup(p.stop)

    def prepare_gap(self):
        T11.RecoveryTests.advance_to_timeout(self)
        T11.RecoveryTests.acknowledge(self)
        first_st_raw = (self.work/'attempts/PH2HE2-084'/R11.SETTLEMENT_NAME).read_bytes()
        prev = V1.sha(first_st_raw)
        orig_auth = V1.authorization(self.psha)
        for item in self.plan['attempts'][84:96]:
            ident = item['attempt_id']
            folder = self.work/'attempts'/ident
            V1.new_dir(folder)
            prompt = V1.safe_read(self.work, item['prompt_relative_path'], item['prompt_sha256']).decode()
            req_sha = V1.sha(V1.canonical(V1.request_body(prompt, item)))
            reservation = {'record_type':'PHASE2H_E2_GEMINI_RESERVATION_V1',
                'attempt_id': ident, 'plan_sha256':self.psha,
                'authorization_sha256':orig_auth, 'request_sha256':req_sha,
                'previous_result_sha256':prev, 'reserved_at_utc':V1.utc(),
                'no_retry_if_interrupted':True}
            V1.write_once(folder/'reservation.json', V1.canonical(reservation))
            if ident == R12.GAP2:
                break
            source_text = 'def solve(:\n' if ident.endswith('091') else 'def solve():\n    return 1\n'
            raw = response(source=source_text)
            kind, source, fields = V1.parse_response(200,raw)
            task = next(t for t in self.plan['selected_tasks'] if t['dataset']==item['dataset'] and t['task_id']==item['task_id'])
            result = {'record_type':'PHASE2H_E2_GEMINI_RESULT_V1',
                'plan_sha256':self.psha, 'attempt_id':ident,
                'dataset':item['dataset'], 'task_id':item['task_id'],
                'status':kind,'http_status':200,'raw_response_sha256':V1.sha(raw),
                'source_sha256':V1.sha(source), 'response_fields':fields,
                'static_intake':V1.static_source(source,item['dataset'],task['entry_point']),
                'no_semantic_testing_performed':True,'no_retries':True}
            V1.write_once(folder/'response.raw.json',raw)
            V1.write_once(folder/'source.raw.txt',source)
            rec_raw=V1.canonical(result)
            V1.write_once(folder/'result.json',rec_raw)
            prev=V1.sha(rec_raw)

    def acknowledge_second(self):
        original_open = open
        def consent(name,*a,**kw):
            return io.StringIO(R12.PHRASE+'\n') if name=='/dev/tty' else original_open(name,*a,**kw)
        with patch('builtins.open',side_effect=consent),contextlib.redirect_stdout(io.StringIO()):
            R12.acknowledge()

    def test_pins_old_sources(self):
        self.assertEqual(V1.sha(Path(R11.__file__).read_bytes()),R12.R11_SHA)
        self.assertEqual(V1.sha(Path(V1.__file__).read_bytes()),R12.V1_SHA)

    def test_95_settled_096_unknown_and_no_retry(self):
        self.prepare_gap()
        history,pending=R12.inspect()
        self.assertEqual((len(history),pending),(95,R12.GAP2))
        self.assertEqual(sum(x['status']=='RECEIVED' for x in history),94)
        self.assertEqual(history[83]['status'],'INDETERMINATE_TRANSPORT_TIMEOUT')
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS RESERVATION'):
            R12.acquire_one(transport=lambda *_:(200,response()),secret='FAKE_KEY')
        self.assertFalse((self.work/'attempts/PH2HE2-096/response.raw.json').exists())

    def test_owner_decline_no_writes(self):
        self.prepare_gap()
        original_open=open
        with patch('builtins.open',side_effect=lambda name,*a,**kw: io.StringIO('NO\n') if name=='/dev/tty' else original_open(name,*a,**kw)):
            with self.assertRaisesRegex(ValueError,'declined'):
                R12.acknowledge()
        self.assertFalse((self.work/R12.AUTH2_NAME).exists())

    def test_recovery_preserves_two_unknowns_and_first_new_slot_097(self):
        self.prepare_gap()
        old084=(self.work/'attempts/PH2HE2-084'/R11.SETTLEMENT_NAME).read_bytes()
        old095=(self.work/'attempts/PH2HE2-095/result.json').read_bytes()
        self.acknowledge_second()
        hist=R12.ledger(permit_pending=False)[3]
        self.assertEqual((len(hist),hist[83]['status'],hist[95]['status']),
                         (96,'INDETERMINATE_TRANSPORT_TIMEOUT','INDETERMINATE_TRANSPORT_TIMEOUT'))
        out=R12.acquire_one(transport=lambda *_:(200,response()),secret='FAKE_KEY')
        self.assertEqual(out['attempt_id'],'PH2HE2-097')
        self.assertEqual((self.work/'attempts/PH2HE2-084'/R11.SETTLEMENT_NAME).read_bytes(),old084)
        self.assertEqual((self.work/'attempts/PH2HE2-095/result.json').read_bytes(),old095)
        for gap in ('084','096'):
            self.assertFalse((self.work/f'attempts/PH2HE2-{gap}/response.raw.json').exists())
        with self.assertRaises(ValueError):
            R12.acknowledge()

    def test_second_auth_tamper_rejected(self):
        self.prepare_gap(); self.acknowledge_second()
        path=self.work/R12.AUTH2_NAME
        path.write_bytes(path.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'Second recovery consent invalid'):
            R12.ledger()

    def test_second_settlement_tamper_rejected(self):
        self.prepare_gap(); self.acknowledge_second()
        f=self.work/'attempts/PH2HE2-096'/R12.SETTLE2_NAME
        f.write_bytes(f.read_bytes().replace(b'INDETERMINATE',b'FABRICATED'))
        with self.assertRaisesRegex(ValueError,'Second timeout settlement invalid'):
            R12.ledger()

    def test_first_settlement_tamper_rejected(self):
        self.prepare_gap(); self.acknowledge_second()
        f=self.work/'attempts/PH2HE2-084'/R11.SETTLEMENT_NAME
        f.write_bytes(f.read_bytes().replace(b'INDETERMINATE',b'FABRICATED'))
        with self.assertRaisesRegex(ValueError,'Original timeout settlement invalid'):
            R12.ledger()

    def test_new_timeout_097_blocks_without_retry(self):
        self.prepare_gap(); self.acknowledge_second()
        def timeout(*_): raise TimeoutError('UNKNOWN')
        with self.assertRaises(TimeoutError):
            R12.acquire_one(transport=timeout,secret='FAKE_KEY')
        hist,pending=R12.ledger()[3:]
        self.assertEqual((len(hist),pending),(96,'PH2HE2-097'))
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS RESERVATION'):
            R12.acquire_one(transport=lambda *_:(200,response()),secret='FAKE_KEY')

    def test_reservation_chain_tamper_rejected(self):
        self.prepare_gap(); self.acknowledge_second()
        R12.acquire_one(transport=lambda *_:(200,response()),secret='FAKE_KEY')
        f=self.work/'attempts/PH2HE2-097/reservation.json'
        data=json.loads(f.read_bytes())
        data['previous_result_sha256']='0'*64
        f.write_bytes(V1.canonical(data))
        with self.assertRaisesRegex(ValueError,'Reservation chain'):
            R12.ledger()

    def test_snapshot_four_received_plus_two_unknown(self):
        self.prepare_gap(); self.acknowledge_second()
        with self.assertRaisesRegex(ValueError,'100 settled'):
            R12.snapshot_results()
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(4):
                R12.acquire_one(transport=lambda *_:(200,response()),secret='FAKE_KEY')
        hist,pending=R12.inspect()
        self.assertIsNone(pending)
        self.assertEqual(len(hist),100)
        self.assertEqual(sum(x['status']=='RECEIVED' for x in hist),98)
        self.assertEqual(sum(x['status']=='INDETERMINATE_TRANSPORT_TIMEOUT' for x in hist),2)
        with contextlib.redirect_stdout(io.StringIO()):
            R12.snapshot_results()
        self.assertEqual(V1.verify_snapshot(self.snap,'PHASE2H_E2_RECOVERED_ACQUISITION_SNAPSHOT_V1_2',self.psha),
                         V1.sha((self.snap/'SNAPSHOT_MANIFEST.json').read_bytes()))
        with self.assertRaises(Exception):
            R12.snapshot_results()

    def test_modified_runner_detected_after_consent(self):
        self.prepare_gap(); self.acknowledge_second()
        f=self.root/'phase2h_e2_recovery_v1_2.py'
        f.write_bytes(f.read_bytes()+b'\n# modified\n')
        with self.assertRaisesRegex(ValueError,'Second recovery consent invalid'):
            R12.ledger()


if __name__=='__main__': main()
