"""Full simulated E3B v1.1 offline evidence flow; no reference/candidate execution."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil

import phase2h_e3b_offline_bridge_v1_1 as B
from test_phase2h_e3b_offline_bridge_v1_1 import fixture


class OfflineIntegration(unittest.TestCase):
    def test_mocked_frozen_evidence_zero_case_snapshot_and_tamper(self):
        dplan, eplan, rows, staged = fixture()
        rows[0]['plus_inputs'] = []
        rows[7]['plus_inputs'] = []
        eplan['record_type'] = 'PHASE2H_E2_MULTIBENCHMARK_ACQUISITION_PLAN_V1'
        fake_e3a_plan = B.canonical({'offline_fixture': True})
        staged_jsonl = b''.join(json.dumps(x, sort_keys=True, separators=(',', ':')).encode() + b'\n' for x in staged)
        e3a_files = {'plan_v1.json': fake_e3a_plan,
                     'candidate_staging_v1.jsonl': staged_jsonl}
        original_verifier = B.V1.verify_snapshot

        def verify_mock(folder, kind, sha):
            if folder == B.E3A.SNAPSHOT:
                self.assertEqual(sha, B.sha(fake_e3a_plan))
                return B.E3A_SNAPSHOT_SHA
            return original_verifier(folder, kind, sha)

        with tempfile.TemporaryDirectory(prefix='e3b_zero_export_integration_') as td:
            project = Path(td) / 'project'
            project.mkdir()
            work = project / 'results/phase2h/e3b_offline_bridge_v1_1'
            e2work = project / 'results/phase2h/e2_unified_v1'
            e2work.mkdir(parents=True)
            (e2work / 'plan_v1.json').write_bytes(B.canonical(eplan))
            shutil.copy2(Path(B.__file__), project / B.RUNNER)
            snapshot = Path(td) / 'ResearchEvidence' / 'phase2h_e3b_offline_bridge_v1_1'
            snapshot.parent.mkdir()
            with patch.object(B, 'ROOT', project), patch.object(B, 'WORK', work), \
                 patch.object(B, 'SNAPSHOT', snapshot), patch.object(B.V1, 'ROOT', project), \
                 patch.object(B.V1, 'WORK', e2work), \
                 patch.object(B, 'E3A_PLAN_SHA', B.sha(fake_e3a_plan)), \
                 patch.object(B, 'D_PLAN_SHA', B.sha(B.canonical(dplan))), \
                 patch.object(B.E3A, 'verify', return_value=e3a_files), \
                 patch.object(B.D, 'verify_design', return_value=(dplan, None, 'not-used')), \
                 patch.object(B.D, 'read_sources', return_value={'mbpp_plus': {'records': rows}}), \
                 patch.object(B.V1, 'verify_snapshot', side_effect=verify_mock):
                with contextlib.redirect_stdout(io.StringIO()):
                    B.setup_all()
                    B.review()
                report = json.loads((work / 'official_oracle_readiness_v1_1.json').read_bytes())
                bridge = json.loads((work / 'mbpp_selected_plus_input_bridge_v1_1.json').read_bytes())
                self.assertEqual(report['mbpp_zero_export_case_task_ids'], ['Mbpp/1', 'Mbpp/8'])
                self.assertEqual(report['mbpp_selected_plus_input_cases'], 36)
                self.assertEqual(bridge['zero_case_task_count'], 2)
                self.assertEqual(sum(x['plus_case_count'] for x in bridge['cases']), 36)
                self.assertFalse(report['official_oracle_evidence_verified'])
                self.assertEqual(report['actual_semantic_checks_completed'], 0)
                self.assertIsNone(report['semantic_fault_yield'])
                self.assertEqual(len(list(work.iterdir())), 4)
                self.assertEqual(len(list(snapshot.rglob('*.*'))), 6)
                self.assertTrue((snapshot / 'SNAPSHOT_MANIFEST.json').is_file())
                with self.assertRaises(ValueError):
                    B.prepare()
                with (work / 'official_oracle_readiness_v1_1.json').open('ab') as fp:
                    fp.write(b' ')
                with self.assertRaises(ValueError):
                    B.verify()


if __name__ == '__main__':
    unittest.main()
