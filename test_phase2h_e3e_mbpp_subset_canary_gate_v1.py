import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import phase2h_e2_unified_v1 as V1

import phase2h_e3e_mbpp_subset_canary_gate_v1 as E


def srcs():
    return {
      'evalplus/evaluate.py':b'def check_correctness():\n    untrusted_check()\ndef get_groundtruth():\n    trusted_exec()\ndef evaluate():\n    assert len(completion_id)==len(problems)\n',
      'evalplus/data/mbpp.py':b'def get_mbpp_plus():\n    pass\n',
      'evalplus/eval/_special_oracle.py':b'MBPP_OUTPUT_NOT_NONE_TASKS = []\n',
    }


def fixture():
    tasks=[]; data={}; samples=[]; provenance=[]; comparison=[]
    for i in range(20):
        tid=f'Mbpp/{100+i}'; prompt='Prompt '+tid; entry='f'+str(i)
        row={'task_id':tid,'prompt':prompt,'entry_point':entry,
             'base_input':[[1]],'plus_input':[[1],[2]],'canonical_solution':'def '+entry+'(x): return x'}
        data[tid]=row
        tasks.append({'task_id':tid,'entry_point':entry,'task_prompt_sha256':E.digest(prompt.encode())})
        comparison.append({'task_id':tid,'raw_base_input_count':1,'raw_plus_input_count':2})
    for i in range(39):
        tid=f'Mbpp/{100+(i%20)}'; code=f'def f{i}(x):return x'
        samples.append({'task_id':tid,'solution':code})
        provenance.append({'sample_row':i+1,'task_id':tid,'candidate_id':'PH2HE2-'+str(i+1).zfill(3),
                           'solution_sha256':E.digest(code.encode()),'candidate_execution_authorized':False})
    report={'record_type':'PHASE2H_E3D_EVALPLUS_OFFLINE_CONTRACT_AUDIT_V1',
            'supplied_official_dataset_audit':{
                'file_sha256':E.EXPECTED_DATASET_SHA,'raw_record_count':378,'matched_task_count':20,
                'missing_selected_task_ids':[],'prompt_or_entry_point_mismatches':[],
                'task_input_comparison':comparison}}
    return data,tasks,samples,provenance,report

class PureGateTests(unittest.TestCase):
    def test_contract_present(self):
        r=E.official_contract_ast(srcs())
        self.assertTrue(r['full_dataset_assertion_present'])
        self.assertFalse(r['selected_subset_direct_cli_permitted'])
    def test_contract_missing_untrusted_check_fails(self):
        s=srcs();s['evalplus/evaluate.py']=s['evalplus/evaluate.py'].replace(b'untrusted_check',b'wrong_check')
        with self.assertRaisesRegex(ValueError,'interfaces changed'):
            E.official_contract_ast(s)
    def test_contract_missing_coverage_assert_fails(self):
        s=srcs();s['evalplus/evaluate.py']=s['evalplus/evaluate.py'].replace(b'assert len(completion_id)==len(problems)',b'pass')
        with self.assertRaisesRegex(ValueError,'coverage guard'):
            E.official_contract_ast(s)
    def test_contract_source_missing_fails(self):
        with self.assertRaises(ValueError): E.official_contract_ast({})
    def test_build_valid(self):
        output=E.build_plan(*fixture()[:4],srcs(),fixture()[4])
        m=json.loads(output['manifest_v1.json'])
        self.assertEqual(m['selected_tasks'],20)
        self.assertEqual(m['staged_candidates'],39)
        self.assertEqual(m['base_input_total'],20)
        self.assertEqual(m['plus_input_total'],40)
        self.assertFalse(m['semantic_execution_authorized'])
        self.assertEqual(len(json.loads(output['selected_candidate_links_v1.json'])),39)
        self.assertNotIn(b'def f0',output['selected_task_hashes_v1.json'])
    def test_reject_changed_prompt(self):
        data,tasks,samples,prov,report=fixture()
        data['Mbpp/100']['prompt']='modified'
        with self.assertRaisesRegex(ValueError,'identity drift'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_reject_changed_e3d_count(self):
        data,tasks,samples,prov,report=fixture()
        report['supplied_official_dataset_audit']['task_input_comparison'][0]['raw_plus_input_count']=999
        with self.assertRaisesRegex(ValueError,'test counts changed'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_reject_duplicate_task(self):
        data,tasks,samples,prov,report=fixture()
        tasks[1]['task_id']=tasks[0]['task_id']
        with self.assertRaisesRegex(ValueError,'coverage'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_reject_missing_plus_inputs(self):
        data,tasks,samples,prov,report=fixture()
        data['Mbpp/100']['plus_input']=[]
        with self.assertRaisesRegex(ValueError,'test counts changed'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_reject_candidate_code_change(self):
        data,tasks,samples,prov,report=fixture()
        samples[0]['solution']='bad code'
        with self.assertRaisesRegex(ValueError,'source mismatch'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_reject_candidate_approval(self):
        data,tasks,samples,prov,report=fixture()
        prov[0]['candidate_execution_authorized']=True
        with self.assertRaisesRegex(ValueError,'unauthorized candidate'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_reject_report_hash(self):
        data,tasks,samples,prov,report=fixture()
        report['supplied_official_dataset_audit']['file_sha256']='b'*64
        with self.assertRaisesRegex(ValueError,'not ready'):
            E.build_plan(data,tasks,samples,prov,srcs(),report)
    def test_dataset_parser_hash_and_378(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.gz'
            raw=gzip.compress(b''.join(json.dumps({'task_id':f'Mbpp/{i}'}).encode()+b'\n' for i in range(378)))
            p.write_bytes(raw)
            with patch.object(E,'EXPECTED_DATASET_SHA',hashlib.sha256(raw).hexdigest()):
                rows=E.pinned_dataset_records(p,hashlib.sha256(raw).hexdigest())
                self.assertEqual(len(rows),378)
                with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
                    E.pinned_dataset_records(p,'0'*64)
    def test_dataset_parser_reject_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.gz'
            raw=gzip.compress(b''.join(json.dumps({'task_id':'same'}).encode()+b'\n' for _ in range(378)))
            p.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'Repeated task'):
                E.pinned_dataset_records(p,E.digest(raw))
    def test_write_once_snapshot_then_detect_tamper(self):
        items=E.build_plan(*fixture()[:4],srcs(),fixture()[4])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project'
            root.mkdir()
            (root/E.RUNNER).write_bytes((E.ROOT/E.RUNNER).read_bytes())
            args=SimpleNamespace(dataset_file=root/'original.gz',expected_dataset_sha256=E.EXPECTED_DATASET_SHA)
            with patch.object(E,'ROOT',root), patch.object(V1,'ROOT',root), patch.object(E,'WORK',root/'results/phase2h/e3e_mbpp_subset_canary_gate_v1'), patch.object(E,'SNAPSHOT',Path(d)/'frozen'), patch.object(E,'evidence',return_value=items):
                E.prepare(args)
                E.snapshot(args)
                actual=V1.verify_snapshot(E.SNAPSHOT,E.KIND,E.digest(items['manifest_v1.json']))
                self.assertEqual(len(actual),64)
                E.review(args)
                with self.assertRaises(Exception):
                    E.prepare(args)
                (E.WORK/'selected_task_hashes_v1.json').write_bytes(b'tampered')
                with self.assertRaisesRegex(ValueError,'changed'):
                    E.verify(args)

    def test_hash_only_no_generated_code(self):
        output=E.build_plan(*fixture()[:4],srcs(),fixture()[4])
        for raw in output.values():
            self.assertNotIn(b'def f0',raw)
            self.assertNotIn(b'canonical_solution\"',raw)

if __name__=='__main__': unittest.main()
