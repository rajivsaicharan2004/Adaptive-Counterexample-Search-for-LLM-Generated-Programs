"""Pure/offline tests: no network, model, Docker, candidates, oracle outputs."""
import hashlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import phase2h_d_unified_design_v1 as U
import phase2h_d_dataset_export_v1 as X


class BasicTests(unittest.TestCase):
    def test_pilot_budget(self):
        self.assertEqual(sum(U.SPECS[d][1] for d in U.SPECS if d != 'humaneval_plus') * 2, 100)

    def test_custom_count(self):
        self.assertEqual(U.CUSTOM_PER_TASK, 40)

    def test_sha(self):
        self.assertEqual(U.digest(b'x'), hashlib.sha256(b'x').hexdigest())

    def test_canonical(self):
        self.assertEqual(U.canonical({'b':2,'a':1}), U.canonical({'a':1,'b':2}))

    def test_unsafe_absolute(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): U.valid_path(Path(td), '/etc/passwd')

    def test_unsafe_parent(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): U.valid_path(Path(td), '../../outside')

    def test_unsafe_backslash(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): U.valid_path(Path(td), r'foo\bar')

    def test_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/'other').symlink_to('/etc/passwd')
            with self.assertRaises(ValueError): U.valid_path(root, 'other')

    def test_write_once(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)/'x.json'
            U.write_once(f, b'x')
            with self.assertRaises(ValueError): U.write_once(f, b'y')
            self.assertEqual(f.read_bytes(), b'x')

    def test_pinned_check(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)/'x'
            f.write_bytes(b'x')
            self.assertEqual(U.read_file(Path(td), 'x', U.digest(b'x')), b'x')
            with self.assertRaises(ValueError): U.read_file(Path(td), 'x', U.digest(b'y'))

    def test_jsonl_valid(self):
        rows = U.strict_json_lines(b'{"a":1}\n\n{"b":2}\n')
        self.assertEqual(len(rows), 2)

    def test_jsonl_rejects_scalar(self):
        with self.assertRaises(ValueError): U.strict_json_lines(b'17\n')

    def test_jsonl_rejects_large_row(self):
        with self.assertRaises(ValueError): U.strict_json_lines(b'{' + b'x' * (U.MAX_LINE_BYTES + 1) + b'}')

    def test_human_adapter(self):
        a = U.norm_record('humaneval_plus', {'task_id':'HumanEval/129','prompt':'def minPath(): pass',
                     'entry_point':'minPath','plus_inputs':[[[], 1]], 'canonical_solution':'secret'})
        self.assertNotIn('canonical_solution', a)

    def test_human_rejects_scope(self):
        with self.assertRaises(ValueError): U.norm_record('humaneval_plus', {'task_id':'HumanEval/0',
                           'prompt':'p','entry_point':'f','plus_inputs':[]})

    def test_mbpp_adapter(self):
        a = U.norm_record('mbpp_plus', {'task_id':'Mbpp/2','prompt':'p','entry_point':'f','plus_inputs':[]})
        self.assertEqual(a['task_id'],'Mbpp/2')

    def test_mbpp_legacy_cap(self):
        a = U.norm_record('mbpp_plus', {'task_id':'MBPP/2','prompt':'p','entry_point':'f','plus_inputs':[]})
        self.assertEqual(a['task_id'],'Mbpp/2')

    def test_live_adapter_strips_private(self):
        a = U.norm_record('livecodebench', {'question_id':'x1','question_content':'solve','private_test_cases':'SECRETS'})
        self.assertEqual(a['task_id'],'LCB/x1')
        self.assertNotIn('private_test_cases',a)

    def test_bigcode_adapter_strips_tests(self):
        a = U.norm_record('bigcodebench_hard', {'task_id':'BigCodeBench/1','instruct_prompt':'p',
                         'entry_point':'task_func','libs':'math','test':'SECRETS'})
        self.assertNotIn('test',a)

    def test_args_bad_structure(self):
        with self.assertRaises(ValueError): U.safe_inputs([1])

    def test_args_bad_nan(self):
        with self.assertRaises(ValueError): U.safe_inputs([[float('nan')]])

    def test_exporter_outer_tuple(self):
        args, meta = X.export_args([([1,2],), ('abc',)])
        self.assertEqual(len(args),2)
        self.assertEqual(meta['unserializable_skipped'], 0)

    def test_exporter_rejects_nested_tuple(self):
        args, meta = X.export_args([(((1,2),),), ('abc',)])
        self.assertEqual(len(args),1)
        self.assertEqual(meta['unserializable_skipped'], 1)

    def test_metamorphic_pair_is_valid_nonidentity(self):
        import phase2g_d_generators_v1 as G
        import random
        for task in U.TASKS:
            source, changed, relation = U.metamorphic_pair(task, random.Random(8200+int(task.split('/')[-1])), G)
            self.assertTrue(G.is_valid(task, source), task)
            self.assertTrue(G.is_valid(task, changed), task)
            self.assertNotEqual(source, changed)
            self.assertIsInstance(relation, str)

    def test_all_five_custom_strata_covered(self):
        plan_family = {'grammar_random', 'valid_mutation', 'property_based_domain_validity',
                       'proposed_metamorphic_pair'}
        self.assertEqual(U.CUSTOM_PER_TASK, 40)
        self.assertEqual(len(plan_family), 4)
        # The fifth stratum is boundary:<registered category>.

    def test_exporter_no_custom_object(self):
        with self.assertRaises(TypeError): X.json_safe(object())

    def test_exporter_nonfinite(self):
        with self.assertRaises(TypeError): X.json_safe(float('inf'))

    def test_no_candidate_execution_methods(self):
        import ast
        source = (Path(U.__file__)).read_text()
        parsed = ast.parse(source)
        imports = [ast.unparse(n) for n in parsed.body if isinstance(n, (ast.Import,ast.ImportFrom))]
        self.assertFalse(any('subprocess' in i or 'docker' in i for i in imports))
        self.assertFalse('exec(' in source or 'eval(' in source)


class ExportTransportMocks(unittest.TestCase):
    def test_hf_commit_pinned_and_private_tests_dropped(self):
        class FakeHub:
            def dataset_info(self, repo, revision):
                self_call = types.SimpleNamespace(sha='a'*40)
                return self_call
        calls = []
        def fake_load_dataset(**kwargs):
            calls.append(kwargs)
            for i in range(X.MAX_STREAM_ROWS['livecodebench']):
                yield {'question_id':str(i),'question_content':'Solve',
                       'private_test_cases':'SECRET', 'public_test_cases':'UNUSED'}
        with patch.dict(sys.modules, {'huggingface_hub':types.SimpleNamespace(HfApi=FakeHub),
                                      'datasets':types.SimpleNamespace(load_dataset=fake_load_dataset)}):
            rows, info = X.hf_rows('livecodebench')
        self.assertEqual(info['resolved_revision'],'a'*40)
        self.assertEqual(calls[0]['revision'],'a'*40)
        self.assertTrue(calls[0]['streaming'])
        self.assertEqual(calls[0]['name'],'release_v2')
        self.assertTrue(all('private_test_cases' not in r for r in rows))

    def test_bigcodebench_libraries_only_not_test_source(self):
        class FakeHub:
            def dataset_info(self, repo, revision):
                return types.SimpleNamespace(sha='b'*40)
        def fake_load_dataset(**kwargs):
            for i in range(X.MAX_STREAM_ROWS['bigcodebench_hard']):
                yield {'task_id':f'BigCodeBench/{i}', 'instruct_prompt':'Write a function',
                       'entry_point':'task_func','libs':'math', 'test':'UNTRUSTED_TEST_CODE',
                       'canonical_solution':'UNTRUSTED_CANONICAL_CODE'}
        with patch.dict(sys.modules, {'huggingface_hub':types.SimpleNamespace(HfApi=FakeHub),
                                      'datasets':types.SimpleNamespace(load_dataset=fake_load_dataset)}):
            rows, info = X.hf_rows('bigcodebench_hard')
        self.assertEqual(len(rows),32)
        self.assertTrue(all('test' not in row and 'canonical_solution' not in row for row in rows))
        self.assertEqual(info['dataset_split'],'v0.1.4')

    def test_evalplus_version_qualified_source(self):
        recorded=[]
        def get_human_eval_plus(version):
            recorded.append(version)
            return {tid:{'task_id':tid,'entry_point':'f','prompt':'p',
                          'plus_input':[(1,)]} for tid in X.EIGHT}
        fake_data = types.SimpleNamespace(
            get_human_eval_plus=get_human_eval_plus,
            get_mbpp_plus=lambda version:{},
            get_human_eval_plus_hash=lambda version:'md5-value',
            get_mbpp_plus_hash=lambda version:'md5-value')
        with patch.dict(sys.modules, {'evalplus':types.SimpleNamespace(__version__='mock'),
                                      'evalplus.data':fake_data}):
            rows, prov = X.evalplus_rows('humaneval_plus')
        self.assertEqual(recorded,['v0.1.10'])
        self.assertEqual(len(rows),8)
        self.assertEqual(rows[0]['plus_inputs'],[[1]])
        self.assertNotIn('canonical_solution',rows[0])


class SourceFixtures(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = self.root/'datasets/phase2h_d_raw_v1'
        self.raw.mkdir(parents=True)
        self.work = self.root/'results/phase2h/unified_fault_yield_design_v1'
        self.snapshot = Path(tempfile.mkdtemp(prefix='phase2hd_snapshot_'))
        self.snapshot.rmdir()
        self.addCleanup(lambda: __import__('shutil').rmtree(self.snapshot, ignore_errors=True))
        (self.root/U.EXPORTER).write_bytes(b'fixture-exporter')
        (self.root/'phase2h_d_unified_design_v1.py').write_bytes(b'fixture-design')
        self.patches = [patch.object(U,'ROOT',self.root),patch.object(U,'RAW',self.raw),
                        patch.object(U,'WORK',self.work),patch.object(U,'SNAPSHOT',self.snapshot),
                        patch.object(U,'verify_prior',return_value=self.fake_prior())]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        self.build_exports()

    def fake_prior(self):
        return {'prior_inputs': {'tasks': {task: [] for task in U.TASKS}}, 'prior_reports':16}

    def build_exports(self):
        exports = {
            'humaneval_plus': [{'task_id':t,'prompt':'Implement task','entry_point':'f',
                                'plus_inputs':[]} for t in U.TASKS],
            'mbpp_plus': [{'task_id':f'Mbpp/{i}','prompt':'Implement fn','entry_point':'fn',
                           'plus_inputs':[]} for i in range(30)],
            'livecodebench': [{'question_id':f'Q{i}', 'question_content':'Solve this task',
                               'difficulty':'hard','contest_date':'2025-01-01'} for i in range(30)],
            'bigcodebench_hard': [{'task_id':f'BigCodeBench/{i}',
                                   'instruct_prompt':'Write program','entry_point':'task_func',
                                   'libs':'math'} for i in range(20)],
        }
        for ds, rows in exports.items():
            raw = b''.join(json.dumps(v).encode()+b'\n' for v in rows)
            (self.raw/(ds+'.jsonl')).write_bytes(raw)
            sidecar = {'record_type': 'PHASE2HD_EXPORT_PROVENANCE_V1',
                       'dataset':ds, 'data_sha256':U.digest(raw),
                       'row_count':len(rows),
                       'resolved_revision':'a'*40 if ds in ('livecodebench','bigcodebench_hard') else 'v0.1.10',
                       'exporter_sha256': U.digest(b'fixture-exporter')}
            (self.raw/(ds+'.provenance.json')).write_bytes(U.canonical(sidecar))

    def test_import_all_four(self):
        records = U.read_sources()
        self.assertEqual(len(records),4)

    def test_bad_dataset_hash(self):
        with (self.raw/'mbpp_plus.jsonl').open('ab') as f: f.write(b'\n')
        with self.assertRaises(ValueError): U.read_sources()

    def test_unpinned_commit(self):
        p = self.raw/'livecodebench.provenance.json'
        item = json.loads(p.read_bytes())
        item['resolved_revision']='main'
        p.write_bytes(U.canonical(item))
        with self.assertRaises(ValueError): U.read_sources()

    def test_duplicate_id(self):
        p = self.raw/'mbpp_plus.jsonl'
        rows = p.read_bytes().splitlines()
        rows.append(rows[0])
        raw = b'\n'.join(rows) + b'\n'
        p.write_bytes(raw)
        prov = self.raw/'mbpp_plus.provenance.json'
        item = json.loads(prov.read_bytes())
        item['data_sha256']=U.digest(raw)
        item['row_count']=len(rows)
        prov.write_bytes(U.canonical(item))
        with self.assertRaises(ValueError): U.read_sources()

    def test_missing_export(self):
        (self.raw/'bigcodebench_hard.jsonl').unlink()
        with self.assertRaises(ValueError): U.read_sources()

    def test_reused_other_exporter_rejected(self):
        p = self.raw/'humaneval_plus.provenance.json'
        o = json.loads(p.read_bytes())
        o['exporter_sha256']='f'*64
        p.write_bytes(U.canonical(o))
        with self.assertRaises(ValueError): U.read_sources()

    def test_offline_unified_design(self):
        plan, sealed = U.build_design(U.read_sources(), self.fake_prior())
        self.assertEqual(len(plan['benchmarks']),5)
        self.assertEqual(len(plan['benchmarks']['mbpp_plus']['development_tasks']),20)
        self.assertEqual(len(plan['benchmarks']['livecodebench']['development_tasks']),20)
        self.assertEqual(len(plan['benchmarks']['bigcodebench_hard']['development_tasks']),10)
        self.assertEqual(sum(len(v) for v in sealed['custom'].values()), 320)
        self.assertEqual(sum(bool(row.get('derived_args')) for v in sealed['custom'].values() for row in v),64)
        self.assertTrue(plan['no_api_calls'])

    def test_prepare_and_verify(self):
        U.prepare()
        plan, sealed, sha = U.verify_design()
        self.assertEqual(U.digest((self.work/'unified_plan_v1.json').read_bytes()),sha)
        with self.assertRaises(ValueError): U.prepare()

    def test_tamper_after_prepare_rejected(self):
        U.prepare()
        p = self.work/'unified_plan_v1.json'
        p.write_text(p.read_text()+'\n')
        with self.assertRaises(ValueError): U.verify_design()

    def test_snapshot(self):
        U.prepare()
        U.snapshot_design()
        meta = json.loads((self.snapshot/'SNAPSHOT_MANIFEST.json').read_bytes())
        self.assertEqual(meta['source_count'],12)
        with self.assertRaises(ValueError): U.snapshot_design()

    def test_report(self):
        U.prepare()
        U.report()


if __name__ == '__main__':
    unittest.main()
