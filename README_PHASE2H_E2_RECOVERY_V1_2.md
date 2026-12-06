# Phase 2H-E2 — second timeout recovery v1.2 (slot 096)

## Observed real-world context

After the original `PH2HE2-084` Google Gemini POST timed out, the user installed
v1.1, explicitly accepted the unknown outcome, and acquired candidates
`PH2HE2-085` through `PH2HE2-095`. A second `TimeoutError` occurred at
`PH2HE2-096` *after* creating its reservation, before a response was
received. The final v1.1 audit recorded **95 settled slots** (94 `RECEIVED`,
one `INDETERMINATE_TRANSPORT_TIMEOUT` for 084) and a second ambiguous
reservation at **096**. Slots 097–100 have not been reserved.

This package does **not** retry 084 or 096, fabricate HTTP responses, delete or
modify existing records, change frozen prompts/sampling conditions, call OpenAI,
execute generated code, run Docker, label semantic faults, or authorize
benchmark-scored testing. It can optionally send **at most four** new Gemini
POSTs for the originally planned slots 097–100, after new interactive consent.
Both unknown slots may have generated a response and/or been billed; that cannot
be inferred from a local read timeout.

**Important distinction:** The uploaded terminal log includes unit-test mock
outputs with a different plan hash. The authoritative *real acquisition*
ending in the last v1.1 audit has plan SHA256:
`846df602b9bdb119daf1583a067ef300b7d8d97fb8843f52c686d368ac8d22e5`
and original authorization SHA256:
`c298f918dc8a0eaeb1aed44f1d11485135adc661637e4d15433c2737d9be1d3a`.
If the first v1.2 `--inspect` shows a different plan, different ledger counts,
or any additional pending slot, **STOP** and preserve the ledger. Do not
continue with the steps below.

## 1. Install and perform offline checks

Put `phase2h_e2_recovery_v1_2.zip` in your Downloads folder, then run:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e2_recovery_v1_2.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E2_RECOVERY_V1_2.txt
.venv/bin/python -m unittest -q test_phase2h_e2_unified_v1 test_phase2h_e2_recovery_v1_1 test_phase2h_e2_recovery_v1_2
.venv/bin/python phase2h_e2_recovery_v1_2.py --inspect
```

Expect **67 offline tests, OK**, and in the *last*, real inspect:

```
PHASE 2H-E2 v1.2 RECOVERY AUDIT: BLOCKED
Verified settled slots: 95 / 100 | Outstanding ambiguous: PH2HE2-096
Status: {"INDETERMINATE_TRANSPORT_TIMEOUT": 1, "RECEIVED": 94}
```

The tests use fake plans and fake API transports. Test log hashes are not the
real-plan hash. The pinned v1 and v1.1 source files are checked byte-for-byte
and must **not** be edited or replaced.

## 2. Explicitly authorize the second unknown outcome

Only after matching the real audit above, and only if you approve accounting
for slot 096 without a response/retry, run:

```bash
.venv/bin/python phase2h_e2_recovery_v1_2.py --acknowledge-timeout
```

Type this exact phrase when prompted by `/dev/tty`:

```
ACKNOWLEDGE PH2HE2-096 UNKNOWN SKIP WITHOUT RETRY CONTINUE 097-100
```

This creates exactly two new write-once evidence files:

- `results/phase2h/e2_unified_v1/recovery_authorization_v1_2.json`
- `results/phase2h/e2_unified_v1/attempts/PH2HE2-096/timeout_settlement_v1_2.json`

It checks both against the frozen original plan, v1.1 recovery records,
reservations, and its own runner hash. `PH2HE2-084` continues to have the
v1.1 settlement; `PH2HE2-096` receives an explicitly distinguished v1.2
settlement. Neither receives an invented `result.json` or `response.raw.json`.
No model call occurs during consent.

Verify immediately:

```bash
.venv/bin/python phase2h_e2_recovery_v1_2.py --inspect
```

Expect **96 / 100 settled, no outstanding ambiguity**, and two indeterminate
timeouts plus 94 `RECEIVED` responses.

## 3. Continue only unreserved slots 097–100

The following command makes up to four new, potentially billable Google Gemini
requests, within the **original** 100-slot authorization and the **additional**
owner recovery consent. It cannot enforce a dollar cost ceiling.

```bash
.venv/bin/python phase2h_e2_recovery_v1_2.py --resume-all
.venv/bin/python phase2h_e2_recovery_v1_2.py --inspect
```

Alternatively, `--resume-next` sends just one fresh request.

If a later network timeout occurs, **do not retry**, rerun the batch, or
remove its reservation. Stop, preserve all records, and review the new pending
slot. This v1.2 package authorizes only the observed second timeout at 096.

If all four fresh requests return `RECEIVED`, the final totals will be
**100 settled slots: 98 received responses and two indeterminate unknowns**.
Static syntax/shape validity is reported separately and must not be
represented as semantically reproduced bugs. Some BigCodeBench-Hard responses
were already statically invalid; preserve them as natural model outcomes.

## 4. Freeze the recovered acquisition snapshot

Only after `--inspect` reports **100 / 100** and no unresolved reservations:

```bash
.venv/bin/python phase2h_e2_recovery_v1_2.py --snapshot-results
```

Expected marker:

```
PHASE 2H-E2 v1.2 RECOVERED ACQUISITION SNAPSHOT: VERIFIED
```

Write-once snapshot destination:
`/Users/jo/ResearchEvidence/phase2h_e2_recovered_acquisition_v1_2`.

The inventory includes the original v1 runner, v1.1 and v1.2 recovery runners,
frozen plan, original and two recovery authorizations, 50 frozen prompt files,
100 reservations, 2 distinct indeterminate settlements, every observed raw
response and its source, and verified SHA-256 evidence. The snapshot must
not be edited or re-created.

## Research interpretation

- A timeout is an **unknown response and unknown billing status**, not a model
  failure, a generated program, or a correctness result.
- `RECEIVED` plus static shape validity is **not semantic correctness**.
- BigCodeBench-Hard requires reviewed pinned dependencies; LiveCodeBench
  requires an I/O-appropriate checker; MBPP+ requires reviewed expected outputs.
- No benchmark-specific candidate execution or fault search is authorized by
  this acquisition recovery.
- Phase 2H-C, 2H-D and 2H-E1 snapshots stay untouched.
