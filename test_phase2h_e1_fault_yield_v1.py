"""Offline tests only: no live Docker, network, model, or generated-code execution."""
import hashlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import phase2h_e1_fault_yield_v1 as E


class MinimalOracle:
    @staticmethod
    def check_args(task, args):
        if not isinstance(args, list) or not args:
            raise ValueError('invalid args')

    @staticmethod
    def oracle_pair(task, args):
        return args[0] if isinstance(args[0], int) else len(args[0])


def sample_sealed():
    plus, custom = {}, {}
    num_extra = E.TOTAL_HPLUS - 8 * 110
    assert num_extra == 6
    for ix, task in enumerate(E.TASKS):
        count = 111 if ix < 6 else 110
        plus[task] = [{'id': f'H{ix}_{k}', 'args': [k+1]} for k in range(count)]
        entries = []
        for j in range(40):
            entry = {'id': f'C{ix}_{j}', 'family': 'proposed_metamorphic_pair' if j < 8 else 'boundary:z',
                     'args': [1000+j]}
            if j < 8:
                entry.update({'derived_args': [2000+j],
                              'proposed_relation': 'equal_result_under_list_permutation',
                              'relation_requires_separate_oracle_review': True})
            entries.append(entry)
        custom[task] = entries
    return {'record_type': 'PHASE2HD_SEQUESTERED_DEVELOPMENT_INPUTS_V1_1',
            'humaneval_plus': plus, 'custom': custom}


class PureTests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(E.TOTAL_CASES, 1270)
        self.assertEqual(E.MAX_SCREENING, 2540)
        self.assertEqual(E.MAX_CALLS, 2556)
        self.assertEqual(E.BATCH, 8)

    def test_sources_reconstructed(self):
        result = E.construct_cases(sample_sealed(), MinimalOracle)
        self.assertEqual(sum(map(len, result['tasks'].values())), 1270)
        self.assertEqual(sum(r['family'] == 'metamorphic_derived' for t in result['tasks'].values() for r in t), 64)
        self.assertEqual(sum(r['source'] == 'humaneval_plus' for t in result['tasks'].values() for r in t), 886)
        self.assertTrue(result['not_for_future_scored_search'])

    def test_duplicate_blocked(self):
        source = sample_sealed()
        source['custom'][E.TASKS[0]][0]['args'] = [1]
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            E.construct_cases(source, MinimalOracle)

    def test_derived_duplicate_blocked(self):
        source = sample_sealed()
        source['custom'][E.TASKS[0]][0]['derived_args'] = [1]
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            E.construct_cases(source, MinimalOracle)

    def test_not_declared_relation_rejected(self):
        source = sample_sealed()
        source['custom'][E.TASKS[0]][0]['relation_requires_separate_oracle_review'] = False
        with self.assertRaisesRegex(ValueError, 'review warning'):
            E.construct_cases(source, MinimalOracle)

    def test_custom_count_rejected(self):
        source = sample_sealed()
        source['custom'][E.TASKS[0]].pop()
        with self.assertRaisesRegex(ValueError, 'Custom source'):
            E.construct_cases(source, MinimalOracle)

    def test_invalid_domain(self):
        source = sample_sealed()
        source['custom'][E.TASKS[0]][0]['args'] = []
        with self.assertRaisesRegex(ValueError, 'invalid args'):
            E.construct_cases(source, MinimalOracle)

    def test_build_design_scoped(self):
        plan = E.plan_from([{'attempt_id': 'one'}], 'a'*64)
        self.assertFalse(plan['scored_search_authorized'])
        self.assertFalse(plan['heldout_authorized'])
        self.assertFalse(plan['guarded_execution_authorized_by_design'])
        self.assertFalse(plan['metamorphic_relations_automatically_assumed'])

    def test_type_sensitive_matching(self):
        lbl = {'type': 'int', 'value': 1}
        self.assertEqual(E.classify({'status': 'ok', 'type': 'int', 'value': 1}, lbl), 'pass')
        self.assertEqual(E.classify({'status': 'ok', 'type': 'bool', 'value': True}, lbl), 'semantic_mismatch')
        self.assertEqual(E.classify({'status': 'timeout'}, lbl), 'timeout')
        self.assertEqual(E.classify({'status': 'error'}, lbl), 'runtime_or_worker_error')
        self.assertEqual(E.classify(None, lbl), 'invalid_worker_result')

    def test_status_definitions(self):
        f = [{'category': 'semantic_mismatch'}]
        self.assertEqual(E.status_from_checks(f, {'classification': 'semantic_mismatch'}),
                         'reproduced_semantic_mismatch_development_only')
        self.assertEqual(E.status_from_checks(f, None), 'semantic_mismatch_replay_inconclusive')
        self.assertEqual(E.status_from_checks([{'category': 'timeout'}], None),
                         'runtime_timeout_or_worker_failure')
        self.assertEqual(E.status_from_checks(f, None, True), 'infrastructure_error_or_batch_ambiguity')

    def test_replay_metamorphic_relation_is_not_assumed(self):
        inp = E.construct_cases(sample_sealed(), MinimalOracle)
        plan = E.plan_from([], E.sha(E.canonical(inp)))
        labels = E.make_labels(plan, inp, MinimalOracle)
        self.assertEqual(len(labels['relations']), 64)
        self.assertTrue(all(x['satisfied_by_dual_oracle'] is False for x in labels['relations']))
        self.assertEqual(len(labels['tasks'][E.TASKS[0]]), len(inp['tasks'][E.TASKS[0]]))

    def test_label_with_oracle_disagreement_refused(self):
        inp = E.construct_cases(sample_sealed(), MinimalOracle)
        plan = E.plan_from([], E.sha(E.canonical(inp)))
        class BadOracle(MinimalOracle):
            @staticmethod
            def oracle_pair(task, args):
                raise AssertionError('ORACLE DISAGREEMENT')
        with self.assertRaisesRegex(AssertionError, 'ORACLE DISAGREEMENT'):
            E.make_labels(plan, inp, BadOracle)

    def test_key_normalization(self):
        self.assertEqual(E.key([1, 2]), '[1,2]')
        with self.assertRaises(ValueError):
            E.key([float('nan')])


class FilesystemTests(unittest.TestCase):
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base/'good').write_text('hello')
            (base/'link').symlink_to(base/'good')
            with self.assertRaises(ValueError):
                E.checked(base, 'link')

    def test_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            for bad in ('../etc/passwd', '/etc/passwd', 'x\\y'):
                with self.assertRaises(ValueError):
                    E.checked(Path(td), bad)

    def test_digest_guard(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base/'a').write_text('yes')
            self.assertEqual(E.checked(base, 'a', E.sha(b'yes')), b'yes')
            with self.assertRaisesRegex(ValueError, 'SHA'):
                E.checked(base, 'a', '0'*64)

    def test_write_once(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'x'
            E.write_once(path, b'a')
            with self.assertRaises(FileExistsError):
                E.write_once(path, b'b')

    def test_authorize_requires_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            (base/'run.py').write_text('fixed')
            with patch.object(E, 'ROOT', base), patch.object(E, 'WORK', base/'results'), \
                 patch.object(E, 'verify_design', return_value=({}, {}, 'a'*64)), \
                 patch.object(E, 'checked', return_value=b'fixed'), \
                 patch.object(E, 'validate_snapshot', side_effect=ValueError('No approved design snapshot')):
                with self.assertRaisesRegex(ValueError, 'approved design snapshot'):
                    E.authorize()
                self.assertFalse((base/'results'/'authorization_v1.json').exists())

    def test_snapshot_tamper_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/'project'; root.mkdir()
            (root/'src').write_bytes(b'abc')
            dest = Path(td)/'copy'
            with patch.object(E, 'ROOT', root):
                E.snapshot(dest, {'src': b'abc'}, 'fixture', 'a'*64)
                with self.assertRaises(ValueError):
                    E.snapshot(dest, {'src': b'abc'}, 'fixture', 'a'*64)
                (root/'src').write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, 'SHA'):
                    E.validate_snapshot(dest, 'fixture', 'a'*64)


class MockExecutionTests(unittest.TestCase):
    def fixture(self, mismatch=False, failure=False):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        base = Path(self.td.name)
        work = base/'work'; work.mkdir()
        project = base/'repo'; project.mkdir()
        source = project/'candidate.txt'; source.write_text('def f(x): return x')
        digest = E.sha(source.read_bytes())
        c = {'attempt_id': 'PH2HG-001', 'task_id': E.TASKS[0], 'source_relative_path': 'candidate.txt',
             'source_sha256': digest, 'entry_point': 'f'}
        plan = E.plan_from([c], 'c'*64)
        inputs = {'tasks': {E.TASKS[0]: [{'id': 'a', 'args': [1], 'source': 'custom', 'family': 'boundary'},
                                        {'id': 'b', 'args': [2], 'source': 'humaneval_plus', 'family': 'external'}]}}
        labels = {'tasks': {E.TASKS[0]: [{'id': 'a', 'type': 'int', 'value': 1},
                                        {'id': 'b', 'type': 'int', 'value': 2}]}}
        psha, lsha = E.sha(E.canonical(plan)), E.sha(E.canonical(labels))
        E.write_once(work/'labels_v1.json', E.canonical(labels))
        mock = types.ModuleType('phase2a_validator')
        mock.CASE_TIMEOUT = 3
        mock.IMAGE = 'python:3.11-slim@sha256:' + 'a'*64
        mock.ensure_docker = lambda: None
        calls = []
        def execute(code, requests):
            calls.append(requests)
            if failure:
                raise RuntimeError('infrastructure gone')
            if mismatch and len(requests) == 1:
                return [{'status': 'ok', 'type': 'int', 'value': 44}]
            return [{'status': 'ok', 'type': 'int',
                     'value': 44 if mismatch and x['args'][0] == 1 else x['args'][0]}
                    for x in requests]
        mock.docker_execute = execute
        return work, project, plan, inputs, labels, lsha, psha, mock, calls

    def test_all_pass_and_preserved(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture()
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            report = E.run_next()
            self.assertEqual(report['status'], 'no_failure_detected_in_finite_screening')
            self.assertEqual(report['candidate_calls'], 2)
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(E.completed(plan, inp, labels, lsha)), 1)
            with self.assertRaisesRegex(ValueError, 'already written'):
                E.run_next()

    def test_reproduced_mismatch(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture(mismatch=True)
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            report = E.run_next()
            self.assertEqual(report['status'], 'reproduced_semantic_mismatch_development_only')
            self.assertEqual(report['replay_calls'], 1)
            self.assertEqual(len(calls), 2)
            self.assertEqual(len(E.completed(plan, inp, labels, lsha)), 1)

    def test_infrastructure_error_no_retry(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture(failure=True)
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            report = E.run_next()
            self.assertEqual(report['candidate_calls'], 2)
            self.assertEqual(report['status'], 'infrastructure_error_or_batch_ambiguity')
            self.assertEqual(len(E.completed(plan, inp, labels, lsha)), 1)

    def test_ambiguous_reservation_blocks_future(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture()
        folder = work/'attempts'/'PH2HG-001'; folder.mkdir(parents=True)
        res = {'attempt_id': 'PH2HG-001', 'source_sha256': plan['candidates'][0]['source_sha256'],
               'plan_sha256': psha, 'labels_sha256': lsha,
               'previous_report_sha256': psha}
        E.write_once(folder/'reservation.json', E.canonical(res))
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            with self.assertRaisesRegex(ValueError, 'DO NOT RETRY'):
                E.run_next()

    def test_replay_tamper_detected(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture(mismatch=True)
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            E.run_next()
            target = work/'attempts'/'PH2HG-001'/'result_v1.json'
            data = json.loads(target.read_text())
            data['replay']['observed']['value'] = 1  # now matches reference, contradicts replay status
            target.write_bytes(E.canonical(data))
            with self.assertRaisesRegex(ValueError, 'Replay outcome'):
                E.completed(plan, inp, labels, lsha)

    def test_family_counter_tamper_detected(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture()
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            E.run_next()
            target = work/'attempts'/'PH2HG-001'/'result_v1.json'
            data = json.loads(target.read_text())
            data['by_family']['boundary']['pass'] = 1000
            target.write_bytes(E.canonical(data))
            with self.assertRaisesRegex(ValueError, 'Per-family'):
                E.completed(plan, inp, labels, lsha)

    def test_result_tamper_detected(self):
        work, project, plan, inp, labels, lsha, psha, module, calls = self.fixture()
        with patch.object(E, 'WORK', work), patch.object(E, 'ROOT', project), \
             patch.object(E, 'verify_design', return_value=(plan, inp, psha)), \
             patch.object(E, 'verify_authorization', return_value='auth'), \
             patch.object(E, 'verify_labels', return_value=(labels, lsha)), \
             patch.dict(sys.modules, {'phase2a_validator': module}):
            E.run_next()
            target = work/'attempts'/'PH2HG-001'/'result_v1.json'
            data = json.loads(target.read_text())
            data['checks'][0]['category'] = 'semantic_mismatch'
            target.write_bytes(E.canonical(data))
            with self.assertRaises(ValueError):
                E.completed(plan, inp, labels, lsha)


if __name__ == '__main__':
    unittest.main()
