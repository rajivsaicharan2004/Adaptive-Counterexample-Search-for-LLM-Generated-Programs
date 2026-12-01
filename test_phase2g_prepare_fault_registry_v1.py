#!/usr/bin/env python3
"""Offline source-only tests, no project evidence or Docker required."""
import tempfile
import unittest
from pathlib import Path
from phase2g_prepare_fault_registry_v1 import (
    TASKS, REVIEW, checked_path, checklist_text, create_exclusive, digest
)


class PrepareTests(unittest.TestCase):
    def test_all_eight_task_risks_defined(self):
        self.assertEqual(len(TASKS), 8)
        self.assertEqual(set(TASKS), set(REVIEW))
        for task in TASKS:
            self.assertGreaterEqual(len(REVIEW[task]['review_risks']), 2)
            self.assertGreaterEqual(len(REVIEW[task]['proposed_fault_families']), 2)

    def test_reject_traversal_and_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / 'real.txt').write_bytes(b'a')
            self.assertEqual(checked_path(root, 'real.txt'), root / 'real.txt')
            with self.assertRaises(ValueError):
                checked_path(root, '../outside')
            with self.assertRaises(ValueError):
                checked_path(root, '/tmp/outside')
            (root / 'link').symlink_to(root / 'real.txt')
            with self.assertRaises(ValueError):
                checked_path(root, 'link')

    def test_exclusive_write_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'x.json'
            create_exclusive(p, b'first')
            with self.assertRaises(FileExistsError):
                create_exclusive(p, b'second')
            self.assertEqual(p.read_bytes(), b'first')
            self.assertEqual(digest(p.read_bytes()), digest(b'first'))

    def test_review_checklist_does_not_claim_approval(self):
        fake = {'tasks': [{'task_id': k, **REVIEW[k]} for k in TASKS]}
        doc = checklist_text(fake)
        self.assertIn('No model calls or candidate executions authorized', doc)
        for k in TASKS:
            self.assertIn(k, doc)


if __name__ == '__main__':
    unittest.main(verbosity=2)
