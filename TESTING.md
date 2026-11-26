# Test report — v0.1.0

## Executed in the development environment (Linux)

- `python -m pytest -q`: 10 passed.
- `python -m compileall -q cleanflow main.py`: syntax check passed.

Covered: age filtering, changed-file rejection, approval membership and duplicate selections, cancellation, symbolic and hard links, replaced parent paths, nested folder sizes, simulated locked-file errors, and proportional non-overlapping treemap geometry.

The tests mock the recycling adapter. No actual Windows recycling, junction behavior, or Qt UI was exercised. PyQt6 is not installed in the development environment. This is not a Windows certification or complete security audit.

## Required Windows acceptance checklist

- [ ] Launch on Windows 10 or 11, without administrator permissions.
- [ ] Verify UI at 100% and 150% display scaling; tab navigation and contrast.
- [ ] Scan small fixture folders, then C:; compare logical sizes and free space.
- [ ] Verify drill-down, parent navigation, cancel, and close during scanning.
- [ ] Check access-denied folders, long paths, junctions and cloud placeholders.
- [ ] In disposable VM, create old/new temp fixtures, scan and check eligibility.
- [ ] Replace an approved file before cleanup; verify rejection.
- [ ] Check locked file handling, link rejection, and cancel during cleanup.
- [ ] Recycle one disposable file; verify Windows Recycle Bin and restoration.
- [ ] Verify behavior with Recycle Bin disabled or full before broader release; fail safely.
- [ ] Verify no cleanup is possible outside standard user Temp.

Do not enable broader cleanup rules until these checks pass.
