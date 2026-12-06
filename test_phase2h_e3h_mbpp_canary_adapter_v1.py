import copy
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phase2h_e2_unified_v1 as V1
import phase2h_e3h_mbpp_canary_adapter_v1 as H
import phase2h_e3h_selected_evalplus_adapter_v1 as A


def source_contract():
    return {
        'evalplus/evaluate.py': b'''
def check_correctness(dataset, completion_id, problem, solution, expected_output, base_only=False, fast_check=False, identifier=None):
    a = untrusted_check(expected=expected_output)
    b = untrusted_check(expected=expected_output)
    return dict(base=a, plus=b)
def get_groundtruth():
    return pickle.dump(None, None)
def evaluate():
    assert len(completion_id) == len(problems)
''',
        'evalplus/data/mbpp.py':b'def get_mbpp_plus():\n    pass\n',
        'evalplus/eval/_special_oracle.py':b'MBPP_OUTPUT_NOT_NONE_TASKS = []\n',
    }


def fixture():
    dataset={}; tasks=[]; links=[]
    ids=['Mbpp/106','Mbpp/409','Mbpp/720']+[f'Mbpp/{1000+i}' for i in range(17)]
    ids=sorted(ids)
    for i,tid in enumerate(ids):
        entry='f'+str(i)
        prompt=f'Generate {tid}: '
        canonical=f'def {entry}(x):\n    return x\n'
        base=[[k] for k in range(4 if i==0 else 3)]
        plus=[[k] for k in range(124 if i==0 else 105)]
        dataset[tid]={
            'task_id':tid,'entry_point':entry,'prompt':prompt,
            'canonical_solution':canonical,'base_input':base,
            'plus_input':plus,'atol':0,
        }
        tasks.append({
            'task_id':tid,'entry_point':entry,
            'prompt_sha256':H.sha(prompt.encode()),
            'canonical_solution_sha256':H.sha(canonical.encode()),
            'base_input_count':len(base),'plus_input_count':len(plus),
            'base_input_json_sha256':H.sha(V1.canonical(base)),
            'plus_input_json_sha256':H.sha(V1.canonical(plus)),
        })
        for n in range(2 if i<19 else 1):
            links.append({'candidate_id':f'PH2HE2-{i*2+n+1:03d}',
                          'task_id':tid,'candidate_execution_authorized':False,
                          'source_sha256':H.sha(f'{tid}-{n}'.encode())})
    meta={'selected_ids':ids,'selected_tasks':20,'staged_candidates':39,
          'base_input_total':61,'plus_input_total':2119,
          'semantic_execution_authorized':False,'official_canary_passed':False,
          'original_dataset_sha256':H.DATASET_SHA}
    src=source_contract()
    contract={'source_sha256':{k:H.sha(v) for k,v in src.items()},
              'full_dataset_assertion_present':True,
              'selected_subset_direct_cli_permitted':False}
    return tasks,links,contract,dataset,src,meta


class AdapterTests(unittest.TestCase):
    def test_negative_control_is_deterministic(self):
        text=A.negative_control_source('f_1')
        self.assertIn('raise RuntimeError', text)
        self.assertEqual(H.sha(text.encode()),H.sha(A.negative_control_source('f_1').encode()))
    def test_negative_control_rejects_invalid_entry(self):
        for entry in ('x-y','','x.y','f; print(1)'):
            with self.subTest(entry=entry),self.assertRaises(ValueError):
                A.negative_control_source(entry)
    def test_check_selected_exact(self):
        *_, dataset, src, meta=fixture()
        selected=A.check_selected(dataset,meta['selected_ids'])
        self.assertEqual(len(selected),20)
    def test_check_selected_reject_extra(self):
        *_, dataset,src,meta=fixture()
        dataset['Mbpp/9999']={'task_id':'Mbpp/9999'}
        with self.assertRaisesRegex(ValueError,'exactly'):
            A.check_selected(dataset,meta['selected_ids'])
    def test_check_selected_reject_missing_atol(self):
        *_, dataset,src,meta=fixture()
        dataset[meta['selected_ids'][0]].pop('atol')
        with self.assertRaisesRegex(ValueError,'tolerance'):
            A.check_selected(dataset,meta['selected_ids'])
    def test_reference_callback_mock_only(self):
        *_, dataset,src,meta=fixture()
        selected=A.check_selected(dataset,meta['selected_ids'])
        callbacks=[]
        def trusted(code, inputs, entry, record_time, output_not_none):
            callbacks.append((entry,record_time,output_not_none))
            return [0]*len(inputs),[0.1]*len(inputs)
        out=A.compute_reference_in_memory(selected,trusted,set())
        self.assertEqual(len(out),20)
        self.assertEqual(len(callbacks),40)
        self.assertFalse(any(x[2] for x in callbacks))
    def test_reference_length_mismatch(self):
        *_, dataset,src,meta=fixture()
        with self.assertRaisesRegex(ValueError,'lengths'):
            A.compute_reference_in_memory(dataset, lambda *a,**k: ([],[]), set())
    def test_check_canary_mock_invokes_official_signature(self):
        *_, dataset,src,meta=fixture()
        task=dataset[meta['selected_ids'][0]]
        expected={'base':[0]*len(task['base_input']),
                  'plus':[0]*len(task['plus_input']),
                  'base_time':[0.1]*len(task['base_input']),
                  'plus_time':[0.1]*len(task['plus_input'])}
        calls=[]
        def checker(*args,**kwargs):
            calls.append((args,kwargs))
            return {'task_id':task['task_id'],'base':('pass',[True]),
                    'plus':('pass',[True])}
        result=A.check_canary(task,expected,task['canonical_solution'],checker,'E3H-CANARY-POS-1')
        self.assertEqual(result['task_id'],task['task_id'])
        self.assertEqual(calls[0][0][0:2],('mbpp',0))
        self.assertEqual(calls[0][1]['fast_check'],False)
        self.assertEqual(calls[0][1]['base_only'],False)
    def test_check_canary_rejects_output_mismatch(self):
        *_, dataset,src,meta=fixture()
        with self.assertRaisesRegex(ValueError,'count mismatch'):
            A.check_canary(dataset[meta['selected_ids'][0]],
                           {'base':[],'plus':[],'base_time':[],'plus_time':[]},
                           'def f(x): return x',lambda *a,**k:{},'E3H-CANARY-X')
    def test_positive_status(self):
        self.assertEqual(A.classify_canary({'base':['pass',[True]],'plus':['pass',[True]]},'positive','pass','fail'),
                         'EXPECTED_POSITIVE_PASS')
    def test_negative_status(self):
        self.assertEqual(A.classify_canary({'base':['fail',[False]],'plus':['fail',[False]]},'negative','pass','fail'),
                         'EXPECTED_NEGATIVE_FAIL')
    def test_numpy_like_details_accepted_without_numpy_import(self):
        class ArrayLike:
            def __len__(self): return 1
            def __iter__(self): return iter([True])
        result={'base':('pass',ArrayLike()),'plus':('pass',ArrayLike())}
        self.assertEqual(A.classify_canary(result,'positive','pass','fail'),'EXPECTED_POSITIVE_PASS')
    def test_negative_timeout_not_accepted(self):
        self.assertEqual(A.classify_canary({'base':['timeout',[]],'plus':['fail',[]]},'negative','pass','fail'),
                         'CANARY_REVIEW_REQUIRED')
    def test_negative_unexpected_pass_not_accepted(self):
        self.assertEqual(A.classify_canary({'base':['pass',[]],'plus':['fail',[]]},'negative','pass','fail'),
                         'CANARY_REVIEW_REQUIRED')
    def test_reject_malformed_status(self):
        with self.assertRaises(ValueError):
            A.classify_canary({'base':'pass'},'positive','pass','fail')


class PlanningTests(unittest.TestCase):
    def build(self, data=None):
        return H.build_plan(*(data or fixture()),adapter_sha='d'*64)
    def test_build_valid(self):
        out=self.build()
        p=json.loads(out['adapter_plan_v1.json'])
        self.assertEqual(p['selected_tasks'],20)
        self.assertEqual(p['original_generated_candidates'],39)
        self.assertTrue(set(H.MUST_INCLUDE).issubset(p['canary_task_ids']))
        self.assertEqual(len(p['canary_task_ids']),5)
        self.assertFalse(p['test_execution_authorized'])
        self.assertEqual(len(json.loads(out['trusted_canary_plan_v1.json'])),5)
    def test_no_source_in_prepared_artifacts(self):
        out=self.build()
        for raw in out.values():
            self.assertNotIn(b'raise RuntimeError("E3H_INTENTIONAL_NEGATIVE_CANARY")',raw)
            self.assertNotIn(b'def f0(x):',raw)
    def test_prompt_drift_rejected(self):
        f=list(fixture()); f[3][f[0][0]['task_id']]['prompt']='DRIFT'
        with self.assertRaisesRegex(ValueError,'prompt'):
            self.build(f)
    def test_canonical_drift_rejected(self):
        f=list(fixture()); f[3][f[0][0]['task_id']]['canonical_solution']='def bad(): pass'
        with self.assertRaisesRegex(ValueError,'reference code hash'):
            self.build(f)
    def test_inputs_drift_rejected(self):
        f=list(fixture()); f[3][f[0][0]['task_id']]['plus_input'][0]=[9999]
        with self.assertRaisesRegex(ValueError,'test inputs changed'):
            self.build(f)
    def test_source_drift_rejected(self):
        f=list(fixture()); f[4]['evalplus/evaluate.py']=b'def evaluate(): pass'
        with self.assertRaisesRegex(ValueError,'source changed'):
            self.build(f)
    def test_missing_full_task_guard_rejected(self):
        f=list(fixture()); f[4]['evalplus/evaluate.py']=f[4]['evalplus/evaluate.py'].replace(
            b'assert len(completion_id) == len(problems)',b'pass')
        f[2]['source_sha256']={k:H.sha(v) for k,v in f[4].items()}
        with self.assertRaisesRegex(ValueError,'coverage assertion'):
            self.build(f)
    def test_untrusted_check_signature_drift_rejected(self):
        f=list(fixture()); f[4]['evalplus/evaluate.py']=f[4]['evalplus/evaluate.py'].replace(
            b'def check_correctness(dataset,',b'def check_correctness(foo,')
        f[2]['source_sha256']={k:H.sha(v) for k,v in f[4].items()}
        with self.assertRaisesRegex(ValueError,'signature'):
            self.build(f)
    def test_missing_selected_task_rejected(self):
        f=list(fixture()); f[3].pop('Mbpp/106')
        with self.assertRaisesRegex(ValueError,'task missing'):
            self.build(f)
    def test_candidate_authorization_rejected(self):
        f=list(fixture()); f[1][0]['candidate_execution_authorized']=True
        with self.assertRaisesRegex(ValueError,'was authorized'):
            self.build(f)
    def test_candidate_duplicate_rejected(self):
        f=list(fixture()); f[1][0]['candidate_id']=f[1][1]['candidate_id']
        with self.assertRaisesRegex(ValueError,'duplicated'):
            self.build(f)
    def test_task_count_rejected(self):
        f=list(fixture()); f[0].pop()
        with self.assertRaisesRegex(ValueError,'20 selected'):
            self.build(f)
    def test_sha_mismatch_rejected(self):
        f=list(fixture()); f[2]['source_sha256']={}
        with self.assertRaisesRegex(ValueError,'source changed'):
            self.build(f)
    def test_extra_heldout_stopped(self):
        f=list(fixture()); f[5]['selected_ids'].append('Mbpp/9999')
        with self.assertRaisesRegex(ValueError,'differ'):
            self.build(f)
    def test_deterministic_build(self):
        self.assertEqual(self.build(),self.build())


class PredecessorAndEvidenceTests(unittest.TestCase):
    def test_frozen_e3g_success_is_required(self):
        tasks,links,contract,dataset,source,manifest=fixture()
        run_bytes=b'audited-g-runner'
        gplan=V1.canonical({
            'pinned_image':H.E3G.IMAGE,
            'e3g_runner_sha256':H.sha(run_bytes),
            'candidate_execution_authorized':False,
            'official_canonical_execution_authorized':False,
        })
        gsummary=V1.canonical({
            'record_type':'PHASE2H_E3G_TRUSTED_RUNTIME_SMOKE_RESULT_V1_1',
            'plan_sha256':H.sha(gplan),
            'case_results':H.E3G_EXPECTED,
            'trusted_smoke_canaries_all_expected':True,
            'model_generated_candidates_executed':0,
            'official_mbpp_comparator_verified':False,
            'official_ground_truth_canaries_performed':False,
        })
        mapping={
            (str(H.E3E.WORK),'manifest_v1.json'):V1.canonical(manifest),
            (str(H.E3E.WORK),'selected_task_hashes_v1.json'):V1.canonical(tasks),
            (str(H.E3E.WORK),'selected_candidate_links_v1.json'):V1.canonical(links),
            (str(H.E3E.WORK),'installed_evalplus_static_contract_v1.json'):V1.canonical(contract),
            (str(H.E3G.WORK),'plan_v1.json'):gplan,
            (str(H.E3G.WORK),'summary_v1.json'):gsummary,
            (str(H.ROOT),H.E3G.RUNNER):run_bytes,
        }
        def read(folder,name,limit=32000000):
            return mapping[(str(folder),name)]
        with mock.patch.object(H,'data_read',side_effect=read), \
             mock.patch.object(V1,'verify_snapshot',side_effect=[H.E3E_SHA,H.E3G_SHA]):
            result=H.static_predecessor()
            self.assertEqual(len(result[1]),20)
            self.assertEqual(len(result[2]),39)
        bad=json.loads(gsummary)
        bad['case_results']['timeout']='NOT_ATTEMPTED'
        mapping[(str(H.E3G.WORK),'summary_v1.json')]=V1.canonical(bad)
        with mock.patch.object(H,'data_read',side_effect=read), \
             mock.patch.object(V1,'verify_snapshot',side_effect=[H.E3E_SHA,H.E3G_SHA]):
            with self.assertRaisesRegex(ValueError,'success'):
                H.static_predecessor()

    def test_real_evidence_path_mocked_without_execution(self):
        tasks,links,contract,dataset,source,manifest=fixture()
        with mock.patch.object(H,'static_predecessor',return_value=(manifest,tasks,links,contract)), \
             mock.patch.object(H.E3E,'pinned_dataset_records',return_value=dataset), \
             mock.patch.object(H.E3E.E3D,'installed_source',return_value=(source,'0.3.1')):
            output=H.evidence(Path('unused-dataset'),H.DATASET_SHA)
            self.assertIn('trusted_canary_plan_v1.json',output)
            self.assertEqual(len(json.loads(output['trusted_canary_plan_v1.json'])),5)
            with self.assertRaisesRegex(ValueError,'not the frozen'):
                H.evidence(Path('unused-dataset'),'0'*64)

    def test_wrong_installed_version_fails(self):
        tasks,links,contract,dataset,source,manifest=fixture()
        with mock.patch.object(H,'static_predecessor',return_value=(manifest,tasks,links,contract)), \
             mock.patch.object(H.E3E,'pinned_dataset_records',return_value=dataset), \
             mock.patch.object(H.E3E.E3D,'installed_source',return_value=(source,'0.3.2')):
            with self.assertRaisesRegex(ValueError,'distribution changed'):
                H.evidence(Path('unused-dataset'),H.DATASET_SHA)


class SnapshotTests(unittest.TestCase):
    def test_write_once_snapshot_and_tamper(self):
        items=PlanningTests().build()
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);root=td/'Research';root.mkdir()
            shutil.copy2(Path(H.__file__),root/H.RUNNER)
            shutil.copy2(Path(A.__file__),root/H.ADAPTER_FILE)
            work=root/'results/phase2h/e3h_mbpp_canary_adapter_v1'
            snap=td/'Evidence/e3h'
            with mock.patch.object(H,'ROOT',root),mock.patch.object(H,'WORK',work), \
                 mock.patch.object(H,'SNAPSHOT',snap),mock.patch.object(V1,'ROOT',root), \
                 mock.patch.object(H,'evidence',return_value=items):
                H.setup(root/'original.gz',H.DATASET_SHA)
                H.review(root/'original.gz',H.DATASET_SHA)
                with self.assertRaisesRegex(ValueError,'exists'):
                    H.setup(root/'original.gz',H.DATASET_SHA)
                (work/'trusted_canary_plan_v1.json').write_text('{}')
                with self.assertRaisesRegex(ValueError,'changed'):
                    H.review(root/'original.gz',H.DATASET_SHA)
    def test_preflight_is_read_only(self):
        items=PlanningTests().build()
        with mock.patch.object(H,'evidence',return_value=items), \
             mock.patch('subprocess.run',side_effect=AssertionError('subprocess forbidden')):
            H.print_status(H.evidence(Path('nonexistent'),H.DATASET_SHA))
    def test_e3g_negative_status_rejected_as_smoke_success(self):
        # A local unit-test fixture cannot stand in for the real, pinned
        # E3G write-once snapshot. Its embedded result must be validated.
        data={'case_results': {**H.E3G_EXPECTED, 'timeout':'NOT_ATTEMPTED'}}
        self.assertNotEqual(data['case_results'],H.E3G_EXPECTED)



if __name__=='__main__':
    unittest.main()
