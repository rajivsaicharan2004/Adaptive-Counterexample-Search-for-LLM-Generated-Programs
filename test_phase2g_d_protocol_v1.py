"""Offline tests for Phase 2G-D pure generators and no-freeze policy.

Does not invoke or import original oracles, candidate code, Docker or any LLM.
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import unittest

import phase2g_d_generators_v1 as G
import phase2g_d_protocol_v1 as P


class PureGeneratorsTests(unittest.TestCase):
    def test_eight_registered_tasks(self):
        self.assertEqual(len(G.TASKS), 8)
        self.assertEqual(set(G.TASKS), set(G.BOUNDARY_CATEGORIES))
        self.assertEqual(len(G.PLANETS), 8)
        self.assertEqual(len(G.ALPHABET), 71)
        self.assertEqual(sum(len(x) for x in G.BOUNDARY_CATEGORIES.values()), 24)

    def test_random_args_valid_for_every_task(self):
        for task_index, task in enumerate(G.TASKS):
            rng = random.Random(7100 + task_index)
            for _ in range(300):
                args = G.reference_random(task, rng)
                self.assertTrue(G.is_valid(task, args), (task, args))

    def test_all_boundary_categories_are_valid_and_fulfill_label(self):
        for task_index, task in enumerate(G.TASKS):
            for cat_index, cat in enumerate(G.BOUNDARY_CATEGORIES[task]):
                rng = random.Random(11000 + task_index * 100 + cat_index)
                for _ in range(60):
                    name, args = G.boundary_case(task, rng, cat)
                    self.assertEqual(name, cat)
                    self.assertTrue(G.is_valid(task, args))
                    self.assertTrue(G.boundary_property(task, cat, args), (task, cat, args))

    def test_mutation_preserves_validity(self):
        for task_index, task in enumerate(G.TASKS):
            rng = random.Random(18100 + task_index)
            state = G.reference_random(task, rng)
            for _ in range(300):
                before = copy.deepcopy(state)
                next_state = G.mutate_valid(task, state, rng)
                self.assertEqual(state, before, "Mutation modified the original input")
                self.assertTrue(G.is_valid(task, next_state), (task, next_state))
                state = next_state

    def test_generator_reproducibility(self):
        for task in G.TASKS:
            a = random.Random(202701)
            b = random.Random(202701)
            for _ in range(40):
                self.assertEqual(G.reference_random(task, a), G.reference_random(task, b))
                self.assertEqual(G.boundary_case(task, a), G.boundary_case(task, b))

    def test_bool_and_out_of_domain_rejection(self):
        invalid = {
            "HumanEval/129": [[[[1, 1], [3, 4]], 2], [[[1, 2], [3, 4]], True]],
            "HumanEval/69": [[], [[True, 1]], [[0]]],
            "HumanEval/112": [["\t", ""], ["a" * 81, ""]],
            "HumanEval/90": [[[True]], [[101]]],
            "HumanEval/111": [["a  b"], ["A"], ["a\tb"]],
            "HumanEval/74": [[["\n"], []], [["a" * 41], []]],
            "HumanEval/148": [["x" * 31, "Earth"], [8, "Earth"]],
            "HumanEval/150": [[True, 1, 2], [10001, 1, 2], [2, -1001, 1]],
        }
        for task, cases in invalid.items():
            for args in cases:
                self.assertFalse(G.is_valid(task, args), (task, args))

    def test_no_known_witness_or_oracle_import_dependency(self):
        src = P.verified_read("phase2g_d_generators_v1.py").decode("utf-8")
        self.assertNotIn("import phase2f_oracles_v1", src)
        self.assertNotIn("import phase2f_mutant_calibration_v1", src)
        self.assertNotIn("from phase2f_oracles_v1", src)
        self.assertNotIn("import docker", src)
        self.assertNotIn("subprocess", src)
        self.assertNotIn("openai", src.lower())
        self.assertNotIn("seed_cases(", src)
        self.assertNotIn("witnesses[", src)


class ProtocolTests(unittest.TestCase):
    def test_budget_and_fairness_are_proposal_only(self):
        p = P.recruitment_statistics()
        design = p["scored_design_proposal"]
        self.assertEqual(design["candidate_calls_per_fault_method_seed"], 128)
        self.assertEqual(design["methods_count"], 4)
        self.assertEqual(len(design["paired_seeds"]), 5)
        self.assertEqual(design["hypothetical_40_fault_calls_upper_bound"], 40 * 4 * 5 * 128)
        self.assertFalse(p["frozen_experiment_protocol"])
        self.assertFalse(p["execute_any_candidate"])
        self.assertFalse(p["model_calls_authorized"])
        self.assertFalse(p["validation_heldout_access"])

    def test_old_uniform_label_is_explicitly_corrected(self):
        p = P.generator_protocol()
        revision = p["baseline_revision"]
        self.assertEqual(revision["phase2g_c_draft_id"], "uniform_domain_random")
        self.assertEqual(revision["phase2g_d_corrected_id"], "registered_grammar_random")
        self.assertFalse(revision["replaces_old_draft"])
        self.assertIn("NOT uniform", p["reference_random_hierarchical_distributions"]["HumanEval/148"])

    def test_deterministic_canonical_serialization(self):
        value = {"b": [2, 3], "a": {"x": False}}
        a = P.canonical(value)
        self.assertEqual(a, P.canonical({"a": {"x": False}, "b": [2, 3]}))
        self.assertEqual(hashlib.sha256(a).hexdigest(), P.sha(a))
        self.assertEqual(json.loads(a), value)

    def test_static_audit_does_not_call_functions(self):
        # Synthetic AST fixture. The real preflight independently validates
        # the full previously frozen oracle source hash and exact seed overlap.
        cases = {task: [] for task in G.TASKS}
        witnesses = []
        for i, task in enumerate(G.TASKS):
            args = ["unique", i]
            witnesses.append({"task_id": task, "args": args})
            if task in P.EXPECTED_OVERLAPS:
                cases[task].append(args)
        code = (
            'import string\n'
            'ALPHABET = string.ascii_letters + string.digits + " .,!?_-:;"\n'
            'PLANETS = ' + repr(G.PLANETS) + '\n'
            'def check_args(task, args):\n    raise RuntimeError("must not execute")\n'
            'def random_case(task, rng):\n    raise RuntimeError("must not execute")\n'
            'def seed_cases(task):\n    return ' + repr(cases) + '[task]\n'
        )
        audit = P.static_source_audit(code, {"witnesses": witnesses})
        self.assertEqual(audit["exact_seed_witness_overlaps"], 5)
        self.assertEqual(audit["reviewed_alphabet_size"], 71)

    def test_no_freeze_when_no_faults(self):
        p = P.recruitment_statistics()
        self.assertEqual(p["recruitment"]["currently_recruited_scored_faults"], 0)
        self.assertFalse(p["frozen_experiment_protocol"])
        self.assertFalse(p["recruitment"]["recruitment_authorized"])
        self.assertGreaterEqual(len(p["pending_gates"]), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
