# Phase 2H-E2 — write-once timeout recovery v1.1

## Why this exists

The original `phase2h_e2_unified_v1.py` acquired 83 Gemini responses and then raised a
`TimeoutError` during `PH2HE2-084`. It created `attempts/PH2HE2-084/reservation.json`
before making the API request; it **did not receive an HTTP status or body**. The
original `--audit` and `--report` correctly refuse to proceed, reporting
`AMBIGUOUS RESERVATION`. This is not proof that Google did or did not process or bill
request 084.

This recovery **never deletes/overwrites** the original design, old runner,
authorization, attempts 001–083, or reservation for 084. It explicitly records
`INDETERMINATE_TRANSPORT_TIMEOUT` **without making up an API response** and, after
interactive owner consent, can send only previously unreserved requests 085–100.
No more than 100 original slots are used, with no retries. The original
acquisition authorization remains pinned and the recovery authorization is
additional, versioned evidence. The old runner remains intentionally unable to
`--audit` the resumed ledger: use the v1.1 recovery auditor instead.

**No program execution, Docker, oracle evaluation, search-scoring, or claims of
natural semantic fault yield are included.** This is an acquisition continuity
utility, not permission to perform future benchmark-specific validation.

## Step 1 — install, verify, test (no network)

Download `phase2h_e2_recovery_v1_1.zip` into `~/Downloads`, then:

```bash
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_e2_recovery_v1_1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_E2_RECOVERY_V1_1.txt
.venv/bin/python -m unittest -v test_phase2h_e2_unified_v1 test_phase2h_e2_recovery_v1_1
.venv/bin/python phase2h_e2_recovery_v1_1.py --inspect
```

Expect **56 offline tests** and an inspect report with **83 verified settled
slots**, an outstanding `PH2HE2-084`, and a blocked status. If inspect reports
something else, STOP and preserve all existing files; do not proceed.

## Step 2 — explicit human acceptance of the unknown request

If you accept that **request 084 may have been processed and billed** despite
having no response, and you choose to count the slot as indeterminate rather
than retry it:

```bash
.venv/bin/python phase2h_e2_recovery_v1_1.py --acknowledge-timeout
```

Interactive prompt requires the exact phrase:

```text
ACKNOWLEDGE PH2HE2-084 UNKNOWN SKIP WITHOUT RETRY CONTINUE 085-100
```

This writes, once only:

- `results/phase2h/e2_unified_v1/recovery_authorization_v1_1.json`
- `results/phase2h/e2_unified_v1/attempts/PH2HE2-084/timeout_settlement_v1_1.json`

It **does not** add a `result.json`, `response.raw.json`, or source file for
request 084 and makes no API request itself. Inspect again:

```bash
.venv/bin/python phase2h_e2_recovery_v1_1.py --inspect
```

Expect 84 settled slots (83 `RECEIVED`, one
`INDETERMINATE_TRANSPORT_TIMEOUT`), no outstanding ambiguity.

## Step 3 — send only unreserved requests 085–100

After owner consent and a clean audit:

```bash
.venv/bin/python phase2h_e2_recovery_v1_1.py --resume-all
.venv/bin/python phase2h_e2_recovery_v1_1.py --inspect
```

`--resume-all` can make up to **16 new Gemini API requests**, using the existing
Google API key and the originally authorized model and prompts. **No price cap is
implemented.** It does not retry 084, adjust temperatures or prompts, or permit
model-generated code to execute. You may also use `--resume-next` to send one
new request at a time.

If *any* later request times out, preserve that later reservation too. Do not
rerun or delete it: the v1.1 auditor will block, and a further reviewed
recovery decision is required. A received HTTP error is recorded and the batch
stops; do not conceal it.

## Step 4 — freeze recovered acquisition evidence

Only when `--inspect` reports exactly **100/100 original slots**, with **one
indeterminate outcome for 084**, run:

```bash
.venv/bin/python phase2h_e2_recovery_v1_1.py --snapshot-results
```

Expected marker:

```text
PHASE 2H-E2 v1.1 RECOVERED ACQUISITION SNAPSHOT: VERIFIED
```

Saved to:

```text
/Users/jo/ResearchEvidence/phase2h_e2_recovered_acquisition_v1_1
```

The snapshot includes the original v1 runner, v1.1 recovery runner, frozen
plan, acquisition and recovery authorization, 50 prompts, every reservation,
every observed API response and derived source, and the **actual unknown**
settlement at 084. It is a local write-once evidence copy; back it up off-device
for stronger archival integrity.

## Interpretation

- `RECEIVED` means an API response was saved. It does **not** mean the generated
  code is correct.
- `SYNTAX_OR_ENCODING_ERROR` for `PH2HE2-083` is a static artifact finding,
  not a semantically reproduced programming fault.
- `INDETERMINATE_TRANSPORT_TIMEOUT` is a missing API response and **not** a
  program failure, a successful program generation, or a definitive API error.
- After recovery, use **the v1.1 recovery script**, never the old v1 acquisition
  runner, on this ledger.
- Results in Phases 2H-C, 2H-D and 2H-E1 remain untouched.

Offline tests are mocked; no real Gemini requests can be made by test cases.
