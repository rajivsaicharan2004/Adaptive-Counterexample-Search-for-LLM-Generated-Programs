# Phase 2H-B: Google Gemini acquisition pilot v2

This package is a **new, separate, development-only, 16-attempt** pilot, not a patch to Phase 2H-B OpenAI v1. It requires the previously completed local Phase 2H-A evidence and the recorded OpenAI failure `PH2HB-001`. It does not rerun, remove, or alter OpenAI v1 or any Phase 2F/2G evidence.

## Files

- `phase2h_b_gemini_v2.py`: provider-specific write-once pilot, source/plan checks, and guarded one-call acquisition.
- `test_phase2h_b_gemini_v2.py`: offline tests and in-memory simulated API acquisition; no Google network traffic.
- `phase2h_a_registry_v1.py`: unchanged, SHA-256-pinned Phase 2H-A registry helper.
- `SHA256SUMS_PHASE2H_B_GEMINI_V2.txt`: hashes of all distributable files.

## Scope and reproducibility

- Google **Gemini Developer API** via `generativelanguage.googleapis.com` using `x-goog-api-key`, model `gemini-3.8-flash`, native REST `generateContent`.
- Authentication: `GOOGLE_API_KEY` first, `GEMINI_API_KEY` fallback. Conflicting values are rejected. No OpenAI key is used.
- 16 new slots `PH2HG-001` … `PH2HG-016` (2 per each of 8 development tasks), max output 4096 tokens per request, no automatic retries.
- `sampling_seed` in the plan is a **local slot identifier**; this implementation does not send a seed to Gemini. Hence repeatable prompt and settings do not imply repeatable generated text.
- Original Phase 2F development task prompts are hash-checked. They include public examples: this pilot **is not blind**.
- Every attempt gets a write-once reservation before network I/O; interrupted/ambiguous requests are never silently repeated. HTTP errors, missing outputs, duplicates and syntax-invalid sources are retained.
- Collection does **not** execute, import, or evaluate model-generated Python. No Docker, oracle, validation, or heldout access. No scored fault admission.
- Potential Gemini API charges and model availability depend on the API key's Google project/tier. The code limits attempts/tokens but **cannot guarantee a dollar cap**. Check your account billing controls before authorization.
- Snapshots are local hash-verified copies; not immutable off-device backups.

## Commands (Mac VS Code, from the Research project)

```sh
cd /Users/jo/projects/Research
unzip -n ~/Downloads/phase2h_b_gemini_v2.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_B_GEMINI_V2.txt
.venv/bin/python -m unittest -v test_phase2h_b_gemini_v2
.venv/bin/python phase2h_b_gemini_v2.py --preflight
.venv/bin/python phase2h_b_gemini_v2.py --prepare
.venv/bin/python phase2h_b_gemini_v2.py --verify
.venv/bin/python phase2h_b_gemini_v2.py --dry-run
.venv/bin/python phase2h_b_gemini_v2.py --snapshot-design
```

**Stop here** for research plan review. Next, only with explicit approval of the Gemini plan and potential API charges:

```sh
.venv/bin/python phase2h_b_gemini_v2.py --authorize
```

For one request, arrange for `GOOGLE_API_KEY` to be present in the child process environment; never paste it into this chat or commit it to git. If `.env` is present, the following process-only wrapper can load it without printing secrets (it needs `python-dotenv`), or prompt via `getpass`:

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
import os
from getpass import getpass
import subprocess
key = os.environ.get('GOOGLE_API_KEY', '').strip() or os.environ.get('GEMINI_API_KEY', '').strip()
if not key and Path('.env').is_file():
    try:
        from dotenv import dotenv_values
    except ImportError:
        pass
    else:
        vals = dotenv_values('.env')
        key = (vals.get('GOOGLE_API_KEY') or vals.get('GEMINI_API_KEY') or '').strip()
if not key:
    key = getpass('Google Gemini API key (hidden): ').strip()
if not key:
    raise SystemExit('No key; no request sent.')
env = dict(os.environ)
env.pop('GEMINI_API_KEY', None)
env['GOOGLE_API_KEY'] = key
subprocess.run(['.venv/bin/python', 'phase2h_b_gemini_v2.py', '--acquire-next'], env=env, check=True)
PY
.venv/bin/python phase2h_b_gemini_v2.py --audit
```

If a request is reserved but does not record a completed ledger entry, **STOP and preserve evidence**. Do not delete reservations or automatically retry. Repeat `--acquire-next` only after auditing each completed attempt, until the separately approved acquisition limit is reached. Once all 16 slots are complete, use `--snapshot-acquisition` exactly once.

Do not run legacy `phase2h_b_pilot_v1.py --acquire-next` again. The historical OpenAI HTTP 429 failure is preserved and remains a separate acquisition stratum.
