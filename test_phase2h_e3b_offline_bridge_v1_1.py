"""Offline-only E3B tests; candidate and oracle source is NEVER executed."""
import copy
import json
import unittest
from unittest.mock import patch

import phase2h_e3b_offline_bridge_v1_1 as B


def fixture():
    choices = [('mbpp_plus', 20, 'Mbpp/'), ('livecodebench', 20, 'LCB/'),
               ('bigcodebench_hard', 10, 'BigCodeBench/')]
    tasks, mbpp, staged = [], [], []
    next_id = 1
    counts = {'mbpp_plus': 39, 'livecodebench': 40, 'bigcodebench_hard': 13}
    for ds, n, prefix in choices:
        for i in range(n):
            tid = prefix + str(i + 1)
            prompt = 'Do sample problem ' + tid
            task = {'dataset': ds, 'task_id': tid,
                    'development_only': True,
                    'dataset_prompt_sha256': B.sha(prompt.encode())}
            if ds == 'mbpp_plus':
                task['entry_point'] = 'sum_div' if i == 0 else 'f_' + str(i)
                mbpp.append({'task_id': tid, 'entry_point': task['entry_point'],
                             'prompt': prompt, 'plus_inputs': [[i], [i + 1]]})
            elif ds == 'livecodebench':
                task.update({'difficulty': 'hard', 'contest_date': '2025-01-01'})
            else:
                task['libraries'] = 'json'
            tasks.append(task)
        for j in range(counts[ds]):
            tid = prefix + str((j % n) + 1)
            source = 'def f():\n    return ' + str(j) + '\n'
            staged.append({'candidate_id': 'PH2HE2-%03d' % next_id, 'dataset': ds,
                           'task_id': tid, 'source_code': source,
                           'extracted_sha256': B.sha(source.encode()),
                           'development_only': True,
                           'semantic_execution_authorized': False})
            next_id += 1
    dplan = {'benchmarks': {k: {'data_sha256': 'a'*64, 'provenance_sha256': 'b'*64}
                             for k, _, _ in choices}}
    return dplan, {'selected_tasks': tasks}, mbpp, staged


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.d, self.e, self.mbpp, self.c = fixture()

    def test_exact_benchmark_counts(self):
        bridge, mapping, report = B.build_bridge(self.d, self.e, self.mbpp, self.c)
        self.assertEqual(report['mbpp_zero_export_case_task_count'], 0)
        self.assertEqual(len(bridge['cases']), 20)
        self.assertEqual(report['mbpp_selected_plus_input_cases'], 40)
        self.assertEqual(report['mbpp_special_oracle_candidate_tasks'], 1)
        self.assertEqual(sum(t['candidate_count_static_eligible'] for v in mapping['benchmarks'].values() for t in v), 92)
        self.assertIsNone(report['semantic_fault_yield'])
        self.assertFalse(report['official_oracle_evidence_verified'])

    def test_no_oracle_output_in_bridge(self):
        bridge, _, _ = B.build_bridge(self.d, self.e, self.mbpp, self.c)
        self.assertTrue(all(x['expected_outputs'] is None and not x['verified_for_execution'] for x in bridge['cases']))

    def test_reject_missing_mbpp(self):
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, self.mbpp[:-1], self.c)

    def test_reject_entrypoint_change(self):
        mbpp = copy.deepcopy(self.mbpp)
        mbpp[0]['entry_point'] = 'wrong'
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, mbpp, self.c)

    def test_reject_prompt_drift(self):
        mbpp = copy.deepcopy(self.mbpp)
        mbpp[0]['prompt'] = 'changed'
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, mbpp, self.c)

    def test_empty_plus_preserved_as_uncovered(self):
        mbpp = copy.deepcopy(self.mbpp)
        mbpp[0]['plus_inputs'] = []
        bridge, mapping, report = B.build_bridge(self.d, self.e, mbpp, self.c)
        self.assertEqual(report['mbpp_selected_plus_input_cases'], 38)
        self.assertEqual(report['mbpp_zero_export_case_task_ids'], ['Mbpp/1'])
        self.assertEqual(report['mbpp_zero_export_case_task_count'], 1)
        self.assertEqual(report['mbpp_tasks_with_exported_cases'], 19)
        self.assertFalse(bridge['all_selected_tasks_have_exported_cases'])
        self.assertTrue(bridge['cases'][0]['zero_case_task'])
        self.assertEqual(bridge['cases'][0]['plus_input_arguments'], [])
        self.assertFalse(bridge['cases'][0]['verified_for_execution'])
        self.assertTrue(mapping['benchmarks']['mbpp_plus'][0]['zero_case_task'])
        self.assertFalse(mapping['candidate_executions_authorized'])
        self.assertTrue(any('zero inputs' in b for b in report['benchmarks']['mbpp_plus']['blockers']))
        self.assertIsNone(report['semantic_fault_yield'])

    def test_multiple_empty_plus_sorted_and_accounted(self):
        mbpp = copy.deepcopy(self.mbpp)
        mbpp[8]['plus_inputs'] = []
        mbpp[1]['plus_inputs'] = []
        bridge, mapping, report = B.build_bridge(self.d, self.e, mbpp, self.c)
        self.assertEqual(report['mbpp_zero_export_case_task_ids'], ['Mbpp/2', 'Mbpp/9'])
        self.assertEqual(report['mbpp_selected_plus_input_cases'], 36)
        self.assertEqual(sum(x['plus_case_count'] for x in bridge['cases']), 36)
        self.assertTrue(all(not x['official_test_contract_verified'] for x in mapping['benchmarks']['mbpp_plus']))

    def test_all_empty_plus_keeps_tasks_but_never_passes(self):
        mbpp = copy.deepcopy(self.mbpp)
        for row in mbpp:
            row['plus_inputs'] = []
        bridge, mapping, report = B.build_bridge(self.d, self.e, mbpp, self.c)
        self.assertEqual(len(bridge['cases']), 20)
        self.assertEqual(report['mbpp_selected_plus_input_cases'], 0)
        self.assertEqual(report['mbpp_zero_export_case_task_count'], 20)
        self.assertFalse(report['benchmarks']['mbpp_plus']['ready_to_execute'])
        self.assertIsNone(report['semantic_fault_yield'])

    def test_reject_missing_positional_inputs(self):
        mbpp = copy.deepcopy(self.mbpp)
        del mbpp[0]['plus_inputs']
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, mbpp, self.c)

    def test_reject_malformed_positional_inputs(self):
        mbpp = copy.deepcopy(self.mbpp)
        mbpp[0]['plus_inputs'] = [3]
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, mbpp, self.c)

    def test_reject_wrong_task_scope(self):
        e = copy.deepcopy(self.e)
        e['selected_tasks'][0]['development_only'] = False
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, e, self.mbpp, self.c)

    def test_reject_duplicate_task(self):
        e = copy.deepcopy(self.e)
        e['selected_tasks'][1] = dict(e['selected_tasks'][0])
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, e, self.mbpp, self.c)

    def test_reject_unselected_candidate(self):
        c = copy.deepcopy(self.c)
        c[0]['task_id'] = 'Mbpp/999999'
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, self.mbpp, c)

    def test_reject_missing_candidates(self):
        with self.assertRaises(ValueError):
            B.build_bridge(self.d, self.e, self.mbpp, self.c[:-1])

    def test_staging_accepts_92_without_execution(self):
        raw = b''.join(json.dumps(x).encode() + b'\n' for x in self.c)
        self.assertEqual(len(B.staging_records(raw)), 92)

    def test_staging_source_tampering(self):
        c = copy.deepcopy(self.c)
        c[0]['source_code'] = 'exec("bad")\n'
        raw = b''.join(json.dumps(x).encode() + b'\n' for x in c)
        with self.assertRaises(ValueError):
            B.staging_records(raw)

    def test_staging_no_execution_flag(self):
        c = copy.deepcopy(self.c)
        c[0]['semantic_execution_authorized'] = True
        raw = b''.join(json.dumps(x).encode() + b'\n' for x in c)
        with self.assertRaises(ValueError):
            B.staging_records(raw)

    def test_staging_duplicate_candidate(self):
        c = copy.deepcopy(self.c)
        c[1]['candidate_id'] = c[0]['candidate_id']
        raw = b''.join(json.dumps(x).encode() + b'\n' for x in c)
        with self.assertRaises(ValueError):
            B.staging_records(raw)

    def test_candidate_exception_case_marked_not_auto_pass(self):
        bridge, _, report = B.build_bridge(self.d, self.e, self.mbpp, self.c)
        self.assertTrue(bridge['cases'][0]['special_oracle_possible'])
        self.assertFalse(bridge['cases'][0]['verified_for_execution'])
        self.assertIsNone(report['semantic_fault_yield'])

    def test_registry_rejects_corrupt_source_file(self):
        with patch.object(B.E3A, 'verify', return_value={'plan_v1.json': b'{}', 'candidate_staging_v1.jsonl': b''}), \
             patch.object(B, 'E3A_PLAN_SHA', B.sha(b'{}')), \
             patch.object(B.V1, 'verify_snapshot', return_value='bad'):
            with self.assertRaises(ValueError):
                B.produce()


if __name__ == '__main__':
    unittest.main()
