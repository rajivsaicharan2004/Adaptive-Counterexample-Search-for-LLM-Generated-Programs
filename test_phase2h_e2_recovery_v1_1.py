#!/usr/bin/env python3
"""Offline-only test suite for E2 recovery; no external APIs and no candidate execution."""
import contextlib
import io
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch
import tempfile

import phase2h_e2_unified_v1 as M
import phase2h_e2_recovery_v1_1 as R
from test_phase2h_e2_unified_v1 import fake_plan, response


class RecoveryTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)/'Research'
        root.mkdir()
        self.root = root
        work = root/'results/phase2h/e2_unified_v1'
        self.work = work
        self.snap = Path(tmp.name)/'recovered_snap'
        for target, attr, value in ((M,'ROOT',root),(M,'WORK',work),
                                    (M,'predecessor',lambda: (fake_plan(),{})),
                                    (R,'SNAPSHOT_PATH',self.snap)):
            p = patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        (root/'phase2h_e2_unified_v1.py').write_bytes(Path(M.__file__).read_bytes())
        (root/'phase2h_e2_recovery_v1_1.py').write_bytes(Path(R.__file__).read_bytes())
        self.assertEqual(M.sha((root/'phase2h_e2_unified_v1.py').read_bytes()), R.ORIGINAL_RUNNER_SHA)
        with contextlib.redirect_stdout(io.StringIO()):
            M.prepare()
        self.plan, self.psha = M.verify_plan()
        design = Path(tmp.name)/'design'
        p = patch.object(M, 'DESIGN_SNAPSHOT', design)
        p.start()
        self.addCleanup(p.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            M.snapshot_design()
        dsha = M.verify_snapshot(design, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', self.psha)
        a = M.authorize_record(self.psha, dsha, M.sha((root/'phase2h_e2_unified_v1.py').read_bytes()))
        M.write_once(work/'acquisition_authorization_v1.json', M.canonical(a))

    def advance_to_timeout(self):
        # Populate the exact original write-once schema directly: O(N) fixture
        # setup rather than calling the original O(N^2) repeated-audit collector.
        M.new_dir(self.work/'attempts')
        prev = self.psha
        original_auth = M.authorization(self.psha)
        for item in self.plan['attempts'][:84]:
            ident = item['attempt_id']
            folder = self.work/'attempts'/ident
            M.new_dir(folder)
            prompt = M.safe_read(self.work, item['prompt_relative_path'], item['prompt_sha256']).decode()
            payload = M.request_body(prompt, item)
            reserve = {'record_type':'PHASE2H_E2_GEMINI_RESERVATION_V1',
                'attempt_id':ident,'plan_sha256':self.psha,
                'authorization_sha256':original_auth,
                'request_sha256':M.sha(M.canonical(payload)),
                'previous_result_sha256':prev,'reserved_at_utc':M.utc(),
                'no_retry_if_interrupted':True}
            M.write_once(folder/'reservation.json', M.canonical(reserve))
            if ident == R.GAP_ID:
                break
            raw = response()
            status, source, fields = M.parse_response(200, raw)
            task = next(t for t in self.plan['selected_tasks'] if
                        t['dataset']==item['dataset'] and t['task_id']==item['task_id'])
            rec = {'record_type':'PHASE2H_E2_GEMINI_RESULT_V1',
                'plan_sha256':self.psha,'attempt_id':ident,
                'dataset':item['dataset'],'task_id':item['task_id'],
                'status':status,'http_status':200,'raw_response_sha256':M.sha(raw),
                'source_sha256':M.sha(source), 'response_fields':fields,
                'static_intake':M.static_source(source,item['dataset'],task['entry_point']),
                'no_semantic_testing_performed':True,'no_retries':True}
            M.write_once(folder/'response.raw.json',raw)
            M.write_once(folder/'source.raw.txt',source)
            rr=M.canonical(rec)
            M.write_once(folder/'result.json',rr)
            prev=M.sha(rr)
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS RESERVATION'):
            M.attempts_completed(self.plan, self.psha)

    def acknowledge(self):
        original_open = open
        def tty_open(name, *args, **kwargs):
            if name == '/dev/tty':
                return io.StringIO(R.PHRASE + '\n')
            return original_open(name, *args, **kwargs)
        with patch('builtins.open', side_effect=tty_open), contextlib.redirect_stdout(io.StringIO()):
            R.acknowledge()

    def test_original_pinned(self):
        self.assertEqual(R.ORIGINAL_RUNNER_SHA, '7915f7c682f90a7a32c69a98ebed54059941db4b6f27572fa6faab3f7ae99577')

    def test_scenario_unknown_witnessed_and_no_retry(self):
        self.advance_to_timeout()
        hist, pending = R.inspect()
        self.assertEqual((len(hist), pending), (83, R.GAP_ID))
        self.assertEqual({x['status'] for x in hist}, {'RECEIVED'})
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS RESERVATION'):
            R.acquire_one(transport=lambda *_: (200,response()), secret='FAKE_KEY')
        self.assertFalse((self.work/R.RECOVERY_NAME).exists())
        self.assertFalse((self.work/'attempts/PH2HE2-084/response.raw.json').exists())

    def test_owner_decline_does_not_settle(self):
        self.advance_to_timeout()
        original_open = open
        with patch('builtins.open', side_effect=lambda name,*a,**kw: io.StringIO('NO\n') if name=='/dev/tty' else original_open(name,*a,**kw)):
            with self.assertRaisesRegex(ValueError, 'declined'):
                R.acknowledge()
        self.assertFalse((self.work/R.RECOVERY_NAME).exists())

    def test_recovery_closes_unknown_and_85_only(self):
        self.advance_to_timeout()
        self.acknowledge()
        plan, sha, auth, history, pending = R.ledger(permit_pending=False)
        self.assertEqual((len(history), pending), (84, None))
        self.assertEqual(history[-1]['status'], 'INDETERMINATE_TRANSPORT_TIMEOUT')
        record = R.acquire_one(transport=lambda *_: (200,response()), secret='FAKE_KEY')
        self.assertEqual(record['attempt_id'], 'PH2HE2-085')
        history = R.ledger(permit_pending=False)[3]
        self.assertEqual(len(history), 85)
        self.assertTrue((self.work/'attempts/PH2HE2-084'/R.SETTLEMENT_NAME).exists())
        self.assertFalse((self.work/'attempts/PH2HE2-084/result.json').exists())

    def test_original_83_not_modifed(self):
        self.advance_to_timeout()
        before = (self.work/'attempts/PH2HE2-083/result.json').read_bytes()
        self.acknowledge()
        self.assertEqual(before, (self.work/'attempts/PH2HE2-083/result.json').read_bytes())
        with self.assertRaisesRegex(ValueError,'already created|Expected exactly'):
            R.acknowledge()

    def test_recovery_authorization_tamper(self):
        self.advance_to_timeout(); self.acknowledge()
        with (self.work/R.RECOVERY_NAME).open('ab') as f:
            f.write(b' ')
        with self.assertRaisesRegex(ValueError, 'owner consent invalid'):
            R.ledger(permit_pending=False)

    def test_settlement_tamper(self):
        self.advance_to_timeout(); self.acknowledge()
        f = self.work/'attempts/PH2HE2-084'/R.SETTLEMENT_NAME
        f.write_bytes(f.read_bytes().replace(b'INDETERMINATE',b'PRETENDED'))
        with self.assertRaisesRegex(ValueError, 'Timeout settlement invalid'):
            R.ledger(permit_pending=False)

    def test_result_chain_tamper(self):
        self.advance_to_timeout(); self.acknowledge()
        R.acquire_one(transport=lambda *_: (200,response()), secret='FAKE_KEY')
        f = self.work/'attempts/PH2HE2-085/reservation.json'
        data = json.loads(f.read_bytes())
        data['previous_result_sha256'] = '0'*64
        f.write_bytes(M.canonical(data))
        with self.assertRaisesRegex(ValueError, 'Reservation chain'):
            R.ledger(permit_pending=False)

    def test_new_timeout_also_blocks(self):
        self.advance_to_timeout(); self.acknowledge()
        def fail(*_): raise TimeoutError('subsequent transport unknown')
        with self.assertRaises(TimeoutError):
            R.acquire_one(transport=fail, secret='FAKE_KEY')
        hist, pending = R.ledger(permit_pending=True)[3:]
        self.assertEqual((len(hist), pending), (84, 'PH2HE2-085'))
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS RESERVATION'):
            R.acquire_one(transport=lambda *_: (200,response()), secret='FAKE_KEY')

    def test_100_slots_and_snapshot(self):
        self.advance_to_timeout(); self.acknowledge()
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(16):
                R.acquire_one(transport=lambda *_: (200,response()), secret='FAKE_KEY')
        hist, pending = R.inspect()
        self.assertIsNone(pending)
        self.assertEqual(len(hist), 100)
        self.assertEqual(sum(r['status']=='RECEIVED' for r in hist),99)
        self.assertEqual(sum(r['status']=='INDETERMINATE_TRANSPORT_TIMEOUT' for r in hist),1)
        with contextlib.redirect_stdout(io.StringIO()):
            R.snapshot_results()
        self.assertTrue((self.snap/'SNAPSHOT_MANIFEST.json').is_file())
        self.assertEqual(M.verify_snapshot(self.snap, 'PHASE2H_E2_RECOVERED_ACQUISITION_SNAPSHOT_V1_1', self.psha),
                         M.sha((self.snap/'SNAPSHOT_MANIFEST.json').read_bytes()))

    def test_no_snap_before_100(self):
        self.advance_to_timeout(); self.acknowledge()
        with self.assertRaisesRegex(ValueError,'100 original'):
            R.snapshot_results()

    def test_empty_expected_mismatch(self):
        self.assertEqual(R.ledger()[3],[])
        with self.assertRaisesRegex(ValueError,'Expected exactly'):
            R.acknowledge()


if __name__=='__main__': main()
