import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import phase2h_e3g_trusted_docker_smoke_v1 as E
import phase2h_e2_unified_v1 as V1


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.info={'e3f_snapshot_sha256':E.E3F_SNAPSHOT_SHA,
                   'pinned_image':E.IMAGE,
                   'image_id':'sha256:'+E.IMAGE.rsplit('sha256:',1)[1],
                   'validator_source_sha256':E.E3F.VALIDATOR_SHA,
                   'runtime_flags_static_count':19}

    def plan(self):
        with mock.patch.object(E,'script_sha',return_value='a'*64):
            return E.plan(self.info)

    def approval(self, flag=True):
        obj=E.authorization_template(self.plan())
        obj['owner_approves_docker_run']=flag
        obj['authorization_timestamp_utc']='2026-12-06T22:30:00Z'
        return obj

    def test_plan_no_reference_or_generated_execution(self):
        p=self.plan()
        self.assertFalse(p['candidate_execution_authorized'])
        self.assertFalse(p['official_canonical_execution_authorized'])
        self.assertFalse(p['evalplus_execution_authorized'])
        self.assertIsNone(p['semantic_fault_yield'])

    def test_auth_template_defaults_to_not_approved(self):
        self.assertFalse(E.authorization_template(self.plan())['owner_approves_docker_run'])

    def test_missing_approval_rejected(self):
        with self.assertRaisesRegex(ValueError,'NOT authorized'):
            E.validate_approval(E.canonical(self.approval(flag=False)),self.plan())

    def test_valid_approval_accepts_scope(self):
        obj=self.approval()
        self.assertEqual(E.validate_approval(E.canonical(obj),self.plan()),obj)

    def test_changed_script_pin_rejected(self):
        obj=self.approval();obj['e3g_runner_sha256']='b'*64
        with self.assertRaisesRegex(ValueError,'scope/pin mismatch'):
            E.validate_approval(E.canonical(obj),self.plan())

    def test_extra_authorization_key_rejected(self):
        obj=self.approval();obj['arbitrary_code']='x'
        with self.assertRaisesRegex(ValueError,'schema'):
            E.validate_approval(E.canonical(obj),self.plan())

    def test_candidate_execution_authorization_cannot_be_added(self):
        obj=self.approval();obj['candidate_execution_authorized']=True
        with self.assertRaisesRegex(ValueError,'scope/pin mismatch'):
            E.validate_approval(E.canonical(obj),self.plan())

    def test_wrong_case_scope_rejected(self):
        obj=self.approval();obj['approved_case_ids'].append('candidate')
        with self.assertRaisesRegex(ValueError,'scope/pin mismatch'):
            E.validate_approval(E.canonical(obj),self.plan())

    def test_invalid_timestamp_rejected(self):
        obj=self.approval();obj['authorization_timestamp_utc']='2026-14-88T10:12:00Z'
        with self.assertRaisesRegex(ValueError,'timestamp invalid'):
            E.validate_approval(E.canonical(obj),self.plan())

    def test_non_utc_timestamp_rejected(self):
        obj=self.approval();obj['authorization_timestamp_utc']='2026-12-06T14:30:00-08:00'
        with self.assertRaisesRegex(ValueError,'UTC ISO'):
            E.validate_approval(E.canonical(obj),self.plan())

    def test_approval_malformed_json_rejected(self):
        with self.assertRaisesRegex(ValueError,'valid JSON'):
            E.validate_approval(b'{',self.plan())


class DockerPolicyTests(unittest.TestCase):
    def test_exact_hardened_flags_and_no_mounts(self):
        argv=E.docker_command('correct','ph2h-e3g-correct-'+'a'*12)
        for item in ('--pull=never','--network=none','--read-only','--cap-drop=ALL',
                     '--security-opt=no-new-privileges:true','--memory=128m',
                     '--memory-swap=128m','--cpus=0.5','--user=65534:65534',
                     '--pids-limit=32','--ulimit=nofile=64:64'):
            self.assertIn(item,argv)
        for item in ('--privileged','-v','--mount','--device','--pid=host'):
            self.assertNotIn(item,argv)
        self.assertIn(E.IMAGE,argv)
        self.assertIn(E.CONTAINER_SCRIPT,argv)

    def test_reject_unrecognized_program(self):
        with self.assertRaisesRegex(ValueError,'Unrecognized'):
            E.docker_command('candidate','ph2h-e3g-correct-'+'a'*12)

    def test_reject_untrusted_name(self):
        with self.assertRaisesRegex(ValueError,'Unrecognized'):
            E.docker_command('correct','user-other-container')

    def test_cleanup_invalid_name_blocked(self):
        with self.assertRaisesRegex(ValueError,'Unsafe cleanup'):
            E.stop_container('random-container')

    def test_correct_response(self):
        self.assertEqual(E.classify('correct',0,'{"case":"correct","observed":42}')['status'],'EXPECTED_CORRECT')

    def test_wrong_control_is_marked_expected_incorrect(self):
        self.assertEqual(E.classify('incorrect',0,'{"case":"incorrect","observed":63}')['status'],'EXPECTED_INCORRECT')

    def test_wrong_actual_result_is_not_expected_correct(self):
        self.assertEqual(E.classify('correct',0,'{"case":"correct","observed":63}')['status'],'BAD_RESULT')

    def test_network_denial(self):
        self.assertEqual(E.classify('network_denied',0,'{"case":"network_denied","network_blocked":true}')['status'],
                         'EXPECTED_NETWORK_DENIAL')

    def test_network_allowed_is_bad(self):
        self.assertEqual(E.classify('network_denied',0,'{"case":"network_denied","network_blocked":false}')['status'],
                         'BAD_RESULT')

    def test_timeout_unexpected_success_is_bad(self):
        self.assertEqual(E.classify('timeout',0,'{"case":"timeout","observed":3}')['status'],'BAD_RESULT')

    def test_error_returncode_is_infrastructure_error(self):
        self.assertEqual(E.classify('correct',139,'{}')['status'],'INFRASTRUCTURE_ERROR')

    def test_malformed_output_is_infrastructure_error(self):
        self.assertEqual(E.classify('correct',0,'BAD')['status'],'INFRASTRUCTURE_ERROR')

    def test_unexpected_case_mismatch_is_infrastructure_error(self):
        self.assertEqual(E.classify('correct',0,'{"case":"incorrect"}')['status'],'INFRASTRUCTURE_ERROR')

    def test_timeout_cleanup_succeeds_without_semantic_claim(self):
        with mock.patch.object(E.subprocess,'run',side_effect=subprocess_timeout()) as run, \
             mock.patch.object(E,'stop_container',return_value={'container_absent_after_cleanup':True}) as cleanup:
            result=E.run_one('timeout')
        self.assertEqual(result['status'],'EXPECTED_TIMEOUT')
        self.assertEqual(run.call_count,1)
        self.assertEqual(cleanup.call_count,1)
        self.assertFalse(result['candidate_code_executed'])

    def test_timeout_cleanup_failure_is_infrastructure_error(self):
        with mock.patch.object(E.subprocess,'run',side_effect=subprocess_timeout()), \
             mock.patch.object(E,'stop_container',return_value={'container_absent_after_cleanup':False}):
            result=E.run_one('timeout')
        self.assertEqual(result['status'],'INFRASTRUCTURE_ERROR')

    def test_unexpected_docker_failure_is_not_a_fault(self):
        bad=mock.Mock(returncode=125,stdout='',stderr='Cannot connect to Docker')
        with mock.patch.object(E.subprocess,'run',return_value=bad):
            result=E.run_one('correct')
        self.assertEqual(result['status'],'INFRASTRUCTURE_ERROR')


def subprocess_timeout():
    import subprocess
    return subprocess.TimeoutExpired(cmd=['docker','run'],timeout=6)


class FrozenEvidenceTests(unittest.TestCase):
    def test_predecessor_rejects_drift(self):
        good={
          'plan_v1.json':E.canonical({'pinned_docker_image':E.IMAGE}),
          'runtime_audit_v1.json':E.canonical({
            'static_validator_contract':{
              'pinned_docker_image':E.IMAGE,
              'validator_source_sha256':E.E3F.VALIDATOR_SHA,
              'static_policy_flags_observed':[str(x) for x in range(19)],
              'guarded_execution_authorized':False},
            'local_docker_metadata':{'image_id':'sha256:'+E.IMAGE.rsplit('sha256:',1)[1],
                                     'exact_pinned_image_inspect_passed':True},
            'candidate_programs_executed':0})}
        with mock.patch.object(E.E3F,'verify',return_value=good), \
             mock.patch.object(E.V1,'verify_snapshot',return_value='wrong'), \
             self.assertRaisesRegex(ValueError,'snapshot SHA'):
            E.predecessor_check()

    def test_run_requires_independent_authorization_before_writes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            file=root/'approval.json'
            file.write_bytes(E.canonical(E.authorization_template({
                'e3g_runner_sha256':'a'*64})))
            with mock.patch.object(E,'predecessor_check',return_value={}), \
                 mock.patch.object(E,'script_sha',return_value='a'*64), \
                 mock.patch.object(E,'WORK',root/'work'), \
                 mock.patch.object(E,'SNAPSHOT',root/'snapshot'), \
                 mock.patch.object(E,'run_one') as runner:
                with self.assertRaisesRegex(ValueError,'NOT authorized'):
                    E.run_approved(file)
            runner.assert_not_called()
            self.assertFalse((root/'work').exists())

    def test_failure_stops_remaining_canaries_and_keeps_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td)
            root=td/'Research';root.mkdir()
            shutil.copy2(Path(E.__file__),root/E.RUNNER)
            work=root/'results/phase2h/e3g_trusted_docker_smoke_v1'
            snap=td/'ResearchEvidence/phase2h_e3g_trusted_docker_smoke_v1'
            fake={'e3f_snapshot_sha256':E.E3F_SNAPSHOT_SHA,'pinned_image':E.IMAGE}
            with mock.patch.object(E,'ROOT',root),mock.patch.object(V1,'ROOT',root), \
                 mock.patch.object(E,'WORK',work),mock.patch.object(E,'SNAPSHOT',snap), \
                 mock.patch.object(E,'predecessor_check',return_value=fake):
                p=E.plan(fake)
                auth=E.authorization_template(p)
                auth['owner_approves_docker_run']=True
                auth['authorization_timestamp_utc']='2026-12-06T22:30:00Z'
                approval=td/'owner-approval.json';approval.write_bytes(E.canonical(auth))
                with mock.patch.object(E,'run_one',return_value={'case_id':'correct','status':'INFRASTRUCTURE_ERROR'}) as docker:
                    E.run_approved(approval)
                    self.assertEqual(docker.call_count,1)
                data=json.loads(V1.safe_read(work,'summary_v1.json'))
                self.assertFalse(data['trusted_smoke_canaries_all_expected'])
                self.assertEqual(data['case_results']['timeout'],'NOT_ATTEMPTED')
                self.assertFalse((work/'reservation_timeout_v1.json').exists())
                E.review()

    def test_mock_snapshot_and_idempotence_without_docker(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td)
            root=td/'Research';root.mkdir()
            shutil.copy2(Path(E.__file__),root/E.RUNNER)
            work=root/'results/phase2h/e3g_trusted_docker_smoke_v1'
            snap=td/'ResearchEvidence/phase2h_e3g_trusted_docker_smoke_v1'
            fake={'e3f_snapshot_sha256':E.E3F_SNAPSHOT_SHA,'pinned_image':E.IMAGE}
            statuses=['EXPECTED_CORRECT','EXPECTED_INCORRECT','EXPECTED_NETWORK_DENIAL','EXPECTED_TIMEOUT']
            with mock.patch.object(E,'ROOT',root),mock.patch.object(V1,'ROOT',root), \
                 mock.patch.object(E,'WORK',work),mock.patch.object(E,'SNAPSHOT',snap), \
                 mock.patch.object(E,'predecessor_check',return_value=fake):
                p=E.plan(fake)
                obj=E.authorization_template(p)
                obj['owner_approves_docker_run']=True
                obj['authorization_timestamp_utc']='2026-12-06T22:30:00Z'
                approval=td/'owner-approval.json';approval.write_bytes(E.canonical(obj))
                fake_results=[{'case_id':c,'status':s,'candidate_code_executed':False} for c,s in zip(E.CASES,statuses)]
                with mock.patch.object(E,'run_one',side_effect=fake_results) as docker:
                    E.run_approved(approval)
                    docker.assert_has_calls([mock.call(x) for x in E.CASES])
                summary=json.loads(V1.safe_read(work,'summary_v1.json'))
                self.assertTrue(summary['trusted_smoke_canaries_all_expected'])
                E.review()
                with mock.patch.object(E,'run_one') as docker:
                    with self.assertRaisesRegex(ValueError,'exists'):
                        E.run_approved(approval)
                    docker.assert_not_called()
                (work/'summary_v1.json').write_text('{}')
                with self.assertRaises(ValueError):
                    E.review()


if __name__=='__main__':
    unittest.main()
