#!/usr/bin/env python3
"""Offline tests only. No Docker, candidate execution, or model calls."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import phase2g_guarded_witness_validator_v1 as g


class GuardedWitnessValidatorTests(unittest.TestCase):
    def test_worker_is_syntax_valid_without_execution(self):
        compile(g.WORKER, '<docker-worker>', 'exec')
        self.assertEqual(len(g.TASKS), 8)

    def test_reject_path_traversal_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'good.txt').write_text('hello')
            self.assertEqual(g.checked_path(root, 'good.txt'), root / 'good.txt')
            with self.assertRaises(ValueError):
                g.checked_path(root, '../other')
            with self.assertRaises(ValueError):
                g.checked_path(root, '/etc/passwd')
            (root / 'link.txt').symlink_to(root / 'good.txt')
            with self.assertRaises(ValueError):
                g.checked_path(root, 'link.txt')

    def test_reject_mutant_equal_or_wrong_task(self):
        entries = [
            {'task_id': task, 'args': [1], 'expected': {'type': 'int', 'value': 1},
             'mutant': {'type': 'int', 'value': 2}}
            for task in g.TASKS
        ]
        g.validate_witnesses(entries)
        entries[0]['mutant']['value'] = 1
        with self.assertRaises(ValueError):
            g.validate_witnesses(entries)
        entries[0]['mutant']['value'] = 2
        entries[0]['task_id'] = 'HumanEval/0'
        with self.assertRaises(ValueError):
            g.validate_witnesses(entries)

    def test_docker_isolation_no_project_directory_mount(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'phase2f_oracles_v1.py').write_text('pass\n')
            (root / 'phase2f_mutant_calibration_v1.py').write_text('pass\n')
            cmd = g.docker_command(root, {'task_id': 'HumanEval/150', 'args': [1, 34, 12]})
            for flag in ('--network', '--read-only', '--cap-drop', '--security-opt',
                         '--memory', '--cpus', '--pids-limit', '--user', '--pull=never'):
                self.assertIn(flag, cmd)
            self.assertIn('none', cmd)
            self.assertIn('ALL', cmd)
            self.assertIn(g.IMAGE, cmd)
            self.assertEqual(cmd.count('--mount'), 2)
            self.assertEqual(sum('readonly' in cmd[i + 1] for i, arg in enumerate(cmd[:-1]) if arg == '--mount'), 2)
            self.assertNotIn(str(root), cmd)
            self.assertEqual(json.loads(cmd[-1]), {'task_id': 'HumanEval/150', 'args': [1, 34, 12]})

    def test_run_rejected_without_separate_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                g.check_authorization(root, '0' * 64)

    def test_authorization_binds_exact_runner_and_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / g.AUTH_REL
            target.parent.mkdir(parents=True)
            auth = {
                'record_type': 'PHASE2G_WITNESS_VALIDATION_AUTHORIZATION_V1',
                'protocol_sha256': g.FROZEN[g.PROTOCOL_REL],
                'witness_record_sha256': g.FROZEN[g.WITNESS_REL],
                'runner_sha256': 'f' * 64,
                'approved_scope': 'development_only',
                'approved_witnesses': 8,
                'max_top_level_function_calls': 24,
                'owner_reviewed': True,
                'execute_only_trusted_oracles_and_synthetic_mutants': True,
                'no_generated_candidates': True,
                'no_validation_or_heldout_access': True,
            }
            target.write_text(json.dumps(auth))
            self.assertEqual(g.check_authorization(root, 'f' * 64), auth)
            with self.assertRaises(ValueError):
                g.check_authorization(root, 'e' * 64)


if __name__ == '__main__':
    unittest.main(verbosity=2)
