"""Offline no-network tests of versioned HF Parquet repair and evidence policy."""
from __future__ import annotations
import hashlib
import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import phase2h_d_dataset_export_v1_1 as X
import phase2h_d_unified_design_v1_1 as U

OLD = '098f9501ce35a12e9012c2cf9b0c8b36f8c859451d5812ecbc19c457e5556c5b'
NEW = U.REPAIR_EXPORTER_SHA


class FakeHub:
    calls = []
    def dataset_info(self, repo, revision):
        self.calls.append((repo, revision))
        if repo.startswith('livecodebench'):
            return types.SimpleNamespace(sha=X.LCB_COMMIT)
        return types.SimpleNamespace(sha='b' * 40)


def fake_pq_modules():
    pkg = types.ModuleType('pyarrow')
    pkg.__path__ = []
    sub = types.ModuleType('pyarrow.parquet')
    pkg.parquet = sub
    return {'pyarrow': pkg, 'pyarrow.parquet': sub}


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.file = Path(self.temp.name) / 'parquet-cache'
        self.file.write_bytes(b'parquet-fixture-hash-input')
        FakeHub.calls = []
        self.downloads = []

    def download(self, **kw):
        self.downloads.append(kw)
        return str(self.file)

    def run_hf(self, dataset, fake_rows):
        hub = types.ModuleType('huggingface_hub')
        hub.HfApi = FakeHub
        hub.hf_hub_download = self.download
        with patch.dict(sys.modules, {**fake_pq_modules(), 'huggingface_hub': hub}), \
             patch.object(X, '_parquet_rows', return_value=iter(fake_rows)):
            return X.hf_rows(dataset)

    def test_lcb_official_commit_and_allowlist(self):
        rows, prov = self.run_hf('livecodebench', [
            {'question_id': f'{i}', 'question_content': 'Solve challenge',
             'difficulty':'hard', 'contest_date':'2024-05-01', 'platform':'codeforces',
             'starter_code':'', 'private_test_cases': 'PRIVATE', 'canonical_solution': 'SOLUTION'}
            for i in range(48)])
        self.assertEqual(len(rows), 48)
        self.assertEqual(len(prov['source_files_sha256']), 1)
        self.assertNotIn('private_test_cases', rows[0])
        self.assertNotIn('canonical_solution', rows[0])
        self.assertEqual(prov['resolved_revision'], X.LCB_COMMIT)
        self.assertEqual(self.downloads[0]['filename'], X.LCB_SHARDS[0])
        self.assertEqual(self.downloads[0]['revision'], X.LCB_COMMIT)
        self.assertEqual(prov['source_files_sha256'][X.LCB_SHARDS[0]], hashlib.sha256(self.file.read_bytes()).hexdigest())

    def test_bigcode_only_required_columns(self):
        rows, prov = self.run_hf('bigcodebench_hard', [
            {'task_id':f'BigCodeBench/{i}','instruct_prompt':'Write function','entry_point':'task_func',
             'libs':'math', 'test':'PRIVATE', 'canonical_solution':'SOLUTION'} for i in range(32)])
        self.assertEqual(len(rows),32)
        self.assertTrue(all('test' not in r and 'canonical_solution' not in r for r in rows))
        self.assertEqual(self.downloads[0]['filename'], X.BIGCODE_FILE)
        self.assertEqual(self.downloads[0]['revision'], 'b'*40)
        self.assertEqual(prov['dataset_split'], 'v0.1.4')

    def test_missing_lcb_shards_error(self):
        rows = [{'question_id':f'{i}', 'question_content':'S'} for i in range(4)]
        with self.assertRaisesRegex(RuntimeError,'Not enough livecodebench'):
            self.run_hf('livecodebench',rows)
        self.assertEqual(len(self.downloads),4)

    def test_bad_lcb_revision_rejected(self):
        class BadHub(FakeHub):
            def dataset_info(self, repo, revision):
                return types.SimpleNamespace(sha='f'*40)
        hub = types.ModuleType('huggingface_hub')
        hub.HfApi = BadHub
        hub.hf_hub_download = self.download
        with patch.dict(sys.modules, {**fake_pq_modules(), 'huggingface_hub': hub}):
            with self.assertRaisesRegex(RuntimeError, 'revision changed'):
                X.hf_rows('livecodebench')
        self.assertEqual(self.downloads, [])

    def test_duplicate_task_ids_rejected(self):
        rows = [{'question_id':'same','question_content':'s'} for _ in range(48)]
        with self.assertRaisesRegex(RuntimeError, 'Duplicate'):
            self.run_hf('livecodebench',rows)

    def test_parquet_projection_declares_only_safe_fields(self):
        for fields in X.PARQUET_COLUMNS.values():
            for dangerous in ('private_test_cases','public_test_cases','test','canonical_solution','reference_solution'):
                self.assertNotIn(dangerous, fields)

    def test_real_projection_logic_mock_parquet(self):
        columns_seen = []
        class Batch:
            def to_pylist(self):
                return [{'question_id': 'q', 'question_content': 'solve', 'difficulty': 'hard'}]
        class FakeParquet:
            schema_arrow = types.SimpleNamespace(names=list(X.PARQUET_COLUMNS['livecodebench']) + ['private_test_cases', 'canonical_solution'])
            def iter_batches(self, batch_size, columns):
                columns_seen.extend(columns)
                yield Batch()
        fake_pkg = fake_pq_modules()
        fake_pkg['pyarrow.parquet'].ParquetFile = lambda _: FakeParquet()
        with patch.dict(sys.modules, fake_pkg):
            rows = list(X._parquet_rows(self.file, 'livecodebench'))
        self.assertEqual(len(rows), 1)
        self.assertNotIn('private_test_cases', columns_seen)
        self.assertNotIn('canonical_solution', columns_seen)

    def test_missing_required_column_fails(self):
        class FakeParquet:
            schema_arrow = types.SimpleNamespace(names=['question_id'])
        fake_pkg = fake_pq_modules()
        fake_pkg['pyarrow.parquet'].ParquetFile = lambda _: FakeParquet()
        with patch.dict(sys.modules, fake_pkg):
            with self.assertRaisesRegex(RuntimeError, 'Required Parquet fields absent'):
                list(X._parquet_rows(self.file, 'livecodebench'))

    def test_symlinked_cache_blob_supported(self):
        cache_link = Path(self.temp.name)/'cache-link'
        cache_link.symlink_to(self.file)
        old_download = self.download
        self.download = lambda **kw: str(cache_link)
        try:
            rows, _ = self.run_hf('bigcodebench_hard', [
                {'task_id':f'BigCodeBench/{i}', 'instruct_prompt':'task', 'entry_point':'task_func'} for i in range(32)])
            self.assertEqual(len(rows),32)
        finally:
            self.download = old_download


class ProvenanceFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = self.root/'datasets/phase2h_d_raw_v1'
        self.raw.mkdir(parents=True)
        self.work = self.root/'results/phase2h/unified_fault_yield_design_v1_1'
        self.snapshot = Path(tempfile.mkdtemp(prefix='phase2hd_hotfix_snapshot_'))
        self.snapshot.rmdir()
        self.addCleanup(lambda: shutil.rmtree(self.snapshot, ignore_errors=True))
        source_dir = Path(U.__file__).resolve().parent
        base_dir = Path(__file__).resolve().parent.parent/'phase2h_d_unified_v1_build'
        if not base_dir.is_dir():
            base_dir = source_dir
        for name in (U.EXPORTER, U.REPAIR_EXPORTER, 'phase2h_d_unified_design_v1.py',
                     'phase2h_d_unified_design_v1_1.py'):
            src = source_dir / name
            if not src.is_file():
                src = base_dir / name
            shutil.copyfile(src, self.root/name)
        self.patchers = [patch.object(U,'ROOT',self.root), patch.object(U,'RAW',self.raw),
                         patch.object(U,'WORK',self.work), patch.object(U,'SNAPSHOT',self.snapshot),
                         patch.object(U, 'verify_prior', return_value={'prior_inputs':{'tasks': {t:[] for t in U.TASKS}},'prior_reports':16})]
        for p in self.patchers:
            p.start()
            self.addCleanup(p.stop)
        records = {
            'humaneval_plus':[{'task_id':t, 'prompt':'Example', 'entry_point':'f', 'plus_inputs':[]} for t in U.TASKS],
            'mbpp_plus':[{'task_id':f'Mbpp/{i}', 'prompt':'Create fn', 'entry_point':'fn', 'plus_inputs':[]} for i in range(30)],
            'livecodebench':[{'question_id':f'Q{i}', 'question_content':'Solve problem', 'difficulty':'hard',
                              'contest_date':'2024-05-01'} for i in range(48)],
            'bigcodebench_hard':[{'task_id':f'BigCodeBench/{i}', 'instruct_prompt':'Write function',
                                  'entry_point':'task_func', 'libs':'math'} for i in range(32)],
        }
        for name,rows in records.items():
            raw = b''.join(json.dumps(r).encode()+b'\n' for r in rows)
            (self.raw/(name+'.jsonl')).write_bytes(raw)
            is_old = name in ('humaneval_plus','mbpp_plus')
            prov = {'record_type':'PHASE2HD_EXPORT_PROVENANCE_V1' if is_old else 'PHASE2HD_EXPORT_PROVENANCE_V1_1',
                    'dataset': name, 'row_count': len(rows), 'data_sha256':U.digest(raw),
                    'exporter_sha256': OLD if is_old else NEW,
                    'resolved_revision': 'v0.1.10' if is_old else 'a'*40}
            (self.raw/(name+'.provenance.json')).write_bytes(U.canonical(prov))

    def test_old_and_new_provenance_loaded(self):
        data = U.read_sources()
        self.assertEqual(len(data),4)
        self.assertEqual(data['humaneval_plus']['provenance']['exporter_sha256'],OLD)
        self.assertEqual(data['livecodebench']['provenance']['exporter_sha256'],NEW)

    def test_mismatched_new_exporter_hash_refused(self):
        p=self.raw/'livecodebench.provenance.json'
        o=json.loads(p.read_bytes());o['exporter_sha256']=OLD
        p.write_bytes(U.canonical(o))
        with self.assertRaises(ValueError): U.read_sources()

    def test_mismatched_original_exporter_hash_refused(self):
        p=self.raw/'humaneval_plus.provenance.json'
        o=json.loads(p.read_bytes());o['exporter_sha256']=NEW
        p.write_bytes(U.canonical(o))
        with self.assertRaises(ValueError): U.read_sources()

    def test_changed_repair_script_refused(self):
        p=self.root/U.REPAIR_EXPORTER
        p.write_text(p.read_text()+'\n# tamper\n')
        with self.assertRaises(ValueError): U.read_sources()

    def test_original_exporter_fixed_hash(self):
        p=self.root/U.EXPORTER
        p.write_text(p.read_text()+'\n# tamper\n')
        with self.assertRaises(ValueError): U.read_sources()

    def test_new_design_write_once_and_snapshot(self):
        U.prepare()
        plan, sealed, _ = U.verify_design()
        self.assertEqual(plan['planned_new_gemini_requests'],100)
        self.assertEqual(len(plan['benchmarks']['livecodebench']['development_tasks']),20)
        self.assertEqual(sum(len(x) for x in sealed['custom'].values()),320)
        with self.assertRaises(ValueError): U.prepare()
        U.snapshot_design()
        manifest=json.loads((self.snapshot/'SNAPSHOT_MANIFEST.json').read_bytes())
        self.assertEqual(manifest['source_count'],14)
        self.assertEqual(manifest['record_type'],'PHASE2HD_UNIFIED_DESIGN_SNAPSHOT_V1_1')

    def test_read_sources_no_modification(self):
        before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.raw.iterdir()}
        U.read_sources()
        after={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.raw.iterdir()}
        self.assertEqual(before,after)


if __name__ == '__main__':
    unittest.main()
