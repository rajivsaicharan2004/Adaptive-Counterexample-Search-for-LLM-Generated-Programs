import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import phase2h_e3f_docker_static_audit_v1 as E


class StaticValidatorContractTests(unittest.TestCase):
    def source(self, flags=None, image=None):
        image = image or 'python:3.11-slim@sha256:' + 'a' * 64
        flags = flags or sorted(E.REQUIRED_ARGS | E.REQUIRED_SPLIT_ARGS)
        return (f'IMAGE = {image!r}\nCASE_TIMEOUT = 3\n'
                f'def ensure_docker():\n    pass\n'
                f'def docker_execute(code, cases):\n    args = {flags!r}\n    return args\n').encode()

    def parse(self, source):
        with mock.patch.object(E, 'VALIDATOR_SHA', E.sha(source)):
            return E.static_validator_contract(source)

    def test_valid_pinned_validator(self):
        data = self.source()
        report = self.parse(data)
        self.assertEqual(report['case_timeout_seconds'], 3)
        self.assertFalse(report['guarded_execution_authorized'])

    def test_hash_mismatch_rejected(self):
        with self.assertRaisesRegex(ValueError, 'changed'):
            E.static_validator_contract(self.source())

    def test_missing_network_none_rejected(self):
        source = self.source(flags=sorted((E.REQUIRED_ARGS | E.REQUIRED_SPLIT_ARGS) - {'--network=none'}))
        with self.assertRaisesRegex(ValueError, 'missing literal'):
            self.parse(source)

    def test_missing_non_root_rejected(self):
        source = self.source(flags=sorted((E.REQUIRED_ARGS | E.REQUIRED_SPLIT_ARGS) - {'--user=65534:65534'}))
        with self.assertRaisesRegex(ValueError, 'missing literal'):
            self.parse(source)

    def test_missing_seccomp_option_rejected(self):
        source = self.source(flags=sorted((E.REQUIRED_ARGS | E.REQUIRED_SPLIT_ARGS) - {'--security-opt=no-new-privileges:true'}))
        with self.assertRaisesRegex(ValueError, 'missing literal'):
            self.parse(source)

    def test_unpinned_image_rejected(self):
        with self.assertRaisesRegex(ValueError, 'digest-pinned'):
            self.parse(self.source(image='python:3.11-slim'))

    def test_forbidden_flag_rejected(self):
        source = self.source(flags=sorted(E.REQUIRED_ARGS | E.REQUIRED_SPLIT_ARGS | {'--privileged'}))
        with self.assertRaisesRegex(ValueError, 'Forbidden'):
            self.parse(source)

    def test_wrong_timeout_rejected(self):
        source = self.source().replace(b'CASE_TIMEOUT = 3', b'CASE_TIMEOUT = 100')
        with self.assertRaisesRegex(ValueError, 'timeout'):
            self.parse(source)

    def test_expression_image_rejected(self):
        source = self.source().replace(b"IMAGE = 'python:3.11", b"IMAGE = UNTRUSTED + 'python:3.11")
        with self.assertRaisesRegex(ValueError, 'static string'):
            self.parse(source)


class DockerInspectionTests(unittest.TestCase):
    image = 'python:3.11-slim@sha256:' + 'a' * 64

    def test_readonly_allowlist_blocks_run(self):
        with self.assertRaisesRegex(ValueError, 'not in allowlist'):
            E.docker_readonly(['docker', 'run', 'hello-world'])

    def test_readonly_allowlist_blocks_pull(self):
        with self.assertRaisesRegex(ValueError, 'not in allowlist'):
            E.docker_readonly(['docker', 'pull', self.image])

    def test_readonly_allowlist_blocks_tag_only_inspection(self):
        with self.assertRaisesRegex(ValueError, 'not pinned'):
            E.docker_readonly(['docker', 'image', 'inspect', 'python:3.11-slim', '--format', '{{json .}}'])

    def test_expected_docker_metadata(self):
        info = {'OSType':'linux', 'Architecture':'aarch64', 'SecurityOptions':['name=seccomp,profile=builtin','name=cgroupns'], 'ServerVersion':'29.9.3'}
        img = {'Os':'linux', 'Architecture':'arm64', 'Id':'sha256:'+'e'*64, 'RepoDigests':[self.image]}
        with mock.patch.object(E, 'docker_readonly', side_effect=[json.dumps(info),json.dumps(img)]) as read:
            rep=E.inspect_metadata(self.image)
        self.assertEqual(read.call_count,2)
        self.assertEqual(rep['docker_run_calls'],0)
        self.assertTrue(rep['exact_pinned_image_inspect_passed'])

    def test_wrong_architecture_rejected(self):
        info = {'OSType':'linux', 'Architecture':'x86_64', 'SecurityOptions':['name=seccomp,profile=builtin']}
        img = {'Os':'linux', 'Architecture':'arm64', 'Id':'sha256:'+'e'*64}
        with mock.patch.object(E, 'docker_readonly', side_effect=[json.dumps(info),json.dumps(img)]):
            with self.assertRaisesRegex(ValueError,'Linux ARM64'):
                E.inspect_metadata(self.image)

    def test_missing_seccomp_rejected(self):
        info = {'OSType':'linux', 'Architecture':'aarch64', 'SecurityOptions':['name=cgroupns']}
        img = {'Os':'linux', 'Architecture':'arm64', 'Id':'sha256:'+'e'*64}
        with mock.patch.object(E, 'docker_readonly', side_effect=[json.dumps(info),json.dumps(img)]):
            with self.assertRaisesRegex(ValueError,'seccomp'):
                E.inspect_metadata(self.image)

    def test_subprocess_failure_rejected_without_fallback(self):
        failed = mock.Mock(returncode=1, stderr='image not found', stdout='')
        with mock.patch.object(E.subprocess, 'run', return_value=failed) as run:
            with self.assertRaisesRegex(RuntimeError, 'no pull attempted'):
                E.docker_readonly(['docker','image','inspect',self.image,'--format','{{json .}}'])
        self.assertEqual(run.call_count,1)


class EvidenceTests(unittest.TestCase):
    def test_plan_has_no_execution_authorization(self):
        stat={'pinned_docker_image':self.image(),'validator_source_sha256':E.VALIDATOR_SHA}
        meta={'image_id':'sha256:'+'b'*64,'server_os':'linux','server_architecture':'aarch64',
              'server_security_options':['name=seccomp,profile=builtin'], 'exact_pinned_image_inspect_passed':True,
              'docker_run_calls':0,'docker_pull_calls':0}
        with mock.patch.object(E, 'verify_predecessor', return_value={'e3e_snapshot_sha256':E.E3E_SNAPSHOT_SHA}), \
             mock.patch.object(E, 'read_regular', return_value=b'placeholder'), \
             mock.patch.object(E, 'static_validator_contract', return_value=stat), \
             mock.patch.object(E, 'inspect_metadata', return_value=meta):
            artifacts = E.evidence()
        report = json.loads(artifacts['runtime_audit_v1.json'])
        plan = json.loads(artifacts['plan_v1.json'])
        self.assertEqual(report['candidate_programs_executed'],0)
        self.assertFalse(plan['untrusted_code_execution_authorized'])
        self.assertFalse(plan['oracle_execution_authorized'])

    def image(self):
        return 'python:3.11-slim@sha256:' + 'a'*64

    def test_mock_write_once_and_snapshot_verify(self):
        import phase2h_e2_unified_v1 as V1
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'Research'
            root.mkdir()
            work=root/'results/phase2h/e3f_docker_static_audit_v1'
            snap=Path(td)/'ResearchEvidence/phase2h_e3f_docker_static_audit_v1'
            shutil.copy2(Path(E.__file__), root/E.RUNNER)
            mock_items={'runtime_audit_v1.json':E.canonical({'sample':True}),
                        'plan_v1.json':E.canonical({'plan':True})}
            with mock.patch.object(E,'ROOT',root), mock.patch.object(V1,'ROOT',root), mock.patch.object(E,'WORK',work), \
                 mock.patch.object(E,'SNAPSHOT',snap), \
                 mock.patch.object(E,'evidence',return_value=mock_items), \
                 mock.patch.object(E,'summary'):
                E.setup_all()
                E.review()
                self.assertEqual(V1.verify_snapshot(snap,E.KIND,E.sha(mock_items['plan_v1.json'])),
                                 E.sha(V1.safe_read(snap,'SNAPSHOT_MANIFEST.json')))
                with self.assertRaises(ValueError):
                    E.setup_all()
                (work/'plan_v1.json').write_text('{}')
                with self.assertRaisesRegex(ValueError,'changed'):
                    E.verify()


if __name__ == '__main__':
    unittest.main()
