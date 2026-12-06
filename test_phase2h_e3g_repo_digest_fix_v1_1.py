"""Regression tests for fail-closed digest reference normalization (mock Docker only)."""
import json
import unittest
from unittest import mock
import phase2h_e3g_trusted_docker_smoke_v1_1 as E


class DockerDigestChecks(unittest.TestCase):
    def setUp(self):
        self.info={'OSType':'linux','Architecture':'aarch64',
                   'SecurityOptions':['name=seccomp,profile=builtin']}
        self.image={'Id':E.IMAGE_ID,'RepoDigests':[E.IMAGE],
                    'Os':'linux','Architecture':'arm64'}

    def test_image_reference_matches_user_diagnostics(self):
        self.assertEqual(E.IMAGE,'python@'+E.IMAGE_ID)
        self.assertNotEqual(E.IMAGE,E.FROZEN_IMAGE)

    def test_current_runtime_exact_digest_passes(self):
        with mock.patch.object(E,'docker_readonly',side_effect=[self.info,self.image]) as call:
            result=E.current_runtime_check()
        self.assertTrue(result['runtime_repo_digest_matched'])
        self.assertEqual(call.call_args_list[1].args[0][3],E.IMAGE)

    def test_current_runtime_rejects_matching_id_wrong_digest(self):
        altered=dict(self.image,RepoDigests=['python@sha256:'+'f'*64])
        with mock.patch.object(E,'docker_readonly',side_effect=[self.info,altered]), \
             self.assertRaisesRegex(ValueError,'repository digest'):
            E.current_runtime_check()

    def test_current_runtime_rejects_wrong_id_even_when_digest_matches(self):
        altered=dict(self.image,Id='sha256:'+'f'*64)
        with mock.patch.object(E,'docker_readonly',side_effect=[self.info,altered]), \
             self.assertRaisesRegex(ValueError,'config ID'):
            E.current_runtime_check()

    def test_current_runtime_rejects_wrong_architecture(self):
        altered=dict(self.image,Architecture='amd64')
        with mock.patch.object(E,'docker_readonly',side_effect=[self.info,altered]), \
             self.assertRaisesRegex(ValueError,'platform'):
            E.current_runtime_check()

    def test_current_runtime_rejects_seccomp_absent(self):
        altered=dict(self.info,SecurityOptions=['name=cgroupns'])
        with mock.patch.object(E,'docker_readonly',side_effect=[altered,self.image]), \
             self.assertRaisesRegex(ValueError,'seccomp'):
            E.current_runtime_check()

    def test_current_runtime_rejects_wrong_server_architecture(self):
        altered=dict(self.info,Architecture='x86_64')
        with mock.patch.object(E,'docker_readonly',side_effect=[altered,self.image]), \
             self.assertRaisesRegex(ValueError,'ARM64'):
            E.current_runtime_check()

    def test_read_only_allowlist_blocks_docker_run(self):
        with self.assertRaisesRegex(ValueError,'not allowed'):
            E.docker_readonly(['docker','run','python:3.11-slim'])

    def test_real_subprocess_not_invoked_when_not_allowlisted(self):
        with mock.patch.object(E.subprocess,'run') as call:
            with self.assertRaises(ValueError):
                E.docker_readonly(['docker','pull',E.IMAGE])
        call.assert_not_called()

    def test_docker_readonly_failed_inspect_is_error(self):
        proc=mock.Mock(returncode=1,stdout='',stderr='No such image')
        with mock.patch.object(E.subprocess,'run',return_value=proc), \
             self.assertRaisesRegex(RuntimeError,'metadata unavailable'):
            E.docker_readonly(['docker','image','inspect',E.IMAGE,'--format','{{json .}}'])

    def test_docker_readonly_only_valid_json(self):
        proc=mock.Mock(returncode=0,stdout='[]',stderr='')
        with mock.patch.object(E.subprocess,'run',return_value=proc), \
             self.assertRaisesRegex(ValueError,'object'):
            E.docker_readonly(['docker','image','inspect',E.IMAGE,'--format','{{json .}}'])

    def test_no_docker_without_owner_approval(self):
        self.assertFalse(E.authorization_template({'e3g_runner_sha256':'0'*64})['owner_approves_docker_run'])

    def test_approval_pin_is_new_script(self):
        plan={'e3g_runner_sha256':'a'*64}
        template=E.authorization_template(plan)
        self.assertEqual(template['record_type'],'PHASE2H_E3G_OWNER_AUTHORIZATION_V1_1')
        self.assertIn('V1.1',template['owner_approval_statement'])
        self.assertEqual(template['image'],E.IMAGE)

    def test_image_guard_does_not_confuse_id_with_repo_digest(self):
        altered=dict(self.image,RepoDigests=[])
        with mock.patch.object(E,'docker_readonly',side_effect=[self.info,altered]), \
             self.assertRaises(ValueError):
            E.current_runtime_check()

    def test_timeout_cleanup_is_single_target_only(self):
        with self.assertRaises(ValueError):
            E.stop_container('some-other-container')


if __name__=='__main__':
    unittest.main()

class HistoricalSnapshotChecks(unittest.TestCase):
    def setUp(self):
        self.plan = E.canonical({'pinned_docker_image': E.FROZEN_IMAGE})
        self.report = E.canonical({
            'static_validator_contract': {
                'pinned_docker_image': E.FROZEN_IMAGE,
                'validator_source_sha256': E.E3F.VALIDATOR_SHA,
                'static_policy_flags_observed': list(range(19)),
                'guarded_execution_authorized': False},
            'local_docker_metadata': {
                'image_id': E.IMAGE_ID,
                'image_repo_digests': [E.IMAGE],
                'exact_pinned_image_inspect_passed': True},
            'reference_canaries_executed': 0,
            'candidate_programs_executed': 0,
            'docker_run_calls': 0})
        self.source = b'unmodified predecessor runner'
        self.fake_validator = b'validator-source-content'

    def fake_safe_read(self, root, name, *args):
        if root == E.E3F.WORK and name == 'plan_v1.json':
            return self.plan
        if root == E.E3F.WORK and name == 'runtime_audit_v1.json':
            return self.report
        if root == E.E3F.SNAPSHOT and name == E.E3F.RUNNER:
            return self.source
        raise AssertionError('unexpected snapshot read')

    def fake_guarded_file(self, path, limit=100_000):
        if path.name == E.E3F.RUNNER:
            return self.source
        if path.name == 'phase2a_validator.py':
            return self.fake_validator
        raise AssertionError('unexpected file')

    def test_historical_positive_pinned_predecessor(self):
        original_sha = E.sha
        def fake_sha(blob):
            return E.E3F.VALIDATOR_SHA if blob == self.fake_validator else original_sha(blob)
        with mock.patch.object(E.V1, 'safe_read', side_effect=self.fake_safe_read), \
             mock.patch.object(E.V1, 'verify_snapshot', return_value=E.E3F_SNAPSHOT_SHA), \
             mock.patch.object(E, 'guarded_file', side_effect=self.fake_guarded_file), \
             mock.patch.object(E, 'sha', side_effect=fake_sha), \
             mock.patch.object(E.E3F, 'verify') as forbidden:
            result=E.frozen_predecessor_check()
        forbidden.assert_not_called()
        self.assertEqual(result['pinned_image'],E.IMAGE)
        self.assertEqual(result['frozen_e3f_image_reference'],E.FROZEN_IMAGE)

    def test_frozen_predecessor_missing_repo_digest_is_rejected(self):
        self.report=E.canonical({**json.loads(self.report),
                  'local_docker_metadata':{
                      **json.loads(self.report)['local_docker_metadata'],
                      'image_repo_digests':[]}})
        original_sha = E.sha
        def fake_sha(blob):
            return E.E3F.VALIDATOR_SHA if blob == self.fake_validator else original_sha(blob)
        with mock.patch.object(E.V1, 'safe_read', side_effect=self.fake_safe_read), \
             mock.patch.object(E.V1, 'verify_snapshot', return_value=E.E3F_SNAPSHOT_SHA), \
             mock.patch.object(E, 'guarded_file', side_effect=self.fake_guarded_file), \
             mock.patch.object(E, 'sha', side_effect=fake_sha), \
             self.assertRaisesRegex(ValueError, 'repository digest'):
            E.frozen_predecessor_check()
