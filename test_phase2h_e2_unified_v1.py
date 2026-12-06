"""Offline tests. No model API, Docker, trusted oracle, or generated code execution."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase2h_e2_unified_v1 as M


def fake_plan():
    benchmarks = {}
    for name, count in M.COUNTS.items():
        rows = []
        for i in range(count):
            text = f'Write a Python solution for {name} problem {i}. Return 1.'
            item = {'task_id': f'{name}/task-{i}', 'prompt': text,
                    'prompt_sha256': M.sha(text.encode()), 'phase': 'DEVELOPMENT_ONLY',
                    'generation_authorized': False}
            if name == 'livecodebench':
                item.update({'starter_code': 'def solve(): pass', 'difficulty': 'hard',
                             'contest_date': '2026-01-01', 'platform': 'Codeforces'})
            else:
                item['entry_point'] = 'solve'
                if name == 'bigcodebench_hard':
                    item['libraries'] = 'json'
            rows.append(item)
        benchmarks[name] = {'development_tasks': rows, 'reserved_unseen_count': 5,
                            'data_sha256': 'a'*64, 'provenance_sha256': 'b'*64}
    return {'benchmarks': benchmarks}


def response(source='def solve():\n    return 1\n', status=200):
    if status != 200:
        return M.canonical({'error': {'code': status, 'message': 'rate limit'}})
    return M.canonical({'modelVersion': M.MODEL, 'responseId': 'abc',
                        'usageMetadata': {'promptTokenCount': 20, 'candidatesTokenCount': 30},
                        'candidates': [{'finishReason': 'STOP',
                                        'content': {'parts': [{'text': source}]}}]})


class PureTests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(sum(M.COUNTS.values()), 50)
        self.assertEqual(M.MAX_ATTEMPTS, 100)
    def test_canonical(self):
        self.assertEqual(M.sha(M.canonical({'b': 2, 'a': 1})), M.sha(M.canonical({'a': 1, 'b': 2})))
    def test_task_assembly(self):
        plan, files = M.blueprint(fake_plan())
        self.assertEqual(len(files), 50)
        self.assertEqual(len(plan['attempts']), 100)
        self.assertEqual(set(x['dataset'] for x in plan['attempts']), set(M.DATASETS))
        self.assertEqual([a['replicate'] for a in plan['attempts'][:4]], [1,2,1,2])
        self.assertEqual(plan['attempts'][0]['temperature'], .8)
        self.assertEqual(plan['attempts'][1]['temperature'], 1.)
    def test_deterministic_design(self):
        x = M.blueprint(fake_plan()); y = M.blueprint(fake_plan())
        self.assertEqual(M.canonical(x[0]), M.canonical(y[0]))
    def test_no_hidden_fields_in_prompt(self):
        p, files = M.blueprint(fake_plan())
        joined = b'\n'.join(files.values())
        self.assertNotIn(b'plus_inputs', joined)
        self.assertNotIn(b'canonical_solution', joined)
        self.assertNotIn(b'private_tests', joined)
    def test_missing_task(self):
        p = fake_plan(); p['benchmarks']['mbpp_plus']['development_tasks'].pop()
        with self.assertRaises(ValueError): M.blueprint(p)
    def test_not_dev(self):
        p = fake_plan(); p['benchmarks']['mbpp_plus']['development_tasks'][0]['phase'] = 'RESERVED'
        with self.assertRaises(ValueError): M.blueprint(p)
    def test_changed_prompt(self):
        p = fake_plan(); p['benchmarks']['mbpp_plus']['development_tasks'][0]['prompt'] += ' unpinned'
        with self.assertRaises(ValueError): M.blueprint(p)
    def test_duplicate_task(self):
        p = fake_plan(); p['benchmarks']['mbpp_plus']['development_tasks'][1]['task_id'] = p['benchmarks']['mbpp_plus']['development_tasks'][0]['task_id']
        with self.assertRaises(ValueError): M.blueprint(p)
    def test_oversized_prompt(self):
        row = fake_plan()['benchmarks']['mbpp_plus']['development_tasks'][0]
        row['prompt'] = 'x'*M.MAX_PROMPT_BYTES
        with self.assertRaises(ValueError): M.generation_prompt('mbpp_plus', row)
    def test_versioned_model(self):
        self.assertEqual(M.MODEL, 'gemini-3.8-flash')
        self.assertIn('generativelanguage.googleapis.com', M.API_URL)
        self.assertNotIn('openai', M.API_URL.lower())
    def test_api_payload(self):
        p, _ = M.blueprint(fake_plan())
        a = p['attempts'][0]
        body = M.request_body('hello', a)
        self.assertEqual(body['generationConfig']['maxOutputTokens'], M.MAX_OUTPUT_TOKENS)
        self.assertNotIn('seed', body['generationConfig'])
        self.assertNotIn('api_key', json.dumps(body))
    def test_api_response(self):
        s, src, meta = M.parse_response(200, response())
        self.assertEqual(s, 'RECEIVED')
        self.assertIn(b'def solve', src)
        self.assertEqual(meta['prompt_tokens'], 20)
    def test_http_429(self):
        s, src, meta = M.parse_response(429, response(status=429))
        self.assertEqual((s, src, meta['error_kind']), ('API_ERROR', None, 'HTTP_429'))
    def test_empty_response(self):
        s, src, _ = M.parse_response(200, b'{}')
        self.assertEqual(s, 'NO_OUTPUT')
        self.assertIsNone(src)
    def test_bad_json_response(self):
        self.assertEqual(M.parse_response(200, b'garbage')[0], 'API_ERROR')
    def test_response_too_big(self):
        self.assertEqual(M.parse_response(200, b'x'*(M.MAX_RESPONSE_BYTES+1))[0], 'API_ERROR')
    def test_static_valid_mbpp(self):
        info = M.static_source(b'```python\ndef solve():\n return 1\n```', 'mbpp_plus', 'solve')
        self.assertTrue(info['syntax_valid'])
        self.assertEqual(info['static_category'], 'STATIC_SHAPE_OK')
    def test_static_entry_missing(self):
        info = M.static_source(b'def other(): pass', 'bigcodebench_hard', 'solve')
        self.assertEqual(info['static_category'], 'ENTRY_POINT_NOT_TOP_LEVEL')
    def test_static_invalid(self):
        info = M.static_source(b'def solve(:', 'mbpp_plus', 'solve')
        self.assertEqual(info['static_category'], 'SYNTAX_OR_ENCODING_ERROR')
    def test_static_lcb_not_declared_correct(self):
        info = M.static_source(b'print(3)', 'livecodebench', None)
        self.assertEqual(info['static_category'], 'PYTHON_SYNTAX_OK_IO_CONTRACT_UNCHECKED')
    def test_readiness_not_fault_yield(self):
        plan, _ = M.blueprint(fake_plan())
        ready = M.verification_readiness([], plan)
        self.assertIsNone(ready['semantic_fault_yield'])
        self.assertFalse(ready['per_dataset']['mbpp_plus']['semantic_verifier_ready'])
        self.assertEqual(ready['per_dataset']['bigcodebench_hard']['actual_docker_case_executions'], 0)
    def test_env_key_collision(self):
        with patch.dict(M.os.environ, {'GOOGLE_API_KEY': '0123456789abcd', 'GEMINI_API_KEY': 'zzzzzzzzzzzzzzz'}):
            with self.assertRaises(ValueError): M.api_key()
    def test_env_key(self):
        with patch.dict(M.os.environ, {'GOOGLE_API_KEY': '0123456789abcd', 'GEMINI_API_KEY': ''}):
            self.assertEqual(M.api_key(), '0123456789abcd')
    def test_no_untrusted_execution_calls(self):
        import inspect
        source = inspect.getsource(M)
        for forbidden in ('exec(', 'eval(', 'subprocess.run(', 'docker run', 'docker_execute(', 'pickle.loads('):
            self.assertNotIn(forbidden, source)


class FilesystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)/'repo'
        self.root.mkdir()
        self.work = self.root/'results/phase2h/e2_unified_v1'
        self.patches = [patch.object(M, 'ROOT', self.root), patch.object(M, 'WORK', self.work),
                        patch.object(M, 'predecessor', return_value=(fake_plan(), {}))]
        for p in self.patches:
            p.start(); self.addCleanup(p.stop)
        # Source code file, expected in a real user's root.
        (self.root/'phase2h_e2_unified_v1.py').write_bytes(Path(M.__file__).read_bytes())
    def _prepared(self):
        M.prepare()
        self.plan, self.psha = M.verify_plan()
        self.design = self.root.parent/'snapshot'
        with patch.object(M, 'DESIGN_SNAPSHOT', self.design):
            M.snapshot_design()
        self.snapshot_patch = patch.object(M, 'DESIGN_SNAPSHOT', self.design)
        self.snapshot_patch.start(); self.addCleanup(self.snapshot_patch.stop)
    def _authorize_fixture(self):
        self._prepared()
        dsha = M.verify_snapshot(self.design, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', self.psha)
        r = M.authorize_record(self.psha, dsha, M.sha((self.root/'phase2h_e2_unified_v1.py').read_bytes()))
        M.write_once(self.work/'acquisition_authorization_v1.json', M.canonical(r))
        return self.psha
    def test_prepare_and_verify(self):
        M.prepare()
        plan, psha = M.verify_plan()
        self.assertEqual(psha, M.sha(M.canonical(plan)))
        self.assertEqual(len(list((self.work/'prompts').iterdir())), 50)
    def test_write_once(self):
        M.prepare()
        with self.assertRaises(ValueError): M.prepare()
    def test_plan_tamper(self):
        M.prepare()
        with (self.work/'plan_v1.json').open('ab') as out: out.write(b'X')
        with self.assertRaises(ValueError): M.verify_plan()
    def test_prompt_tamper(self):
        M.prepare()
        with (self.work/'prompts/task_001.txt').open('ab') as out: out.write(b'X')
        with self.assertRaises(ValueError): M.verify_plan()
    def test_snapshot_and_validation(self):
        self._prepared()
        M.verify_snapshot(self.design, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', self.psha)
    def test_snapshot_tamper(self):
        self._prepared()
        with (self.design/'phase2h_e2_unified_v1.py').open('ab') as out: out.write(b'X')
        with self.assertRaises(ValueError): M.verify_snapshot(self.design, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', self.psha)
    def test_unsafe_path(self):
        for v in ('../a','/tmp/a','abc\\..\\def','./x'):
            with self.assertRaises(ValueError): M.safe_read(self.root, v)
    def test_symlink_file_rejected(self):
        (self.root/'source.py').write_text('x=1')
        (self.root/'link.py').symlink_to('source.py')
        with self.assertRaises(ValueError): M.safe_read(self.root, 'link.py')
    def test_authorize_requires_design_snapshot(self):
        M.prepare()
        with self.assertRaises(ValueError): M.authorization(M.sha(M.canonical(M.blueprint(fake_plan())[0])))
    def test_single_acquisition_mock(self):
        psha = self._authorize_fixture()
        record = M.acquire_next(custom_transport=lambda _payload, _secret: (200, response()), secret='FAKE_TEST_KEY')
        self.assertEqual(record['status'], 'RECEIVED')
        self.assertEqual(len(M.attempts_completed(self.plan, psha)), 1)
    def test_no_repeat_same_completed_attempt(self):
        psha = self._authorize_fixture()
        M.acquire_next(custom_transport=lambda _p, _s: (200, response()), secret='FAKE_TEST_KEY')
        M.acquire_next(custom_transport=lambda _p, _s: (200, response()), secret='FAKE_TEST_KEY')
        self.assertEqual(len(M.attempts_completed(self.plan, psha)), 2)
        self.assertTrue((self.work/'attempts/PH2HE2-002/result.json').exists())
    def test_interrupted_attempt_blocks_next(self):
        self._authorize_fixture()
        def failed_transport(_payload, _key):
            raise TimeoutError('network timeout, billing status ambiguous')
        with self.assertRaises(TimeoutError):
            M.acquire_next(custom_transport=failed_transport, secret='FAKE_TEST_KEY')
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS RESERVATION'):
            M.acquire_next(custom_transport=lambda _p, _s: (200, response()), secret='FAKE_TEST_KEY')
    def test_tampered_raw_response_detected(self):
        psha = self._authorize_fixture()
        M.acquire_next(custom_transport=lambda _p, _s: (200, response()), secret='FAKE_TEST_KEY')
        with (self.work/'attempts/PH2HE2-001/response.raw.json').open('ab') as out: out.write(b'X')
        with self.assertRaises(ValueError): M.attempts_completed(self.plan, psha)
    def test_tampered_source_detected(self):
        psha = self._authorize_fixture()
        M.acquire_next(custom_transport=lambda _p, _s: (200, response()), secret='FAKE_TEST_KEY')
        with (self.work/'attempts/PH2HE2-001/source.raw.txt').open('ab') as out: out.write(b'X')
        with self.assertRaises(ValueError): M.attempts_completed(self.plan, psha)
    def test_http_error_preserved(self):
        psha = self._authorize_fixture()
        M.acquire_next(custom_transport=lambda _p, _s: (429, response(status=429)), secret='FAKE_TEST_KEY')
        history = M.attempts_completed(self.plan, psha)
        self.assertEqual(history[0]['status'], 'API_ERROR')
        self.assertFalse((self.work/'attempts/PH2HE2-001/source.raw.txt').exists())
    def test_snapshot_acquisition_requires_all(self):
        self._authorize_fixture()
        with self.assertRaises(ValueError): M.snapshot_acquisition()
    def test_setup_all_one_command(self):
        design = self.root.parent/'one_command_snapshot'
        with patch.object(M, 'DESIGN_SNAPSHOT', design):
            M.setup_all()
            plan, psha = M.verify_plan()
            self.assertEqual(len(plan['selected_tasks']), 50)
            self.assertTrue((design/'SNAPSHOT_MANIFEST.json').exists())
            self.assertEqual(M.verify_snapshot(design, 'PHASE2H_E2_DESIGN_SNAPSHOT_V1', psha),
                             M.sha((design/'SNAPSHOT_MANIFEST.json').read_bytes()))
    def test_finalize_requires_all_settled(self):
        self._authorize_fixture()
        with self.assertRaises(ValueError):
            M.finalize_acquisition()

    def test_all_attempts_offline_and_snapshot(self):
        self._authorize_fixture()
        for _ in range(100):
            M.acquire_next(custom_transport=lambda _p, _s: (200, response()), secret='FAKE_TEST_KEY')
        self.assertEqual(len(M.audit()), 100)
        acq = self.root.parent/'acq_snapshot'
        with patch.object(M, 'ACQUISITION_SNAPSHOT', acq):
            M.snapshot_acquisition()
            M.verify_snapshot(acq, 'PHASE2H_E2_ACQUISITION_SNAPSHOT_V1', self.psha)
        self.assertTrue((acq/'SNAPSHOT_MANIFEST.json').exists())

if __name__ == '__main__':
    unittest.main()
