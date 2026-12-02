# Phase 2H-A macOS test-fixture path hotfix (v1.1)

The original 2H-A unit-test workflow fails on some macOS systems because temporary directories under `/var/folders/...` have canonical paths under `/private/var/folders/...`. The three containment checks in `phase2h_a_design_v1.py` used `path.resolve().is_relative_to(ROOT)` instead of `path.resolve().is_relative_to(ROOT.resolve())`. This falsely rejects ordinary fixture files when their roots use a symlink alias. No registered research evidence was changed.

This hotfix replaces only the offline design builder and its tests, adds a symlinked-temporary-root regression test, and supplies a new checksum manifest. It does **not** authorize model calls, Docker execution, candidate execution, scored search, or held-out access. The original `phase2h_a_registry_v1.py` and `README_PHASE2H_A.md` remain unchanged.

## Safe install (before any Phase 2H-A `--create`)

```sh
cd /Users/jo/projects/Research
printf '%s  %s\n' \
 'b5c2e61c876d10056f2b3ec5301491209f794f70a2cbeb34faedc0f5f4104d03' 'phase2h_a_design_v1.py' \
 '2b8a3a83fed7909f6205a20a97746c718a7e4c122168e70531c1e6f79a8e1ee1' 'test_phase2h_a_design_v1.py' \
 | shasum -a 256 -c -
# If both original checksums pass and you have not run --create:
unzip -o ~/Downloads/phase2h_a_macos_fix_v1_1.zip
shasum -a 256 -c SHA256SUMS_PHASE2H_A_V1_1.txt
.venv/bin/python -m unittest -v test_phase2h_a_design_v1
.venv/bin/python phase2h_a_design_v1.py --preflight
```

Do not run `--create` or `--snapshot` if tests or preflight fail. If Phase 2H-A outputs already exist, do not patch the builder without explicit reconciliation of the existing manifest hashes.

For a successful preflight, continue once with `--create`, once with `--verify`, and once with `--snapshot`.
