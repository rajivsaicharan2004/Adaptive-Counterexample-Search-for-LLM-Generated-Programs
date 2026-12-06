"""Offline mock-only regression tests. Never run generated candidate code."""
import json
import io
import shutil
from contextlib import redirect_stdout
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import phase2h_e3_semantic_prep_v1 as M


def mocked_acquisition():
    cases=[]; tasks=[]; history=[]; sources={}
    for ds, task_count in [('mbpp_plus',20),('livecodebench',20),('bigcodebench_hard',10)]:
        for t in range(task_count):
            taskid=f'{ds}/task{t}'
            tasks.append({'dataset':ds,'task_id':taskid,'entry_point':None if ds=='livecodebench' else 'f'})
            for rep in (1,2):
                pos=len(cases)+1
                ident=f'PH2HE2-{pos:03d}'
                cases.append({'attempt_id':ident,'dataset':ds,'task_id':taskid,'replicate':rep})
                if ident in M.TIMED_OUT:
                    history.append({'attempt_id':ident,'dataset':ds,'status':'INDETERMINATE_TRANSPORT_TIMEOUT',
                                    'result_sha256': 'a'*64})
                    continue
                bad=ds=='bigcodebench_hard' and pos in (83,85,91,92,93,95)
                if bad:
                    source=b'not valid python (\n'
                    cat='SYNTAX_OR_ENCODING_ERROR'
                else:
                    source=b'def f():\n    return 9\n'
                    cat='PYTHON_SYNTAX_OK_IO_CONTRACT_UNCHECKED' if ds=='livecodebench' else 'STATIC_SHAPE_OK'
                static={'static_category':cat,'syntax_valid':not bad,'ast_sha256':None if bad else 'f'*64,
                        'extracted_sha256':M.digest(source)}
                sources[f'attempts/{ident}/source.raw.txt']=source
                history.append({'attempt_id':ident,'dataset':ds,'task_id':taskid,'status':'RECEIVED',
                         'result_sha256':'b'*64,'source_sha256':M.digest(source),'static_intake':static})
    return {'selected_tasks':tasks,'attempts':cases},history,sources


class OfflineMockTests(unittest.TestCase):
    def setUp(self):
        self.plan,self.history,self.sources=mocked_acquisition()
        self.file_read=lambda base,rel,*a,**kw: Path(M.ROOT/rel).read_bytes() if rel==M.RUNNER else self.sources[rel]

    def test_fixture_cohort(self):
        self.assertEqual(len(self.history),100)
        self.assertEqual(sum(x['status']=='RECEIVED' for x in self.history),98)

    def test_staging_is_jsonl_and_does_not_execute(self):
        with patch.object(M.V1,'safe_read',side_effect=self.file_read):
            files=M.build_outputs(self.plan,self.history)
        report=json.loads(files['readiness_report_v1.json'])
        self.assertEqual(report['static_intake_passed'],92)
        self.assertEqual(report['static_intake_failed'],6)
        self.assertEqual(report['unknown_timeouts'],list(M.TIMED_OUT))
        rows=[json.loads(x) for x in files['candidate_staging_v1.jsonl'].splitlines()]
        self.assertEqual(len(rows),92)
        self.assertTrue(all(x['semantic_execution_authorized'] is False for x in rows))
        self.assertEqual(rows[0]['source_code'],'def f():\n    return 9\n')
        self.assertFalse(any(x['candidate_id'] in M.TIMED_OUT for x in rows))
        self.assertEqual(len([x for x in rows if x['dataset']=='mbpp_plus']),40)
        self.assertEqual(len([x for x in rows if x['dataset']=='livecodebench']),40)
        self.assertEqual(len([x for x in rows if x['dataset']=='bigcodebench_hard']),12)
        self.assertEqual(report['per_benchmark']['bigcodebench_hard']['static_errors'],6)
        self.assertEqual(report['per_benchmark']['bigcodebench_hard']['unknown_timeouts'],2)

    def test_duplicate_ast_preserved_and_flagged(self):
        with patch.object(M.V1,'safe_read',side_effect=self.file_read):
            files=M.build_outputs(self.plan,self.history)
        entries=json.loads(files['candidate_inventory_v1.json'])
        self.assertEqual(entries[1]['same_task_ast_prior'],['PH2HE2-001'])
        self.assertFalse(entries[0]['same_task_ast_prior'])
        self.assertEqual(entries[83]['status'],'INDETERMINATE_TRANSPORT_TIMEOUT')
        self.assertEqual(entries[95]['status'],'INDETERMINATE_TRANSPORT_TIMEOUT')
        self.assertEqual(json.loads(files['readiness_report_v1.json'])['ast_repeat_count'],45)

    def test_tampered_case_id_rejected(self):
        self.history[2]['attempt_id']='PH2HE2-999'
        with patch.object(M.V1,'safe_read',side_effect=self.file_read):
            with self.assertRaisesRegex(ValueError,'sequence'):
                M.build_outputs(self.plan,self.history)

    def test_tampered_source_rejected(self):
        k='attempts/PH2HE2-001/source.raw.txt'
        self.sources[k]=b'def f(): return 10\n'
        def fake_reader(base,rel,expected=None,**kw):
            raw=self.sources[rel]
            if expected is not None and M.digest(raw)!=expected:
                raise ValueError('SHA mismatch')
            return raw
        with patch.object(M.V1,'safe_read',side_effect=fake_reader):
            with self.assertRaisesRegex(ValueError,'SHA mismatch'):
                M.build_outputs(self.plan,self.history)

    def test_unexpected_timeout_rejected(self):
        self.history[0]['status']='INDETERMINATE_TRANSPORT_TIMEOUT'
        with self.assertRaisesRegex(ValueError,'outside preserved'):
            M.build_outputs(self.plan,self.history)

    def test_new_status_rejected(self):
        self.history[0]['status']='API_ERROR'
        with self.assertRaisesRegex(ValueError,'Unexpected completed status'):
            M.build_outputs(self.plan,self.history)

    def test_invalid_syntax_category_rejected(self):
        self.history[0]['static_intake']['static_category']='FAKE_STATUS'
        with self.assertRaisesRegex(ValueError,'Invalid E2 static'):
            M.build_outputs(self.plan,self.history)

    def test_bad_extract_sha_rejected(self):
        self.history[0]['static_intake']['extracted_sha256']='0'*64
        with patch.object(M.V1,'safe_read',side_effect=self.file_read):
            with self.assertRaisesRegex(ValueError,'extraction digest'):
                M.build_outputs(self.plan,self.history)

    def test_context_rejects_wrong_plan(self):
        with patch.object(M.R12,'ledger',return_value=(self.plan,'0'*64,M.E2_AUTH_SHA,self.history,None)),\
             patch.object(M.V1,'safe_read',return_value=b''),\
             patch.object(M.V1,'verify_snapshot',return_value=M.E2_SNAPSHOT_SHA):
            with self.assertRaisesRegex(ValueError,'identity'):
                M.audited_context()

    def test_context_rejects_wrong_snapshot(self):
        with patch.object(M.R12,'ledger',return_value=(self.plan,M.E2_PLAN_SHA,M.E2_AUTH_SHA,self.history,None)),\
             patch.object(M.V1,'safe_read',return_value=b''),\
             patch.object(M.V1,'verify_snapshot',return_value='0'*64):
            with self.assertRaisesRegex(ValueError,'snapshot'):
                M.audited_context()

    def test_context_accepts_exact_mock(self):
        with patch.object(M.R12,'ledger',return_value=(self.plan,M.E2_PLAN_SHA,M.E2_AUTH_SHA,self.history,None)),\
             patch.object(M.V1,'safe_read',return_value=b''),\
             patch.object(M.V1,'verify_snapshot',return_value=M.E2_SNAPSHOT_SHA):
            plan,hist=M.audited_context()
        self.assertEqual(len(hist),100)

    def test_context_rejects_unresolved_pending(self):
        with patch.object(M.R12,'ledger',return_value=(self.plan,M.E2_PLAN_SHA,M.E2_AUTH_SHA,self.history,'PH2HE2-096')),\
             patch.object(M.V1,'safe_read',return_value=b''),\
             patch.object(M.V1,'verify_snapshot',return_value=M.E2_SNAPSHOT_SHA):
            with self.assertRaisesRegex(ValueError,'identity'):
                M.audited_context()

    def test_write_once_and_verify(self):
        fake={'plan_v1.json':b'{"ok": 1}', 'candidate_inventory_v1.json':b'[]',
              'candidate_staging_v1.jsonl':b'', 'readiness_report_v1.json':b'{}'}
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)/'work'
            with patch.object(M,'WORK',base),patch.object(M,'prepared_files',return_value=fake):
                M.prepare()
                self.assertEqual(M.verify(),fake)
                with self.assertRaisesRegex(ValueError,'Destination exists'):
                    M.prepare()
                (base/'plan_v1.json').write_text('changed')
                with self.assertRaisesRegex(ValueError,'changed'):
                    M.verify()

    def test_static_no_execution_flag(self):
        with patch.object(M.V1,'safe_read',side_effect=self.file_read):
            result=M.build_outputs(self.plan,self.history)
        plan=json.loads(result['plan_v1.json'])
        self.assertTrue(plan['no_candidate_execution'])
        self.assertTrue(plan['no_oracle_execution'])
        self.assertTrue(plan['further_approval_required_for_any_code_execution'])
        self.assertEqual(json.loads(result['readiness_report_v1.json'])['confirmed_semantic_faults'],None)

    def test_benchmark_scope(self):
        with patch.object(M.V1,'safe_read',side_effect=self.file_read):
            result=M.build_outputs(self.plan,self.history)
        report=json.loads(result['readiness_report_v1.json'])
        for ds, data in report['per_benchmark'].items():
            self.assertFalse(data['official_test_evidence_pinned'])
            self.assertFalse(data['candidate_execution_authorized'])
            self.assertTrue(len(data['requirements_for_validated_semantic_testing'])>=3)

    def test_full_offline_setup_and_frozen_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'project'
            root.mkdir()
            shutil.copyfile(M.ROOT/M.RUNNER, root/M.RUNNER)
            e2work=root/'results/phase2h/e2_unified_v1'
            e3work=root/'results/phase2h/e3_semantic_prep_v1'
            for rel, raw in self.sources.items():
                path=e2work/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(raw)
            evidence=Path(temp)/'snapshot'
            with patch.object(M,'ROOT',root), patch.object(M.V1,'ROOT',root), \
                 patch.object(M.V1,'WORK',e2work), patch.object(M,'WORK',e3work), \
                 patch.object(M,'SNAPSHOT',evidence), \
                 patch.object(M,'audited_context',return_value=(self.plan,self.history)):
                with redirect_stdout(io.StringIO()) as output:
                    M.setup_all()
                self.assertIn('OFFLINE PREPARATION: COMPLETE',output.getvalue())
                self.assertTrue((evidence/'SNAPSHOT_MANIFEST.json').is_file())
                self.assertEqual(M.verify()['plan_v1.json'],(e3work/'plan_v1.json').read_bytes())
                manifest=json.loads((evidence/'SNAPSHOT_MANIFEST.json').read_text())
                self.assertEqual(manifest['source_count'],5)
                self.assertEqual(manifest['record_type'],'PHASE2H_E3A_SEMANTIC_PREP_SNAPSHOT_V1')
                with self.assertRaisesRegex(ValueError,'Destination exists'):
                    M.prepare()

    def test_preflight_never_writes(self):
        fake={'plan_v1.json':M.canon({'record_type':'dummy'}),
              'readiness_report_v1.json':M.canon({'responses_received':98,
                'static_intake_passed':92,'static_intake_failed':6,'ast_repeat_count':0})}
        with tempfile.TemporaryDirectory() as temp:
            missing=Path(temp)/'absent'
            with patch.object(M,'WORK',missing),patch.object(M,'prepared_files',return_value=fake), \
                 redirect_stdout(io.StringIO()):
                M.preflight()
            self.assertFalse(missing.exists())


if __name__=='__main__':
    unittest.main()
