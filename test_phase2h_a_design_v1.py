"""No-network, no-Docker, no-candidate-execution Phase 2H-A unit tests."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phase2h_a_registry_v1 as R
import phase2h_a_design_v1 as P


class RegistryTests(unittest.TestCase):
    def meta(self, attempt="A001", outcome="RECEIVED", origin="prospective_llm_generated"):
        return {
            "acquisition_attempt_id": attempt,
            "task_id": "HumanEval/129",
            "origin": origin,
            "model_id_or_mutator": "test_model_v1",
            "acquisition_policy_id": "pilot_draft",
            "output_status": outcome,
            "generation_prompt_sha256": "1" * 64,
            "mutation_spec_sha256": "2" * 64,
            "sampling_seed": 12,
        }

    def test_eight_development_tasks_only(self):
        self.assertEqual(len(R.TASKS), 8)
        bad = self.meta()
        bad["task_id"] = "HumanEval/0"
        with self.assertRaises(ValueError):
            R.validate_attempt_metadata(bad)

    def test_llm_must_record_prompt_digest(self):
        meta = self.meta()
        del meta["generation_prompt_sha256"]
        with self.assertRaises(ValueError):
            R.validate_attempt_metadata(meta)

    def test_mutation_must_record_spec_digest(self):
        meta = self.meta(origin="noncalibration_synthetic_mutations")
        del meta["mutation_spec_sha256"]
        with self.assertRaises(ValueError):
            R.validate_attempt_metadata(meta)

    def test_reject_bool_seed_and_invalid_identifiers(self):
        meta = self.meta()
        meta["sampling_seed"] = True
        with self.assertRaises(ValueError):
            R.validate_attempt_metadata(meta)
        meta["sampling_seed"] = 2
        meta["acquisition_attempt_id"] = "../escape"
        with self.assertRaises(ValueError):
            R.validate_attempt_metadata(meta)

    def test_static_ast_catches_reformatted_duplicate(self):
        a = R.static_source_fingerprint(b'def f(x):\n    return x + 1\n')
        b = R.static_source_fingerprint(b'def f(x): return x + 1\n')
        self.assertNotEqual(a["code_sha256"], b["code_sha256"])
        self.assertEqual(a["ast_normalized_sha256"], b["ast_normalized_sha256"])
        self.assertEqual(a["syntax_status"], "PARSE_OK")

    def test_syntax_error_is_retained(self):
        entry = R.record_attempt(self.meta(), b'def f(:\n pass\n')
        self.assertEqual(entry["static_intake"]["syntax_status"], "PARSE_FAILED")
        self.assertEqual(entry["validation_status"], "NOT_EVALUATED")
        self.assertFalse(entry["eligible_for_scoring"])

    def test_missing_output_and_api_error_retained(self):
        for status in ("NO_OUTPUT", "API_ERROR", "REJECTED_BY_ACQUISITION_GATE"):
            entry = R.record_attempt(self.meta(outcome=status), source=None)
            self.assertIsNone(entry["static_intake"])
            self.assertFalse(entry["verified_fault"])
        with self.assertRaises(ValueError):
            R.record_attempt(self.meta(outcome="RECEIVED"), source=None)
        with self.assertRaises(ValueError):
            R.record_attempt(self.meta(outcome="API_ERROR"), source=b"pass")

    def test_limit_source_size(self):
        with self.assertRaises(ValueError):
            R.static_source_fingerprint(b"a" * (R.MAX_SOURCE_BYTES + 1))

    def test_duplicate_attempt_id_cannot_replace(self):
        entry = R.record_attempt(self.meta(), b"pass\n")
        ledger = R.register_in_memory([], entry)
        with self.assertRaises(ValueError):
            R.register_in_memory(ledger, entry)
        self.assertEqual(len(ledger), 1)

    def test_retains_source_ast_and_error_attrition(self):
        one = R.record_attempt(self.meta("A001"), b"x = 1\n")
        two = R.record_attempt(self.meta("A002"), b"x=1\n")
        three = R.record_attempt(self.meta("A003"), b"x = 1\n")
        four = R.record_attempt(self.meta("A004", "NO_OUTPUT"), None)
        five = R.record_attempt(self.meta("A005"), b"def f(:")
        ledger = []
        for item in (one, two, three, four, five):
            ledger = R.register_in_memory(ledger, item)
        stats = R.summarize_ledger(ledger)
        self.assertEqual(stats["attempts_total"], 5)
        self.assertEqual(stats["exact_source_duplicate_attempts"], 1)
        self.assertEqual(stats["ast_duplicate_attempts"], 2)
        self.assertEqual(stats["static_syntax_failures"], 1)
        self.assertEqual(stats["confirmed_faults"], 0)
        self.assertEqual(stats["outcomes"]["NO_OUTPUT"], 1)

    def test_no_scored_insertion(self):
        entry = R.record_attempt(self.meta(), b"pass")
        entry["eligible_for_scoring"] = True
        with self.assertRaises(ValueError):
            R.register_in_memory([], entry)

    def test_serialization_deterministic(self):
        a = R.canonical({"z": 1, "a": [2, 3]})
        b = R.canonical({"a": [2, 3], "z": 1})
        self.assertEqual(a, b)
        self.assertEqual(hashlib.sha256(a).hexdigest(), R.sha(a))


class DesignTests(unittest.TestCase):
    def test_pins_and_no_authorization_flags(self):
        protocol = P.acquisition_protocol()
        self.assertEqual(protocol["scope"], "eight_registered_development_tasks_only")
        self.assertEqual(len(protocol["development_task_ids"]), 8)
        self.assertFalse(any(protocol["approval_gates"].values()))
        self.assertEqual(P.empty_ledger()["attempts"], [])
        self.assertEqual(P.empty_ledger()["prospective_scored_development_faults"], [])
        self.assertNotIn("uniform_domain_random", protocol["proposed_method_names"])

    def test_registry_never_imports_or_executes_candidate(self):
        src = Path(R.__file__).read_text()
        for forbidden in ("import docker", "import subprocess", "import openai", "import phase2f_oracles_v1",
                          "exec(", "eval(", "subprocess.run(", "importlib.import_module("):
            self.assertNotIn(forbidden, src)

    def test_frozen_inputs_protected_with_digests(self):
        self.assertEqual(P.PINNED["results/phase2g/phase2g_d_design_manifest_v1.json"],
                         "a919f5ec8b99158c531420c4613d9269f9f1c02177500835d06888118471c968")
        self.assertEqual(P.PREVIOUS_SNAPSHOT_HASH,
                         "22fac7c1866971283d6e91d189e5314491f5d924ce7c98d23e37e9e95aded0b7")

    def test_predecessor_hash_pin_scope(self):
        self.assertEqual(len(P.PINNED), 8)
        self.assertEqual(len(P.OUTPUTS), 4)
        self.assertIn("phase2g_d_generators_v1.py", P.PINNED)
        self.assertIn("results/phase2g/phase2g_d_design_manifest_v1.json", P.PINNED)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class WorkflowFixtureTests(unittest.TestCase):
    """Synthetic filesystem fixture; never touches oracles, candidates, or Docker."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "Research"
        self.root.mkdir()
        self.snap_prev = Path(self.temp.name) / "prior_snapshot"
        self.snap_new = Path(self.temp.name) / "snapshot_out"
        fixture_inputs = {
            "results/phase2g/phase2g_d_domain_registry_v1.json": {"domains": {}},
            "results/phase2g/phase2g_d_leakage_audit_v1.json": {"audit": {"exact_seed_witness_overlaps": 5}},
            "results/phase2g/phase2g_d_generator_protocol_v1.json": {
                "baseline_revision": {"phase2g_d_corrected_id": "registered_grammar_random"},
                "candidate_execution_authorized": False, "method_implementations_authorized": False,
            },
            "results/phase2g/phase2g_d_recruitment_and_statistics_v1.json": {
                "recruitment": {"currently_recruited_scored_faults": 0,
                                "recruitment_authorized": False,
                                "development_task_ids": list(R.TASKS)},
                "execute_any_candidate": False, "model_calls_authorized": False,
                "validation_heldout_access": False,
            },
            "results/phase2g/phase2g_d_design_manifest_v1.json": {
                "scored_faults": 0, "final_protocol_frozen": False,
            },
        }
        for name, obj in fixture_inputs.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(R.canonical(obj))
        (self.root / "results/phase2g/phase2g_d_review_gates_v1.md").write_text("fixture\n")
        for name in ("phase2g_d_generators_v1.py", "phase2g_d_protocol_v1.py"):
            (self.root / name).write_bytes(b"synthetic predecessor source fixture\n")
        for name in ("phase2h_a_registry_v1.py", "phase2h_a_design_v1.py",
                     "test_phase2h_a_design_v1.py", "README_PHASE2H_A.md"):
            shutil.copyfile(Path(__file__).parent / name, self.root / name)
        self.pinned = {}
        for name in P.PINNED:
            raw = (self.root / name).read_bytes()
            self.pinned[name] = R.sha(raw)
        inventory = {}
        for name in list(self.pinned) + ["extra1.txt", "extra2.txt", "extra3.txt", "extra4.txt"]:
            dest = self.snap_prev / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name in self.pinned:
                data = (self.root / name).read_bytes()
            else:
                data = b"synthetic predecessor evidence\n"
            dest.write_bytes(data)
            inventory[name] = R.sha(data)
        previous_manifest = {
            "record_type": "PHASE2G_D_LOCAL_SNAPSHOT_MANIFEST_V1",
            "status": "DESIGN_ONLY_NOT_FROZEN_NOT_EXECUTION_AUTHORIZED",
            "count": 12,
            "evidence_file_sha256": inventory,
        }
        manifest_bytes = R.canonical(previous_manifest)
        (self.snap_prev / "SNAPSHOT_MANIFEST.json").write_bytes(manifest_bytes)
        self.patches = [
            patch.object(P, "ROOT", self.root),
            patch.object(P, "RESULTS", self.root / "results/phase2h"),
            patch.object(P, "PINNED", self.pinned),
            patch.object(P, "PREVIOUS_SNAPSHOT", self.snap_prev),
            patch.object(P, "PREVIOUS_SNAPSHOT_HASH", R.sha(manifest_bytes)),
            patch.object(P, "SNAPSHOT", self.snap_new),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_preflight_read_only_then_build_verify_snapshot(self):
        before = sorted(str(x.relative_to(self.root)) for x in self.root.rglob("*") if x.is_file())
        result = P.preflight()
        after = sorted(str(x.relative_to(self.root)) for x in self.root.rglob("*") if x.is_file())
        self.assertEqual(before, after)
        self.assertEqual(result["pinned_project_inputs"], 8)
        P.create()
        digest = P.verify()
        self.assertEqual(len(digest), 64)
        P.snapshot()
        manifest = json.loads((self.snap_new / "SNAPSHOT_MANIFEST.json").read_text())
        self.assertEqual(manifest["count"], 10)
        self.assertEqual(manifest["design_manifest_sha256"], digest)

    def test_symlink_alias_root_resolves_consistently(self):
        """Simulate macOS /var -> /private/var temp-directory aliases."""
        alias = Path(self.temp.name) / "Research_alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with (patch.object(P, "ROOT", alias),
              patch.object(P, "RESULTS", alias / "results/phase2h")):
            self.assertEqual(P.preflight()["pinned_project_inputs"], 8)
            P.create()
            self.assertEqual(len(P.verify()), 64)
            P.snapshot()
            self.assertTrue((self.snap_new / "SNAPSHOT_MANIFEST.json").is_file())

    def test_reject_modified_predecessor(self):
        name = "results/phase2g/phase2g_d_review_gates_v1.md"
        (self.root / name).write_text("tampered\n")
        with self.assertRaises(ValueError):
            P.preflight()

    def test_create_does_not_overwrite(self):
        P.create()
        first = (self.root / "results/phase2h/phase2h_a_design_manifest_v1.json").read_bytes()
        with self.assertRaises(ValueError):
            P.create()
        self.assertEqual((self.root / "results/phase2h/phase2h_a_design_manifest_v1.json").read_bytes(), first)
