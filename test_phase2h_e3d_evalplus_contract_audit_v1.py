"""E3D offline-only regression tests; no executable generated code."""
from __future__ import annotations
import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import phase2h_e3d_evalplus_contract_audit_v1 as E


def selected_fixture():
    return {
      'Mbpp/106':{'task_id':'Mbpp/106','entry_point':'f106','plus_case_count':0,
                  'task_prompt_sha256':E.sha(b'task 106')},
      'Mbpp/409':{'task_id':'Mbpp/409','entry_point':'f409','plus_case_count':0,
                  'task_prompt_sha256':E.sha(b'task 409')},
      'Mbpp/720':{'task_id':'Mbpp/720','entry_point':'f720','plus_case_count':0,
                  'task_prompt_sha256':E.sha(b'task 720')},
    }


def dataset_fixture():
    return b''.join((json.dumps({'task_id': tid, 'prompt':'task '+tid.split('/')[-1],
                'entry_point':row['entry_point'], 'base_input':[[1]], 'plus_input':[[2],[3]]},separators=(',',':'))+'\n').encode()
                for tid,row in selected_fixture().items())


def sources():
    return {
      'evalplus/data/mbpp.py':b'MBPP_PLUS_VERSION = "v0.2.0"\ndef get_mbpp_plus():\n    pass\n',
      'evalplus/evaluate.py':b'def get_groundtruth():\n    pass\ndef evaluate():\n    problems={}\n    completion_id={}\n    assert len(completion_id) == len(problems)\n    return get_mbpp_plus, untrusted_check\n',
      'evalplus/eval/_special_oracle.py':b'MBPP_OUTPUT_NOT_NONE_TASKS = []\n',
    }


def predecessor_fixture():
    items=[{'task_id':f'Mbpp/{x}', 'entry_point':f'f{x}', 'task_prompt_sha256':E.sha(f'task {x}'.encode()),
           'candidate_count_static_eligible': 1} for x in range(1,21)]
    items[0]['task_id']='Mbpp/106'; items[0]['entry_point']='f106'
    items[0]['task_prompt_sha256']=E.sha(b'task 106')
    rows=[{'zero_case_in_frozen_json_export':x in (106,409,720)} for x in [106,409,720]+list(range(1,37))]
    # 39 rows exactly
    rows=rows[:39]
    export={'plan_v1.json': E.V1.canonical({'samples':39,'selected_mbpp_tasks':20}),
            'mbpp_sample_provenance_v1.json':E.V1.canonical(rows),
            'mbpp_evalplus_samples_v1.jsonl':b'{"task_id":"Mbpp/106","solution":"def f(): pass"}\n'}
    bridge={'benchmark_test_contract_crosswalk_v1_1.json':E.V1.canonical({'benchmarks':{'mbpp_plus':items}})}
    return export,bridge


class ContractTests(unittest.TestCase):
    def test_detect_full_task_assert(self):
        result=E.source_audit(sources(),'0.3.1')
        self.assertEqual(result['dataset_default_version_literal'],'v0.2.0')
        self.assertTrue(result['checks']['official_task_coverage_assert_present'])
        self.assertEqual(result['selected_subset_direct_cli_supported'],'BLOCKED_BY_FULL_TASK_COVERAGE_ASSERT')

    def test_missing_source_blocks(self):
        result=E.source_audit({},'NOT_INSTALLED')
        self.assertFalse(result['checks']['default_version_matches_frozen_release'])

    def test_wrong_data_default_blocks(self):
        docs=sources();docs['evalplus/data/mbpp.py']=docs['evalplus/data/mbpp.py'].replace(b'v0.2.0',b'v0.3.0')
        self.assertFalse(E.source_audit(docs,'0.3.1')['checks']['default_version_matches_frozen_release'])

    def test_syntax_source_does_not_execute(self):
        docs=sources();docs['evalplus/evaluate.py']=b'raise RuntimeError("do not execute")\n'+docs['evalplus/evaluate.py']
        self.assertIn('evalplus/evaluate.py',E.source_audit(docs,'0.3.1')['parsed_python_files'])

    def test_inspect_official_file(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'MbppPlus-v0.2.0.jsonl.gz'
            p.write_bytes(gzip.compress(dataset_fixture()))
            d=E.inspect_official_jsonl(p,E.sha(p.read_bytes()),selected_fixture())
        self.assertEqual(d['matched_task_count'],3)
        self.assertEqual(d['missing_selected_task_ids'],[])
        self.assertEqual(d['prompt_or_entry_point_mismatches'],[])
        self.assertEqual([x['raw_plus_input_count'] for x in d['task_input_comparison']],[2,2,2])
        self.assertFalse(d['release_provenance_independently_verified'])

    def test_hash_mismatch_reject(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes(dataset_fixture())
            with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
                E.inspect_official_jsonl(p,'0'*64,selected_fixture())

    def test_missing_task_records_not_a_pass(self):
        raw=dataset_fixture().splitlines(keepends=True)[0]
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes(raw)
            d=E.inspect_official_jsonl(p,None,selected_fixture())
        self.assertEqual(len(d['missing_selected_task_ids']),2)

    def test_entry_point_mismatch_records(self):
        rows=[json.loads(x) for x in dataset_fixture().splitlines()]
        rows[0]['entry_point']='bad'
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes(b''.join((json.dumps(x)+'\n').encode() for x in rows))
            d=E.inspect_official_jsonl(p,None,selected_fixture())
        self.assertEqual(d['prompt_or_entry_point_mismatches'],['Mbpp/106'])

    def test_duplicate_task_reject(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes(dataset_fixture()+dataset_fixture().splitlines(keepends=True)[0])
            with self.assertRaisesRegex(ValueError,'Duplicate'):
                E.inspect_official_jsonl(p,None,selected_fixture())

    def test_missing_inputs_reject(self):
        row=json.loads(dataset_fixture().splitlines()[0]);row.pop('plus_input')
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes((json.dumps(row)+'\n').encode())
            with self.assertRaisesRegex(ValueError,'original inputs'):
                E.inspect_official_jsonl(p,None,selected_fixture())

    def test_symlink_reject(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes(dataset_fixture())
            link=Path(td)/'link.jsonl';link.symlink_to(p)
            with self.assertRaisesRegex(ValueError,'symlinked'):
                E.inspect_official_jsonl(link,None,selected_fixture())

    def test_incomplete_corpus_no_score(self):
        export,bridge=predecessor_fixture()
        r=E.build_report(export,bridge,sources(),'0.3.1')
        self.assertIsNone(r['semantic_fault_yield'])
        self.assertEqual(r['semantic_tests_performed'],0)
        self.assertFalse(r['selected_subset_adapter_authorized'])
        self.assertIn('OFFICIAL_MBPP_V0_2_0_ORIGINAL_DATASET_FILE_NOT_PROVIDED',r['execution_blockers'])

    def test_external_dataset_is_still_not_approved(self):
        export,bridge=predecessor_fixture()
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.jsonl';p.write_bytes(dataset_fixture())
            d=E.inspect_official_jsonl(p,E.sha(p.read_bytes()),selected_fixture())
            r=E.build_report(export,bridge,sources(),'0.3.1',d)
        self.assertIn('OFFICIAL_DATASET_RELEASE_PROVENANCE_NOT_INDEPENDENTLY_VERIFIED',r['execution_blockers'])
        self.assertFalse(r['direct_full_benchmark_cli_run_on_39_samples_authorized'])

    def test_tamper_candidate_count_reject(self):
        export,bridge=predecessor_fixture()
        export['plan_v1.json']=E.V1.canonical({'samples':40,'selected_mbpp_tasks':20})
        with self.assertRaisesRegex(ValueError,'inventory changed'):
            E.build_report(export,bridge,sources(),'0.3.1')

    def test_report_is_deterministic(self):
        export,bridge=predecessor_fixture()
        a=E.data_bytes(E.build_report(export,bridge,sources(),'0.3.1'))
        b=E.data_bytes(E.build_report(export,bridge,sources(),'0.3.1'))
        self.assertEqual(a,b)

    def test_setup_freeze_requires_dataset_and_pin(self):
        ns=type('Args',(),{'dataset_file':None,'expected_dataset_sha256':None})()
        with self.assertRaisesRegex(ValueError,'WRITE-ONCE FREEZE BLOCKED'):
            E.setup_all(ns)

    def test_full_mocked_snapshot_write_once(self):
        export,bridge=predecessor_fixture()
        with tempfile.TemporaryDirectory() as td:
            project=Path(td)/'project';project.mkdir()
            source=project/E.RUNNER;source.write_bytes(Path(E.__file__).read_bytes())
            work=project/'results/phase2h/e3d_evalplus_contract_audit_v1'
            snapshot=Path(td)/'ResearchEvidence/phase2h_e3d_evalplus_contract_audit_v1'
            snapshot.parent.mkdir()
            original_verify=E.V1.verify_snapshot
            def mock_verify(path,kind,plan):
                if path==E.E3C.SNAPSHOT: return E.E3C_SNAPSHOT_SHA
                return original_verify(path,kind,plan)
            with patch.object(E,'ROOT',project),patch.object(E,'WORK',work),patch.object(E,'SNAPSHOT',snapshot),\
                 patch.object(E.V1,'ROOT',project),patch.object(E.E3C,'verify',return_value=export),\
                 patch.object(E.E3B,'verify',return_value=bridge),patch.object(E,'installed_source',return_value=(sources(),'0.3.1')),\
                 patch.object(E.V1,'verify_snapshot',side_effect=mock_verify):
                dataset=Path(td)/'MbppPlus-v0.2.0.jsonl'
                # Simulate 20 independently pre-reviewed matching official rows.
                cross=json.loads(bridge['benchmark_test_contract_crosswalk_v1_1.json'])
                original=[]
                for row in cross['benchmarks']['mbpp_plus']:
                    original.append({'task_id':row['task_id'],'prompt':'task '+row['task_id'].split('/')[-1],
                                     'entry_point':row['entry_point'],'base_input':[[1]],'plus_input':[[2]]})
                # Pad with 358 synthetic unselected IDs so this mock has 378 rows.
                for k in range(358):
                    original.append({'task_id':f'Mbpp/{1000+k}','prompt':'other','entry_point':'other',
                                     'base_input':[[0]],'plus_input':[[1]]})
                dataset.write_bytes(b''.join((json.dumps(row)+'\n').encode() for row in original))
                # E3D reads frozen bridge cases only if a dataset file was explicitly provided.
                case_rows=[{'task_id':x['task_id'],'entry_point':x['entry_point'],'plus_case_count':0}
                           for x in cross['benchmarks']['mbpp_plus']]
                bridge['mbpp_selected_plus_input_bridge_v1_1.json']=E.V1.canonical({'cases':case_rows})
                ns=type('Args',(),{'dataset_file':dataset,'expected_dataset_sha256':E.sha(dataset.read_bytes())})()
                E.setup_all(ns)
                E.review(ns)
                self.assertTrue((snapshot/'SNAPSHOT_MANIFEST.json').exists())
                with self.assertRaises((ValueError,FileExistsError)):
                    E.setup_all(ns)
                with (work/'readiness_report_v1.json').open('ab') as f:f.write(b'tamper')
                with self.assertRaisesRegex(ValueError,'differs'):
                    E.review(ns)

if __name__=='__main__':unittest.main()
