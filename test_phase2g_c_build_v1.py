import json
import unittest
import phase2g_c_build_v1 as M

class DesignTests(unittest.TestCase):
    def setUp(self):
        self.docs = M.plan()
        self.d = json.loads(self.docs['design'])
        self.c = json.loads(self.docs['cohort'])
        self.b = json.loads(self.docs['budget'])

    def test_eight_tasks(self):
        self.assertEqual(len(self.d['tasks']), 8)
        self.assertEqual(len(set(self.d['tasks'])), 8)

    def test_calibration_excluded(self):
        self.assertFalse(self.c['recruitment_authorized'])
        self.assertEqual(self.c['known_calibration_mutants'],8)
        self.assertEqual(self.c['scored_development_faults'],[])
        self.assertEqual(self.c['scored_blind_faults'],[])

    def test_no_execution_allowed(self):
        self.assertFalse(self.d['execution_authorized'])
        self.assertFalse(self.d['model_calls_authorized'])
        self.assertFalse(self.d['candidate_calls_authorized'])
        self.assertFalse(self.d['study_separation']['validation_and_heldout_access'])

    def test_budget_and_methods(self):
        self.assertEqual(len(self.b['baselines']),4)
        self.assertEqual(len(self.b['seeds']),5)
        self.assertEqual(self.b['per_fault_method_seed_calls'],128)
        self.assertEqual(self.b['hypothetical_total_candidate_calls'],102400)

    def test_determinism(self):
        self.assertEqual(M.plan(),self.docs)
        self.assertTrue(all(isinstance(x,bytes) for x in self.docs.values()))

    def test_review_gates(self):
        self.assertEqual(len(self.d['open_review_items']),5)
        self.assertEqual(self.docs['review'].count(b'- [ ]'),5)
        self.assertIn(b'no new execution authorized',self.docs['review'])

if __name__ == '__main__': unittest.main(verbosity=2)
