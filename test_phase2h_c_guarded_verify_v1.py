"""Offline/Mock tests for Phase2H-C. Never executes untrusted candidate code."""
import ast
import hashlib
import json
from pathlib import Path
import tempfile
import types
import sys
import unittest
from unittest.mock import patch

import phase2h_c_guarded_verify_v1 as C


class PurePolicyTests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(len(C.TASKS), 8)
        self.assertEqual(C.N_PER_TASK, 128)
        self.assertEqual(C.RANDOM_PER_TASK + C.BOUNDARY_PER_TASK, 128)
        self.assertEqual(C.MAX_TOTAL_DOCKER_CASES, 2064)
        self.assertEqual(C.BATCH, 8)

    def test_exclusive_scope(self):
        self.assertEqual(len(set(C.TASKS)), 8)
        self.assertEqual(C.MAX_CANDIDATE_CASES, 2048)
        self.assertTrue(all(x.startswith('HumanEval/') for x in C.TASKS))
        self.assertNotIn('official_validation', str(C.TASKS))

    def test_digest_and_canonical(self):
        self.assertEqual(C.sha(b'abc'), hashlib.sha256(b'abc').hexdigest())
        self.assertEqual(C.canonical({'b': 2, 'a': 1}), C.canonical({'a': 1, 'b': 2}))

    def test_unsafe_paths(self):
        for value in ('/tmp/file', '../escape', 'x/../y', 'x\\y', '\x00', ''):
            with self.subTest(value=value), self.assertRaises(ValueError):
                C.checked_relative(value)

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'real').write_text('good')
            (root / 'link').symlink_to(root / 'real')
            with self.assertRaises(ValueError):
                C.checked_file(root, 'link')

    def test_checked_file_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'a').write_bytes(b'hello')
            self.assertEqual(C.checked_file(root, 'a', C.sha(b'hello')), b'hello')
            with self.assertRaises(ValueError):
                C.checked_file(root, 'a', '0' * 64)

    def test_write_once(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'one'
            C.write_once(p, b'one')
            with self.assertRaises(FileExistsError):
                C.write_once(p, b'two')
            self.assertEqual(p.read_bytes(), b'one')

    def test_candidate_static_does_not_exec(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'unsafe'
            payload = f"open({str(marker)!r}, 'w').write('FAIL')\ndef minPath(a,b):\n return [1]\n".encode()
            C.static_candidate(payload, 'minPath', 2)
            self.assertFalse(marker.exists())

    def test_candidate_bad_signatures(self):
        for raw in (b'def minPath(a): pass',
                    b'def minPath(a,b=1): pass',
                    b'def minPath(a,b,**kwargs): pass',
                    b'def nope(a,b): pass',
                    b'def minPath(a,b): pass\ndef minPath(a,b): pass',
                    b'not valid python 123'):
            with self.subTest(raw=raw), self.assertRaises((ValueError, SyntaxError)):
                C.static_candidate(raw, 'minPath', 2)

    def test_candidate_large_rejected(self):
        with self.assertRaises(ValueError):
            C.static_candidate(b' ' * 128001, 'search', 1)

    def test_typed_match(self):
        self.assertTrue(C.typed_match({'status': 'ok', 'type': 'int', 'value': 4}, {'type': 'int', 'value': 4}))
        self.assertFalse(C.typed_match({'status': 'ok', 'type': 'int', 'value': True}, {'type': 'int', 'value': 1}))
        self.assertTrue(C.typed_match({'status': 'ok', 'type': 'tuple', 'value': [1, 2]}, {'type': 'tuple', 'value': [1, 2]}))
        self.assertFalse(C.typed_match({'status': 'ok', 'type': 'list', 'value': [1, 2]}, {'type': 'tuple', 'value': [1, 2]}))
        self.assertFalse(C.typed_match({'status': 'error', 'type': 'int', 'value': 4}, {'type': 'int', 'value': 4}))

    def test_classifications(self):
        expected = {'type': 'int', 'value': 7}
        self.assertEqual(C.classify({'status': 'ok', 'type': 'int', 'value': 7}, expected), 'pass')
        self.assertEqual(C.classify({'status': 'ok', 'type': 'int', 'value': 8}, expected), 'semantic_mismatch')
        self.assertEqual(C.classify({'status': 'timeout'}, expected), 'timeout')
        self.assertEqual(C.classify({'status': 'error'}, expected), 'runtime_or_worker_error')

    def test_authorization_scope(self):
        row = C.authorization_record('a' * 64, 'b' * 64, 'c' * 64)
        self.assertFalse(row['no_scored_benchmark_or_heldout'] is False)
        self.assertEqual(row['max_candidate_calls'], 2064)
        self.assertTrue(row['no_model_api_calls'])
        self.assertTrue(row['one_run_per_candidate_no_retries_if_ambiguous'])

    def test_prior_witness_input_is_excluded(self):
        if not hasattr(self, 'assertEqual'):
            return
        with patch.object(C, 'checked_file', return_value=C.canonical({'witnesses': [
            {'task_id': 'HumanEval/69', 'args': [[44, 44]]}]})):
            import phase2f_oracles_v1 as O
            excluded = C.forbidden_prior_inputs('HumanEval/69', O)
        self.assertIn(C.key_for([[44,44]]), excluded)

    def test_input_generator_never_imports_candidate(self):
        source = (Path(C.__file__).read_text())
        tree = ast.parse(source)
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(x.name for x in node.names)
        self.assertNotIn('candidate', imported)
        self.assertNotIn('generated', imported)

    def test_fixture_plan(self):
        pre = {'candidates': [dict(attempt_id=f'PH2HG-{i:03}', task_id=C.TASKS[(i-1)//2]) for i in range(1, 17)]}
        plan = C.make_plan(pre, 'a' * 64)
        self.assertEqual(len(plan['candidates']), 16)
        self.assertEqual(plan['max_total_candidate_calls_including_replay'], 2064)
        self.assertFalse(plan['scored_search_authorized'])

    def test_labels_mocked(self):
        fake = types.SimpleNamespace(oracle_pair=lambda t,a: (3,4) if t == 'HumanEval/148' else 5)
        fake_plan = {'input_sha256':'a'*64}
        inputs = {'tasks':{'HumanEval/148':[{'id':'a','args':['Earth','Mars']}],
                           'HumanEval/69':[{'id':'b','args':[[1]]}]}}
        labels = C.create_labels(fake_plan,inputs,fake)
        self.assertEqual(labels['tasks']['HumanEval/148'][0]['type'],'tuple')
        self.assertEqual(labels['tasks']['HumanEval/148'][0]['value'],[3,4])
        self.assertEqual(labels['tasks']['HumanEval/69'][0]['type'],'int')


class GeneratorFixtureTests(unittest.TestCase):
    """Use only project-trusted generators, no oracle_pair or candidate execution."""
    @classmethod
    def setUpClass(cls):
        try:
            import phase2f_oracles_v1 as O
            import phase2g_d_generators_v1 as G
        except ImportError:
            cls.O = cls.G = None
        else:
            cls.O, cls.G = O, G

    def test_registered_generators_are_available(self):
        if self.O is None:
            self.skipTest('Phase 2F/2G-D modules not installed in this standalone fixture')
        self.assertEqual(tuple(self.O.TASKS), C.TASKS)
        self.assertEqual(tuple(self.G.TASKS), C.TASKS)

    def test_generate_all_eight_without_prior_seed_overlap(self):
        if self.O is None:
            self.skipTest('Phase 2F/2G-D modules not installed')
        raw = C.canonical({'witnesses': []})
        old = C.checked_file
        def mocked(root, rel, expected=None):
            if rel == 'results/phase2g/phase2g_mutant_witness_review_draft_v1.json':
                return raw
            return old(root, rel, expected)
        with patch.object(C, 'checked_file', side_effect=mocked):
            inputs = C.create_inputs(self.O, self.G)
            self.assertEqual(sum(map(len, inputs['tasks'].values())), 1024)
            self.assertEqual(C.canonical(inputs), C.canonical(C.create_inputs(self.O,self.G)))
            for task, rows in inputs['tasks'].items():
                forbidden = C.forbidden_prior_inputs(task,self.O)
                self.assertEqual(len(rows), 128)
                self.assertEqual(sum(x['stratum'] == 'reference_random' for x in rows), 96)
                self.assertEqual(len({C.key_for(x['args']) for x in rows}), 128)
                self.assertFalse({C.key_for(x['args']) for x in rows} & forbidden)

    def test_invalid_prefix_148_options_are_valid(self):
        if self.G is None:
            self.skipTest('Generator not installed')
        import random
        rng = random.Random(9)
        options = [C.draw_input('HumanEval/148',rng,'reference_random',self.G)[1] for _ in range(80)]
        self.assertTrue(all(self.G.is_valid('HumanEval/148',v) for v in options))
        self.assertTrue(any(any(s.startswith('Unknown') for s in v) for v in options))


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.work = Path(self.dir.name) / 'work'
        self.work.mkdir()
        self.work_patch = patch.object(C,'WORK',self.work)
        self.work_patch.start()
        self.addCleanup(self.work_patch.stop)
        self.plan = {'candidates':[{'attempt_id':f'PH2HG-{i:03d}','source_sha256':'f'*64}
                                   for i in range(1,17)]}
        self.plan_sha = C.sha(C.canonical(self.plan))
        self.labels_sha = '1'*64

    def reserve(self, idx=1, final=True):
        folder = self.work / 'attempts' / f'PH2HG-{idx:03d}'
        folder.mkdir(parents=True)
        record = {'attempt_id':f'PH2HG-{idx:03d}','plan_sha256':self.plan_sha,
                  'source_sha256':'f'*64,'labels_sha256':self.labels_sha}
        C.write_once(folder / 'reservation.json', C.canonical(record))
        if final:
            report = {'attempt_id':f'PH2HG-{idx:03d}','plan_sha256':self.plan_sha,
                      'source_sha256':'f'*64,'labels_sha256':self.labels_sha,
                      'case_count_recorded':0,'checks':[], 'candidate_calls':0, 'replay_calls':0, 'scored_faults':0, 'development_only':True, 'status':'no_failure_detected_in_128_cases'}
            C.write_once(folder / 'result_v1.json',C.canonical(report))

    def test_empty(self):
        self.assertEqual(C.completed_results(self.plan,self.labels_sha), [])

    def test_valid_first_result(self):
        self.reserve(1)
        self.assertEqual(len(C.completed_results(self.plan,self.labels_sha)), 1)

    def test_reservation_without_result_blocks_retry(self):
        self.reserve(1,False)
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS RESERVATION'):
            C.completed_results(self.plan,self.labels_sha)

    def test_skipped_slot_blocks(self):
        self.reserve(2)
        with self.assertRaisesRegex(ValueError,'Non-contiguous'):
            C.completed_results(self.plan,self.labels_sha)

    def test_result_tamper_blocks(self):
        self.reserve(1)
        path = self.work / 'attempts/PH2HG-001/result_v1.json'
        value = json.loads(path.read_text())
        value['plan_sha256']='0'*64
        path.write_bytes(C.canonical(value))
        with self.assertRaisesRegex(ValueError,'binding/count'):
            C.completed_results(self.plan,self.labels_sha)


class MockDockerTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = Path(self.dir.name)
        self.work = root / 'work'
        self.work.mkdir()
        self.candidate_code = b'def search(x): return 1\n'
        digest = C.sha(self.candidate_code)
        self.plan = {'input_sha256':'a'*64, 'candidates': [
            {'attempt_id':f'PH2HG-{i:03d}', 'task_id':'HumanEval/69',
             'source_relative_path':'candidate.py','source_sha256':digest,
             'entry_point':'search'} for i in range(1,17)]}
        self.inputs = {'tasks': {'HumanEval/69': [{'id':f'c{i:03d}','args':[[i+1]]}
                                                   for i in range(128)]}}
        self.labels = {'tasks': {'HumanEval/69': [{'id':f'c{i:03d}','type':'int','value':1}
                                                   for i in range(128)]}}
        self.calls = []
        self.run_fixture_patches = [patch.object(C,'WORK',self.work),
                                    patch.object(C,'verify_plan',return_value=(self.plan,self.inputs,C.sha(C.canonical(self.plan)))),
                                    patch.object(C,'verify_authorization',return_value='2'*64),
                                    patch.object(C,'verify_labels',return_value=(self.labels,'3'*64))]
        original = C.checked_file
        def injected(root, rel, expected=None):
            if rel == 'labels_v1.json':
                return b'fake pinned label fixture'
            if rel == 'candidate.py':
                if expected and expected != digest:
                    raise ValueError('Bad fake candidate digest')
                return self.candidate_code
            return original(root,rel,expected)
        self.run_fixture_patches.append(patch.object(C,'checked_file',side_effect=injected))
        for item in self.run_fixture_patches:
            item.start()
            self.addCleanup(item.stop)

    def fake_docker(self, code, requests):
        self.assertEqual(code,self.candidate_code.decode())
        self.calls.append(len(requests))
        return [{'status':'ok','type':'int','value':1} for _ in requests]

    def test_complete_single_candidate_guarded_mock(self):
        module = types.ModuleType('phase2a_validator')
        module.CASE_TIMEOUT = 3
        module.IMAGE = 'python:3.11-slim@sha256:'+'f'*64
        module.ensure_docker = lambda: None
        module.docker_execute = self.fake_docker
        with patch.dict(sys.modules, {'phase2a_validator': module}):
            report = C.run_next()
        self.assertEqual(report['status'],'no_failure_detected_in_128_cases')
        self.assertEqual(report['candidate_calls'],128)
        self.assertEqual(report['replay_calls'],0)
        self.assertEqual(len(self.calls),16)
        self.assertEqual(set(self.calls),{8})
        self.assertTrue((self.work/'attempts/PH2HG-001/reservation.json').exists())
        self.assertTrue((self.work/'attempts/PH2HG-001/result_v1.json').exists())

    def test_mismatch_replay_counted_separately(self):
        module = types.ModuleType('phase2a_validator')
        module.CASE_TIMEOUT = 3
        module.IMAGE = 'python:3.11-slim@sha256:'+'f'*64
        module.ensure_docker = lambda: None
        def bad(code, requests):
            self.calls.append(len(requests))
            return [{'status':'ok','type':'int','value':0} for _ in requests]
        module.docker_execute = bad
        with patch.dict(sys.modules, {'phase2a_validator': module}):
            report = C.run_next()
        self.assertEqual(report['status'],'reproduced_semantic_mismatch_development_only')
        self.assertEqual(report['candidate_calls'],128)
        self.assertEqual(report['replay_calls'],1)
        self.assertEqual(self.calls[-1],1)
        self.assertEqual(sum(self.calls),129)

    def test_failed_batch_records_ambiguous_cost(self):
        module = types.ModuleType('phase2a_validator')
        module.CASE_TIMEOUT = 3
        module.IMAGE = 'python:3.11-slim@sha256:'+'f'*64
        module.ensure_docker = lambda: None
        def broken(code, requests):
            raise RuntimeError('Docker unavailable while running')
        module.docker_execute = broken
        with patch.dict(sys.modules, {'phase2a_validator': module}):
            report = C.run_next()
        self.assertEqual(report['status'],'infrastructure_error_or_batch_ambiguity')
        self.assertEqual(report['candidate_calls'],8)
        self.assertEqual(report['case_count_recorded'],0)


if __name__ == '__main__':
    unittest.main()
