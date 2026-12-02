"""Offline-only tests for Phase 2H-B. Fake transports never use the network."""
import ast
import contextlib
from unittest import mock
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

import phase2h_b_gemini_v2 as B
import phase2h_a_registry_v1 as R


class OfflineChecks(unittest.TestCase):
    def test_study_task_scope(self):
        self.assertEqual(len(B.TASKS), 8)
        self.assertEqual(set(B.TASKS), set(R.TASKS))

    def test_budget(self):
        self.assertEqual(B.MAX_REQUESTS, 16)
        self.assertEqual(B.MAX_OUTPUT_TOKENS, 4096)
        self.assertEqual(B.TIMEOUT_SECONDS, 45)

    def test_model_and_url(self):
        self.assertEqual(B.MODEL, 'gemini-3.8-flash')
        self.assertEqual(B.API_URL, 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent')

    def test_sample_parameters(self):
        p = B.request_payload('say hello', {'temperature': .8, 'sampling_seed': 42, 'max_completion_tokens': 128})
        self.assertEqual(p['contents'][0]['parts'][0]['text'], 'say hello')
        self.assertEqual(p['generationConfig']['temperature'], .8)
        self.assertEqual(p['generationConfig']['maxOutputTokens'], 128)
        self.assertNotIn('seed', p['generationConfig'])

    def test_parse_good_source(self):
        raw = B.canonical({'responseId': 'gem_123', 'modelVersion': 'gemini-3.8-flash', 'candidates': [{'content': {'parts': [{'text': 'def f():\n    return 1\n'}]}, 'finishReason': 'STOP'}], 'usageMetadata': {'promptTokenCount': 20, 'candidatesTokenCount': 8}})
        outcome, text, more = B.parsed_response(200, raw)
        self.assertEqual(outcome, 'RECEIVED')
        self.assertEqual(text, b'def f():\n    return 1\n')
        self.assertEqual(more['tokens_in'], 20)
        self.assertEqual(more['finish_reason'], 'STOP')

    def test_error_no_output_invalid(self):
        self.assertEqual(B.parsed_response(429, b'{"error":"limited"}')[0], 'API_ERROR')
        self.assertEqual(B.parsed_response(200, b'not-json')[0], 'API_ERROR')
        self.assertEqual(B.parsed_response(200, b'{"candidates":[]}')[0], 'NO_OUTPUT')
        self.assertEqual(B.parsed_response(200, b'{"candidates":[{"content":{"parts":[{"text":""}]}}]}')[0], 'NO_OUTPUT')

    def test_retain_plain_code_fences_as_parse_fail(self):
        raw = B.canonical({'candidates': [{'content': {'parts': [{'text': '```python\ndef f(): pass\n```'}]}}]})
        outcome, text, _ = B.parsed_response(200, raw)
        self.assertEqual(outcome, 'RECEIVED')
        self.assertEqual(R.static_source_fingerprint(text)['syntax_status'], 'PARSE_FAILED')

    def test_reject_oversize_body(self):
        self.assertEqual(B.parsed_response(200, b' ' * (B.MAX_RAW_RESPONSE_BYTES + 1))[0], 'REJECTED_BY_ACQUISITION_GATE')

    def test_invalid_missing_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, 'GEMINI_API_KEY'):
                B.api_key_from_env()

    def test_gemini_thinking_part_is_not_source(self):
        raw = B.canonical({'candidates': [{'content': {'parts': [
            {'thought': True, 'text': 'internal thinking'},
            {'text': 'def g():\n    return 3\n'}
        ]}}]})
        status, source, _ = B.parsed_response(200, raw)
        self.assertEqual(status, 'RECEIVED')
        self.assertEqual(source, b'def g():\n    return 3\n')

    def test_gemini_key_only(self):
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'bad_wrong_provider'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'GOOGLE_API_KEY'):
                B.api_key_from_env()

    def test_google_api_key_primary(self):
        with mock.patch.dict(os.environ, {'GOOGLE_API_KEY': 'google_mock_key_98765'}, clear=True):
            self.assertEqual(B.api_key_from_env(), 'google_mock_key_98765')

    def test_gemini_api_key_fallback(self):
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'gemini_mock_key_98765'}, clear=True):
            self.assertEqual(B.api_key_from_env(), 'gemini_mock_key_98765')

    def test_conflicting_keys_rejected(self):
        with mock.patch.dict(os.environ, {'GOOGLE_API_KEY': 'google_mock_key_98765', 'GEMINI_API_KEY': 'gemini_mock_key_12345'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'disagree'):
                B.api_key_from_env()

    def test_no_candidates_executed_in_code(self):
        source = Path(B.__file__).read_text()
        tree = ast.parse(source)
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                self.assertNotIn(call.func.id, ('exec', 'eval', '__import__'))
        self.assertNotIn('phase2f_oracles_v1 import', source)
        self.assertNotIn('seed_cases(', source)

    def test_untrusted_input_cannot_escape(self):
        with self.assertRaises(ValueError):
            B.safe_root_file('../secret')
        with self.assertRaises(ValueError):
            B.safe_root_file('/etc/passwd')

    def test_no_automatic_retries(self):
        import inspect
        source = inspect.getsource(B.real_transport)
        self.assertNotIn('for attempt', source)
        self.assertNotIn('sleep(', source)


class MockWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.root = self.home / 'proj'
        self.root.mkdir()
        bundle = Path(B.__file__).parent
        for name in ('phase2h_b_gemini_v2.py', 'phase2h_a_registry_v1.py', 'test_phase2h_b_gemini_v2.py', 'README_PHASE2H_B_GEMINI_V2.md'):
            (self.root / name).write_bytes((bundle / name).read_bytes())
        (self.root / 'results' / 'phase2h').mkdir(parents=True, exist_ok=True)
        (self.root / 'results' / 'phase2h' / 'phase2h_a_design_manifest_v1.json').write_text('{}')
        self.prompts = {task: ('fixture-original', f'Generation strategy: direct\ndef f(): pass\n# {task}\n'.encode()) for task in B.TASKS}
        self.patches = [
            mock.patch.object(B, 'ROOT', self.root),
            mock.patch.object(B, 'PILOT', self.root / 'results' / 'phase2h' / 'pilot_gemini_v2'),
            mock.patch.object(B, 'DESIGN_SNAPSHOT', self.home / 'snapshot-design'),
            mock.patch.object(B, 'FINAL_SNAPSHOT', self.home / 'snapshot-acq'),
            mock.patch.object(B, 'preflight', side_effect=lambda: {'a_snapshot_sha256': 'a'*64, 'verified_predecessors': 9, 'prompts': self.prompts, 'prior_openai_attempt': {'historic_provider': 'OpenAI', 'failed_attempt_id': 'PH2HB-001', 'historic_error_response_sha256': B.OLD_OPENAI_ERROR_RESPONSE_SHA256, 'error_status': 'HTTP_429_insufficient_quota_credit_balance_exhausted'}}),
        ]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)
        for rel in ('plan_v1.json', 'authorization_v1.json', 'attempts/PH2HB-001/entry.json', 'attempts/PH2HB-001/response.raw.json'):
            out = self.root / 'results' / 'phase2h' / 'pilot_v1' / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text('fixture historic evidence ' + rel)
        with contextlib.redirect_stdout(__import__('io').StringIO()):
            B.prepare()

    def test_plan_frozen_hash(self):
        plan, actual = B.verify_plan()
        self.assertEqual(len(plan['attempts']), 16)
        self.assertEqual(actual, B.sha((B.PILOT / 'plan_v1.json').read_bytes()))

    def test_recreate_blocked(self):
        with self.assertRaisesRegex(ValueError, 'already exists'):
            B.prepare()

    def test_tamper_plan_rejected(self):
        with (B.PILOT / 'plan_v1.json').open('ab') as f:
            f.write(b' ')
        with self.assertRaises(ValueError):
            B.verify_plan()

    def test_tamper_prompt_rejected(self):
        f = next((B.PILOT / 'prompts').glob('*.txt'))
        f.write_text('bad')
        with self.assertRaises(ValueError):
            B.verify_plan()

    def test_unauthorized_network_blocked(self):
        def forbid(*args):
            self.fail('Network was called without authorization')
        with self.assertRaises(ValueError):
            B.acquire_next(transport=forbid, key='MOCK_KEY_123456789')
        self.assertFalse((B.PILOT / 'attempts').exists())

    def authorize_fixture(self):
        plan, ph = B.verify_plan()
        with (B.PILOT / 'authorization_v1.json').open('xb') as f:
            f.write(B.canonical(B.authorization_record(ph, B.sha((self.root / 'phase2h_b_gemini_v2.py').read_bytes()))))

    def test_provenance_recorded_no_network(self):
        self.authorize_fixture()
        fake = lambda payload, key: (200, B.canonical({'responseId': 'mock_gemini', 'candidates': [{'content': {'parts': [{'text': 'def f():\n    return 1\n'}]}, 'finishReason': 'STOP'}], 'usageMetadata': {'promptTokenCount': 10, 'candidatesTokenCount': 9}}))
        with contextlib.redirect_stdout(__import__('io').StringIO()):
            entry = B.acquire_next(transport=fake, key='MOCK_KEY_123456789')
        self.assertEqual(entry['provenance']['output_status'], 'RECEIVED')
        self.assertFalse(entry['verified_fault'])
        self.assertFalse(entry['eligible_for_scoring'])
        self.assertEqual(B.audit()['summary']['attempts_total'], 1)

    def test_http_error_retained(self):
        self.authorize_fixture()
        with contextlib.redirect_stdout(__import__('io').StringIO()):
            B.acquire_next(transport=lambda *_: (503, b'{"error":{"message":"busy"}}'), key='MOCK_KEY_123456789')
        data = B.audit()
        self.assertEqual(data['summary']['outcomes']['API_ERROR'], 1)
        self.assertEqual(data['summary']['attempts_total'], 1)

    def test_crash_reservation_blocks_retry(self):
        self.authorize_fixture()
        item = B.verify_plan()[0]['attempts'][0]
        folder = B.attempt_dir(item)
        folder.mkdir(parents=True)
        (folder / 'reservation.json').write_bytes(B.canonical({'attempt_id': item['attempt_id'], 'task_id': item['task_id']}))
        with self.assertRaisesRegex(ValueError, 'DO NOT REPEAT'):
            B.acquire_next(transport=lambda *_: self.fail('Must not call'), key='MOCK_KEY_123456789')

    def test_repeat_does_not_repeat_first_attempt(self):
        self.authorize_fixture()
        calls=[]
        def mock_transport(payload, key):
            calls.append(payload['contents'][0]['parts'][0]['text'])
            return (200, B.canonical({'candidates': [{'content': {'parts': [{'text': 'def f(): pass'}]}}]}))
        with contextlib.redirect_stdout(__import__('io').StringIO()):
            B.acquire_next(transport=mock_transport, key='MOCK_KEY_123456789')
            B.acquire_next(transport=mock_transport, key='MOCK_KEY_123456789')
        self.assertEqual(len(calls), 2)
        self.assertEqual(B.audit()['summary']['attempts_total'], 2)

    def test_design_snapshot_write_once(self):
        with contextlib.redirect_stdout(__import__('io').StringIO()):
            B.snapshot_design()
        self.assertTrue((B.DESIGN_SNAPSHOT / 'SNAPSHOT_MANIFEST.json').exists())
        with self.assertRaisesRegex(ValueError, 'exists'):
            B.snapshot_design()

    def test_end_to_end_all_16_acquisitions(self):
        self.authorize_fixture()
        for i in range(16):
            fake = lambda payload, key: (200, B.canonical({'candidates': [{'content': {'parts': [{'text': 'def test():\n    return 4\n'}]}}]}))
            with contextlib.redirect_stdout(__import__('io').StringIO()):
                B.acquire_next(transport=fake, key='MOCK_KEY_123456789')
        with self.assertRaisesRegex(ValueError, 'Pilot complete'):
            B.acquire_next(transport=lambda *_: self.fail('Network should not be called'), key='MOCK_KEY_123456789')
        with contextlib.redirect_stdout(__import__('io').StringIO()):
            B.snapshot_acquisition()
        self.assertTrue((B.FINAL_SNAPSHOT / 'SNAPSHOT_MANIFEST.json').is_file())
        self.assertEqual(B.audit()['summary']['attempts_total'], 16)


class PreflightFixture(unittest.TestCase):
    """Simulates the actual on-disk frozen predecessor/prompt relationships."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'simulated_project'
        self.root.mkdir()
        self.snap = Path(self.temp.name) / 'phase2h_a_snapshot'
        self.snap.mkdir()
        self.inventory = {}
        self.pin = {}
        for rel in B.PINNED:
            if rel.endswith('phase2h_a_empty_cohort_ledger_v1.json'):
                body = B.canonical({'attempts': [], 'acquisition_authorized': False, 'candidate_execution_authorized': False, 'prospective_scored_development_faults': []})
            elif rel.endswith('phase2h_a_acquisition_protocol_draft_v1.json'):
                body = B.canonical({'development_task_ids': list(B.TASKS)})
            else:
                body = ('verified fixture: ' + rel).encode('utf-8')
            target = self.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            self.pin[rel] = B.sha(body)
        manifest = {'artifacts_sha256': {}}
        for task in B.TASKS:
            rel = f'generated/phase2f/HumanEval_{task.split("/")[1]}/fixture_direct_001.prompt.txt'
            body = ('Implement: ' + task + '\nGeneration strategy: minimal\ndef example(): pass\n').encode()
            target = self.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            manifest['artifacts_sha256'][rel] = B.sha(body)
        orig = self.root / B.PHASE2F_MANIFEST
        orig.parent.mkdir(parents=True, exist_ok=True)
        orig.write_bytes(B.canonical(manifest))
        for i in range(10):
            rel = f'evidence/file_{i}.txt'
            content = ('source-' + str(i)).encode()
            target = self.snap / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            self.inventory[rel] = B.sha(content)
        design_rel = 'results/phase2h/phase2h_a_design_manifest_v1.json'
        snapshot_manifest = {
            'record_type': 'PHASE2H_A_LOCAL_SNAPSHOT_V1',
            'count': 10,
            'design_manifest_sha256': self.pin[design_rel],
            'evidence_file_sha256': self.inventory,
        }
        (self.snap / 'SNAPSHOT_MANIFEST.json').write_bytes(B.canonical(snapshot_manifest))
        self.patches = [
            mock.patch.object(B, 'ROOT', self.root),
            mock.patch.object(B, 'A_SNAPSHOT', self.snap),
            mock.patch.object(B, 'PINNED', self.pin),
            mock.patch.object(B, 'PHASE2F_MANIFEST_SHA', B.sha(orig.read_bytes())),
            mock.patch.object(B, 'verify_prior_openai_attempt', return_value={'historic_provider': 'OpenAI', 'failed_attempt_id': 'PH2HB-001', 'historic_error_response_sha256': B.OLD_OPENAI_ERROR_RESPONSE_SHA256, 'error_status': 'HTTP_429_insufficient_quota_credit_balance_exhausted'}),
        ]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_complete_preflight(self):
        result = B.preflight()
        self.assertEqual(result['verified_predecessors'], len(B.PINNED) + 1)
        self.assertEqual(len(result['prompts']), 8)

    def test_tampered_original_prompt_rejected(self):
        path = next((self.root / 'generated/phase2f').glob('*/fixture_direct_001.prompt.txt'))
        path.write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'SHA mismatch'):
            B.preflight()

    def test_tampered_snapshot_rejected(self):
        (self.snap / 'evidence' / 'file_0.txt').write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'Snapshot inventory hash mismatch'):
            B.preflight()



class HistoricalEvidenceChecks(unittest.TestCase):
    """Check the already-recorded OpenAI HTTP 429 remains immutable evidence."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'test_project'
        self.root.mkdir()
        historic = self.root / 'results' / 'phase2h' / 'pilot_v1'
        (historic / 'attempts' / 'PH2HB-001').mkdir(parents=True)
        (historic / 'plan_v1.json').write_bytes(b'historical-plan')
        (historic / 'authorization_v1.json').write_bytes(b'historical-authorization')
        (historic / 'attempts' / 'PH2HB-001' / 'response.raw.json').write_bytes(b'{"error":{"code":"credit_balance_exhausted"}}')
        entry = {'provenance': {
            'acquisition_attempt_id': 'PH2HB-001',
            'task_id': 'HumanEval/129', 'provider_name': 'OpenAI',
            'output_status': 'API_ERROR', 'http_status': 429,
            'raw_response_sha256': B.sha(b'{"error":{"code":"credit_balance_exhausted"}}')},
            'eligible_for_scoring': False}
        (historic / 'attempts' / 'PH2HB-001' / 'entry.json').write_bytes(B.canonical(entry))
        self.patches = [
            mock.patch.object(B, 'ROOT', self.root),
            mock.patch.object(B, 'OLD_OPENAI_PLAN_SHA256', B.sha(b'historical-plan')),
            mock.patch.object(B, 'OLD_OPENAI_AUTH_SHA256', B.sha(b'historical-authorization')),
            mock.patch.object(B, 'OLD_OPENAI_ERROR_RESPONSE_SHA256', B.sha(b'{"error":{"code":"credit_balance_exhausted"}}')),
        ]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_historic_provider_and_error_preserved(self):
        self.assertEqual(B.verify_prior_openai_attempt()['failed_attempt_id'], 'PH2HB-001')

    def test_historic_error_tamper_blocked(self):
        p = self.root / 'results' / 'phase2h' / 'pilot_v1' / 'attempts' / 'PH2HB-001' / 'response.raw.json'
        p.write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'SHA mismatch'):
            B.verify_prior_openai_attempt()


if __name__ == '__main__':
    unittest.main(verbosity=2)
