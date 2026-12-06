"""Entirely synthetic offline tests. NEVER runs Docker, pip, EvalPlus or code candidates."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock
import zipfile

import phase2h_e3i_linux_wheel_lock_v1 as E
import phase2h_e2_unified_v1 as V1


def make_wheel(folder: Path, name: str, version: str, requires=(), tag='py3-none-any',
               metadata_identity=None, added_bad_member=None):
    path=folder / f'{name}-{version}-{tag}.whl'
    dist=f'{name}-{version}.dist-info'
    real_name = metadata_identity or name
    meta=(f'Metadata-Version: 2.1\nName: {real_name}\nVersion: {version}\n'
          'Requires-Python: >=3.11\n' + ''.join('Requires-Dist: '+x+'\n' for x in requires)).encode()
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'{dist}/METADATA',meta)
        z.writestr(f'{dist}/WHEEL','Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: '+tag+'\n')
        z.writestr(f'{name}/__init__.py','# Fixture only; not imported or executed.\n')
        if added_bad_member:
            z.writestr(added_bad_member,'dummy')
    return path


class PrepTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name)
        self.wheelhouse=self.d/'wheels'
        self.wheelhouse.mkdir()
        self.a=make_wheel(self.wheelhouse,'evalplus','0.3.1',
                          ('helper>=1.0','unused; extra == "perf"',
                           'maconly; sys_platform == "darwin"'))
        self.b=make_wheel(self.wheelhouse,'helper','1.2.0')
        self.patch=mock.patch.object(E,'EVALPLUS_PYPI_WHEEL_SHA',E.file_sha(self.a))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_basic_lock(self):
        report, lock, docker=E.inspect_wheelhouse(self.wheelhouse)
        self.assertEqual(report['wheel_count'],2)
        self.assertEqual(report['active_dependency_edges'],1)
        self.assertIn('evalplus==0.3.1 --hash=sha256:',lock.decode())
        self.assertIn('helper==1.2.0 --hash=sha256:',lock.decode())
        self.assertIn('pip install --no-index',docker.decode())
        self.assertNotIn('docker run',docker.decode())
        self.assertIn('RUN --network=none',docker.decode())
        self.assertIn(E.BASE,docker.decode())

    def test_reproducible_output(self):
        self.assertEqual(E.inspect_wheelhouse(self.wheelhouse),E.inspect_wheelhouse(self.wheelhouse))

    def test_no_wheels(self):
        for p in self.wheelhouse.iterdir(): p.unlink()
        with self.assertRaisesRegex(ValueError,'empty'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_symlink_wheel_refused(self):
        (self.wheelhouse/'alias-0.1-py3-none-any.whl').symlink_to(self.b)
        with self.assertRaisesRegex(ValueError,'symlinked'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_nonwheel_refused(self):
        (self.wheelhouse/'requirements.txt').write_text('foo')
        with self.assertRaisesRegex(ValueError,'wheel files ONLY'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_missing_dependency_refused(self):
        self.b.unlink()
        with self.assertRaisesRegex(ValueError,'dependency missing'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_wrong_dependency_version_refused(self):
        self.a.unlink()
        self.a=make_wheel(self.wheelhouse,'evalplus','0.3.1',('helper>=5.0',))
        with mock.patch.object(E,'EVALPLUS_PYPI_WHEEL_SHA',E.file_sha(self.a)):
            with self.assertRaisesRegex(ValueError,'dependency mismatch'):
                E.inspect_wheelhouse(self.wheelhouse)

    def test_official_wheel_pin_refused(self):
        with mock.patch.object(E,'EVALPLUS_PYPI_WHEEL_SHA','0'*64):
            with self.assertRaisesRegex(ValueError,'official 0.3.1'):
                E.inspect_wheelhouse(self.wheelhouse)

    def test_wrong_arch_refused(self):
        self.b.unlink()
        self.b=make_wheel(self.wheelhouse,'helper','1.2.0',tag='cp311-cp311-macosx_11_0_arm64')
        with self.assertRaisesRegex(ValueError,'not an accepted Linux ARM64'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_linux_aarch64_accepted(self):
        self.b.unlink()
        self.b=make_wheel(self.wheelhouse,'helper','1.2.0',tag='cp311-cp311-manylinux_2_17_aarch64')
        self.assertEqual(E.inspect_wheelhouse(self.wheelhouse)[0]['wheel_count'],2)

    def test_unsafe_zip_member_refused(self):
        self.b.unlink()
        self.b=make_wheel(self.wheelhouse,'helper','1.2.0',added_bad_member='../escape')
        with self.assertRaisesRegex(ValueError,'Unsafe wheel'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_wrong_metadata_refused(self):
        self.b.unlink()
        self.b=make_wheel(self.wheelhouse,'helper','1.2.0',metadata_identity='nothelper')
        with self.assertRaisesRegex(ValueError,'METADATA identity'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_bad_zip_refused(self):
        self.b.write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'Invalid wheel ZIP'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_duplicate_distribution_refused(self):
        make_wheel(self.wheelhouse,'helper','1.3.0')
        with self.assertRaisesRegex(ValueError,'Multiple wheels'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_not_python3_11_refused(self):
        self.b.unlink()
        b=self.wheelhouse/'helper-1.2.0-py3-none-any.whl'
        with zipfile.ZipFile(b,'w') as z:
            z.writestr('helper-1.2.0.dist-info/METADATA',
                       'Metadata-Version: 2.1\nName: helper\nVersion: 1.2.0\nRequires-Python: >=3.12\n')
        with self.assertRaisesRegex(ValueError,'rejects Python 3.11'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_single_evalplus_required(self):
        self.a.unlink()
        with self.assertRaisesRegex(ValueError,'wheel missing'):
            E.inspect_wheelhouse(self.wheelhouse)

    def test_no_container_build_in_stage(self):
        with mock.patch.object(E,'predecessor',return_value={'base_image':E.BASE,'e3h_snapshot_sha256':E.E3H_SHA}):
            items=E.evidence(self.wheelhouse)
        self.assertIn('requirements.lock',items)
        p=json.loads(items['plan_v1.json'])
        m=json.loads(items['manifest_v1.json'])
        self.assertIs(p['container_runtime_compatibility_verified'],False)
        self.assertIs(m['execution_authorized'],False)
        self.assertEqual(m['docker_build_calls'],0)
        self.assertEqual(m['container_runs'],0)

    def test_snapshot_and_tamper(self):
        root=self.d/'Research';root.mkdir()
        shutil.copy2(Path(E.__file__),root/E.SCRIPT)
        work=root/'results/phase2h/e3i_linux_wheel_lock_v1'
        snap=self.d/'Evidence/e3i'
        with mock.patch.object(E,'ROOT',root), mock.patch.object(E,'WORK',work), \
             mock.patch.object(E,'SNAPSHOT',snap), mock.patch.object(V1,'ROOT',root), \
             mock.patch.object(E,'predecessor',return_value={'base_image':E.BASE,'e3h_snapshot_sha256':E.E3H_SHA}):
            E.stage(self.wheelhouse)
            items=E.evidence(self.wheelhouse)
            self.assertEqual(len(E.verify_snapshot(self.wheelhouse,items)),64)
            with self.assertRaisesRegex(ValueError,'exists'):
                E.stage(self.wheelhouse)
            (work/'requirements.lock').write_text('tampered')
            with self.assertRaisesRegex(ValueError,'changed'):
                E.verify_snapshot(self.wheelhouse,items)

    def test_wheelhouse_modified_after_snapshot(self):
        root=self.d/'Research';root.mkdir()
        shutil.copy2(Path(E.__file__),root/E.SCRIPT)
        work=root/'results/phase2h/e3i_linux_wheel_lock_v1'
        snap=self.d/'Evidence/e3i'
        with mock.patch.object(E,'ROOT',root), mock.patch.object(E,'WORK',work), \
             mock.patch.object(E,'SNAPSHOT',snap), mock.patch.object(V1,'ROOT',root), \
             mock.patch.object(E,'predecessor',return_value={'base_image':E.BASE,'e3h_snapshot_sha256':E.E3H_SHA}):
            E.stage(self.wheelhouse)
            self.b.unlink()
            self.b=make_wheel(self.wheelhouse,'helper','1.2.0',requires=('newdep;extra=="perf"',))
            with self.assertRaisesRegex(ValueError,'changed'):
                E.verify_snapshot(self.wheelhouse,E.evidence(self.wheelhouse))

    def test_marker_target_linux(self):
        env=E.target_marker_environment()
        self.assertEqual(env['sys_platform'],'linux')
        self.assertEqual(env['platform_machine'],'aarch64')
        self.assertEqual(env['python_version'],'3.11')

    def test_download_plan_is_only_text(self):
        buf=io.StringIO()
        with mock.patch('sys.stdout',buf):
            E.download_plan()
        self.assertIn('pip download',buf.getvalue())
        self.assertNotIn('docker build',buf.getvalue().split('DO NOT')[0])


class IntegrityUnitTests(unittest.TestCase):
    def test_wrong_e3h_snapshot_refused(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            root=Path(td)
            plan=V1.canonical({'subset_adapter_sha256':E.ADAPTER_SHA,'runtime_image_from_trusted_smoke':E.BASE,
                                'selected_tasks':20,'original_generated_candidates':39,
                                'official_base_inputs':61,'official_plus_inputs':2119,
                                'test_execution_authorized':False})
            (root/'adapter_plan_v1.json').write_bytes(plan)
            adapter=root/'phase2h_e3h_selected_evalplus_adapter_v1.py';adapter.write_bytes(b'foo')
            with mock.patch.object(E.E3H,'WORK',root), \
                 mock.patch.object(V1,'verify_snapshot',return_value='b'*64):
                with self.assertRaisesRegex(ValueError,'snapshot SHA'):
                    E.predecessor()

    def test_frozen_source_mutation_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/E.E3H.ADAPTER_FILE).write_bytes(b'wrong-source')
            plan={'subset_adapter_sha256':E.ADAPTER_SHA,'runtime_image_from_trusted_smoke':E.BASE,
                  'selected_tasks':20,'original_generated_candidates':39,
                  'official_base_inputs':61,'official_plus_inputs':2119,
                  'test_execution_authorized':False}
            with mock.patch.object(E,'ROOT',root),\
                 mock.patch.object(V1,'verify_snapshot',return_value=E.E3H_SHA),\
                 mock.patch.object(V1,'safe_read',return_value=V1.canonical(plan)):
                with self.assertRaisesRegex(ValueError,'Local E3H adapter'):
                    E.predecessor()


if __name__=='__main__':
    unittest.main()
