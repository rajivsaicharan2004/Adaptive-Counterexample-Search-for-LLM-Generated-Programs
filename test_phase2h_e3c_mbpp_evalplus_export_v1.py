"""Offline tests for sample staging; never execute candidate source or oracle code."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import phase2h_e3c_mbpp_evalplus_export_v1 as T


def fixture():
    cases = [{'task_id': f'Mbpp/{i}', 'entry_point': f'f{i}', 'plus_case_count': (0 if i in (106, 409, 720) else (94 if i == 1 else 0))} for i in [1,106,409,720,*range(2,18)]]
    # for fixture-only build assign 1598 across 17 nonzero task IDs
    ids = [r['task_id'] for r in cases if r['task_id'] not in T.EXPECTED_ZERO]
    for r in cases:
        r['plus_case_count'] = 0 if r['task_id'] in T.EXPECTED_ZERO else 94
    cases[0]['plus_case_count'] += (1598 - 17*94)
    cross = {'benchmarks': {'mbpp_plus': [{'task_id': r['task_id'], 'candidate_count_static_eligible': (1 if idx < 19 else 20), 'official_test_contract_verified': False} for idx,r in enumerate(cases)]}}
    # 19 tasks 1 sample, one task 20 samples = 39 samples
    stage, inv = [], []
    for pos in range(1, 101):
        inv.append({'attempt_id': f'PH2HE2-{pos:03d}', 'task_id': 'not_selected', 'dataset': 'other'})
    n=0
    for c in cross['benchmarks']['mbpp_plus']:
        for _ in range(c['candidate_count_static_eligible']):
            n+=1
            source = f'def {next(r["entry_point"] for r in cases if r["task_id"] == c["task_id"])}(): return {n}\n'
            ident=f'PH2HE2-{n:03d}'
            raw=source.encode()
            stage.append({'dataset':'mbpp_plus','task_id':c['task_id'],'candidate_id':ident,'entry_point':next(r['entry_point'] for r in cases if r['task_id']==c['task_id']),
                          'development_only':True,'semantic_execution_authorized':False,'source_code':source,'extracted_sha256':T.sha(raw)})
            inv[n-1]={'attempt_id':ident,'dataset':'mbpp_plus','task_id':c['task_id'],'eligible_for_future_protocol_review':True,'extracted_sha256':T.sha(raw),'ast_sha256':T.sha(raw),'same_task_ast_prior':[]}
    for k in range(40, 93):
        stage.append({'dataset': 'livecodebench' if k < 80 else 'bigcodebench_hard',
                      'candidate_id': f'PH2HE2-{k:03d}', 'task_id': f'other-{k}'})
    bridge = {'record_type':'PHASE2H_E3B_SELECTED_MBPP_INPUT_BRIDGE_V1_1', 'zero_case_task_ids':list(T.EXPECTED_ZERO),'cases':cases}
    return bridge,cross,stage,inv


class ExportTests(unittest.TestCase):
    def test_realistic_fixture(self):
        b,c,s,i=fixture()
        out=T.build_export(b,c,s,i)
        self.assertEqual(set(out),{'mbpp_evalplus_samples_v1.jsonl','mbpp_sample_provenance_v1.json','plan_v1.json'})
        samples=[json.loads(x) for x in out['mbpp_evalplus_samples_v1.jsonl'].splitlines()]
        self.assertEqual(len(samples),39)
        self.assertEqual(samples[0]['solution'],s[0]['source_code'])
        self.assertEqual(set(samples[0]),{'task_id','solution'})
        self.assertEqual(json.loads(out['plan_v1.json'])['semantic_tests_completed'],0)
        self.assertEqual(json.loads(out['plan_v1.json'])['candidate_execution_authorized'],False)

    def test_bad_zero_case_list_fails(self):
        b,c,s,i=fixture(); b['zero_case_task_ids']=['Mbpp/1']
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_missing_case_fails(self):
        b,c,s,i=fixture(); b['cases'].pop()
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_wrong_case_count_fails(self):
        b,c,s,i=fixture(); b['cases'][0]['plus_case_count']+=1
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_candidate_tamper_fails(self):
        b,c,s,i=fixture(); s[0]['source_code']='def hacked(): pass\n'
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_candidate_authorization_tamper_fails(self):
        b,c,s,i=fixture(); s[0]['semantic_execution_authorized']=True
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_extra_candidate_fails(self):
        b,c,s,i=fixture(); s.append(s[0].copy())
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_crosswalk_count_fails(self):
        b,c,s,i=fixture(); c['benchmarks']['mbpp_plus'][0]['candidate_count_static_eligible']+=1
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_missing_inventory_id_fails(self):
        b,c,s,i=fixture(); i[0]['attempt_id']='PH2HE2-999'
        with self.assertRaises(ValueError): T.build_export(b,c,s,i)

    def test_work_write_once_and_tamper(self):
        b,c,s,i=fixture(); data=T.build_export(b,c,s,i)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            T.V1.new_dir(p/'work')
            for name,raw in data.items():T.V1.write_once(p/'work'/name,raw)
            with self.assertRaises((ValueError, FileExistsError)):T.V1.write_once(p/'work'/'plan_v1.json',b'overwritten')
            self.assertEqual(T.V1.safe_read(p/'work','plan_v1.json'),data['plan_v1.json'])
            with open(p/'work'/'plan_v1.json','ab') as f:f.write(b'tamper')
            self.assertNotEqual(T.V1.safe_read(p/'work','plan_v1.json'),data['plan_v1.json'])

    def test_no_import_or_exec_source_in_export(self):
        b,c,s,i=fixture(); s[0]['source_code']='__import__("os").system("touch /tmp/UNSAFE")\n'; raw=s[0]['source_code'].encode()
        s[0]['extracted_sha256']=T.sha(raw); i[0]['extracted_sha256']=T.sha(raw)
        out=T.build_export(b,c,s,i)
        self.assertIn(b'__import__',out['mbpp_evalplus_samples_v1.jsonl'])

if __name__=='__main__':unittest.main()

class IntegrationTests(unittest.TestCase):
    def test_complete_mocked_write_once_snapshot_chain(self):
        import contextlib
        import io
        import shutil
        b, c, s, i = fixture()
        e3b_files = {
            'mbpp_selected_plus_input_bridge_v1_1.json': T.canon(b),
            'benchmark_test_contract_crosswalk_v1_1.json': T.canon(c),
            'plan_v1.json': T.canon({'mock_plan': True}),
        }
        e3a_files = {'candidate_staging_v1.jsonl': b''.join(T.jsonline(x) for x in s),
                     'candidate_inventory_v1.json': T.canon(i)}
        with tempfile.TemporaryDirectory(prefix='e3c_offline_integration_') as td:
            project = Path(td) / 'project'; project.mkdir()
            shutil.copy2(Path(T.__file__), project / T.RUNNER)
            output = project / 'results/phase2h/e3c_mbpp_evalplus_export_v1'
            snap = Path(td) / 'ResearchEvidence' / 'phase2h_e3c_mbpp_evalplus_export_v1'
            snap.parent.mkdir()
            real_verify = T.V1.verify_snapshot
            def verify_mock(path, kind, plan):
                if path == T.E3B.SNAPSHOT:
                    self.assertEqual(plan,T.sha(e3b_files['plan_v1.json']))
                    return T.E3B_SNAPSHOT_SHA
                if path == T.E3A.SNAPSHOT:
                    self.assertEqual(plan,T.E3B.E3A_PLAN_SHA)
                    return T.E3A_SNAPSHOT_SHA
                if path == snap:
                    return real_verify(path, kind, plan)
                raise ValueError('Wrong snapshot')
            with patch.object(T,'ROOT',project),patch.object(T,'WORK',output),patch.object(T,'SNAPSHOT',snap),patch.object(T.V1,'ROOT',project),\
                 patch.object(T.E3B,'verify',return_value=e3b_files),\
                 patch.object(T.E3A,'verify',return_value=e3a_files),\
                 patch.object(T.E3B,'staging_records',return_value=s),\
                 patch.object(T.V1,'verify_snapshot',side_effect=verify_mock):
                with contextlib.redirect_stdout(io.StringIO()):
                    T.setup_all()
                    T.review()
                self.assertEqual({f.name for f in output.iterdir()},
                    {'mbpp_evalplus_samples_v1.jsonl','mbpp_sample_provenance_v1.json','plan_v1.json'})
                self.assertTrue((snap/'SNAPSHOT_MANIFEST.json').is_file())
                self.assertEqual(len(list((snap/'results/phase2h/e3c_mbpp_evalplus_export_v1').iterdir())),3)
                with self.assertRaises((ValueError,FileExistsError)):
                    T.prepare()
                with (output/'plan_v1.json').open('ab') as f:f.write(b'tamper')
                with self.assertRaises(ValueError):T.verify()
