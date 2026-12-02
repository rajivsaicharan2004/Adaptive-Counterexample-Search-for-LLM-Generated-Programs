"""Phase 2H-A pure, offline acquisition-ledger primitives.

This module DOES NOT call a model, import/execute a candidate, or use Docker.
It defines how later authorized acquisitions must be recorded, including failed
attempts, parse failures and duplicates. No scored-fault admission is provided.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from typing import Any

TASKS = (
    "HumanEval/129", "HumanEval/69", "HumanEval/112", "HumanEval/90",
    "HumanEval/111", "HumanEval/74", "HumanEval/148", "HumanEval/150",
)
ORIGINS = ("prospective_llm_generated", "noncalibration_synthetic_mutations")
OUTPUT_STATUSES = ("RECEIVED", "NO_OUTPUT", "API_ERROR", "REJECTED_BY_ACQUISITION_GATE")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
MAX_SOURCE_BYTES = 131072


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


def validate_attempt_metadata(metadata: dict) -> None:
    """Require provenance, including a unique attempt even for no-output calls."""
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be an object")
    for name in ("acquisition_attempt_id", "task_id", "origin", "model_id_or_mutator",
                 "acquisition_policy_id", "output_status"):
        if not isinstance(metadata.get(name), str) or not metadata[name]:
            raise ValueError(f"Required nonempty field missing: {name}")
    for name in ("acquisition_attempt_id", "model_id_or_mutator", "acquisition_policy_id"):
        if not IDENTIFIER.fullmatch(metadata[name]):
            raise ValueError(f"Invalid identifier: {name}")
    if metadata["task_id"] not in TASKS:
        raise ValueError("Task outside the eight approved development task IDs")
    if metadata["origin"] not in ORIGINS:
        raise ValueError("Unknown origin")
    if metadata["output_status"] not in OUTPUT_STATUSES:
        raise ValueError("Unknown acquisition outcome")
    if metadata["origin"] == "prospective_llm_generated":
        value = metadata.get("generation_prompt_sha256")
        if not isinstance(value, str) or not HEX64.fullmatch(value):
            raise ValueError("LLM acquisition needs exact generation prompt hash")
    else:
        value = metadata.get("mutation_spec_sha256")
        if not isinstance(value, str) or not HEX64.fullmatch(value):
            raise ValueError("Mutation acquisition needs exact mutator spec hash")
    if "sampling_seed" in metadata and metadata["sampling_seed"] is not None:
        if type(metadata["sampling_seed"]) is not int:
            raise ValueError("sampling_seed must be an integer (bool forbidden)")


def static_source_fingerprint(source: bytes) -> dict:
    """Inspect source as DATA, not as executable code; cap size before parsing.

    Syntax errors are retained as acquisition outcomes, not discarded.
    AST digest is a version-dependent duplicate heuristic, not a correctness
    oracle or a proof of behavioral equivalence.
    """
    if not isinstance(source, bytes):
        raise TypeError("candidate source must be raw bytes")
    if len(source) > MAX_SOURCE_BYTES:
        raise ValueError("Source exceeds offline intake cap; still log attempt elsewhere")
    result = {
        "code_sha256": sha(source),
        "source_size_bytes": len(source),
        "python_ast_version": f"{sys.version_info.major}.{sys.version_info.minor}",
        "ast_normalized_sha256": None,
        "syntax_status": "UNKNOWN",
        "syntax_error_type": None,
    }
    try:
        text = source.decode("utf-8", errors="strict")
        tree = ast.parse(text, mode="exec")
        normalized = ast.dump(tree, annotate_fields=True, include_attributes=False)
        result["syntax_status"] = "PARSE_OK"
        result["ast_normalized_sha256"] = sha(normalized.encode("utf-8"))
    except (UnicodeDecodeError, SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        result["syntax_status"] = "PARSE_FAILED"
        result["syntax_error_type"] = type(exc).__name__
    return result


def record_attempt(metadata: dict, source: bytes | None = None) -> dict:
    """Construct an unverified, unscored ledger entry with no side effects."""
    validate_attempt_metadata(metadata)
    outcome = metadata["output_status"]
    if (outcome == "RECEIVED") != (source is not None):
        raise ValueError("RECEIVED requires raw source; other statuses require no source")
    entry = {
        "record_type": "PHASE2H_A_UNVERIFIED_ACQUISITION_ATTEMPT_V1",
        "provenance": dict(metadata),
        "static_intake": static_source_fingerprint(source) if source is not None else None,
        "validation_status": "NOT_EVALUATED",
        "verified_fault": False,
        "fault_confirmation_reference": None,
        "eligible_for_scoring": False,
        "scored_candidate": False,
        "discovery_witness_exposed_to_search": False,
    }
    return entry


def register_in_memory(ledger: list[dict], entry: dict) -> list[dict]:
    """Append-only *in memory*. File writes remain blocked in design stage."""
    if not isinstance(ledger, list) or not isinstance(entry, dict):
        raise TypeError("Invalid ledger or entry")
    if entry.get("record_type") != "PHASE2H_A_UNVERIFIED_ACQUISITION_ATTEMPT_V1":
        raise ValueError("Unrecognized entry type")
    if entry.get("validation_status") != "NOT_EVALUATED" or entry.get("verified_fault") is not False:
        raise ValueError("Only unverified attempt entries may be registered")
    if entry.get("eligible_for_scoring") is not False:
        raise ValueError("Scoring cannot be approved by this registry")
    attempt = entry["provenance"]["acquisition_attempt_id"]
    if any(old["provenance"]["acquisition_attempt_id"] == attempt for old in ledger):
        raise ValueError("Duplicate acquisition attempt ID")
    return [*ledger, json.loads(canonical(entry))]


def summarize_ledger(ledger: list[dict]) -> dict:
    seen_source: dict[str, str] = {}
    seen_ast: dict[str, str] = {}
    source_duplicates = 0
    ast_duplicates = 0
    statuses = {key: 0 for key in OUTPUT_STATUSES}
    syntax_failures = 0
    for entry in ledger:
        if entry["verified_fault"] or entry["eligible_for_scoring"]:
            raise ValueError("Cannot summarize an unauthorized scored cohort")
        statuses[entry["provenance"]["output_status"]] += 1
        fp = entry["static_intake"]
        if fp is None:
            continue
        if fp["syntax_status"] == "PARSE_FAILED":
            syntax_failures += 1
        source_hash = fp["code_sha256"]
        if source_hash in seen_source:
            source_duplicates += 1
        else:
            seen_source[source_hash] = entry["provenance"]["acquisition_attempt_id"]
        ast_hash = fp["ast_normalized_sha256"]
        if ast_hash is not None:
            if ast_hash in seen_ast:
                ast_duplicates += 1
            else:
                seen_ast[ast_hash] = entry["provenance"]["acquisition_attempt_id"]
    return {
        "attempts_total": len(ledger),
        "outcomes": statuses,
        "static_syntax_failures": syntax_failures,
        "exact_source_duplicate_attempts": source_duplicates,
        "ast_duplicate_attempts": ast_duplicates,
        "confirmed_faults": 0,
        "scored_faults": 0,
        "interpretation": "AST hash detects syntactic similarity only; behavioral deduplication requires separately authorized validation.",
    }
