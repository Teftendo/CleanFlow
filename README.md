# Teftendo CleanFlow

**Disk analysis and conservative temporary-file cleanup for Windows.**

CleanFlow is a portfolio MVP built with Python and PyQt6. It combines a visual disk explorer and a review-first temporary-file cleaner in a dark desktop interface. No accounts, telemetry, advertisements, administrator privileges or network services are required.

> **Preview release — v0.1.0.** Core tests have been executed in a Linux environment; the Qt interface and Windows shell integration still require testing on Windows. Do not treat this as a production-grade cleaner. Back up important files and test in a disposable Windows VM before using cleanup on your main machine.

## Features

- **Disk Analyzer:** scan a drive or selected folder, display its real used/free volume space, and explore recursively measured logical file sizes. The squarified treemap uses area proportional to the displayed item sizes. Double-click a directory tile or table row to drill down. Use Parent folder to navigate back.
- **Smart Clean:** inspect the standard current user's `%LOCALAPPDATA%\Temp` directory for regular files not modified or accessed for at least 48 hours. Review and explicitly select files, then confirm a move to the Windows Recycle Bin. The interface reports moved files and errors separately.
- **Activity Log:** local, in-memory session history.
- **Responsive scanning:** filesystem jobs run in a QThread, with cooperative cancellation. A slow system call can delay cancellation.
- **Accessible navigation:** labelled controls and a tabular alternative to the mouse-driven map.

## Run on Windows 10 / 11

Install Python 3.11 or 3.12 (64-bit recommended). In a PowerShell window opened in the extracted project folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

If you have Python 3.11 instead, replace `-3.12` with `-3.11`. No activation or change to PowerShell execution policy is required. Run as a normal user, not administrator. The UI is in English for an international portfolio.

## Safe first run

1. In Disk Analyzer, select a small folder and run a scan; compare results with Explorer. Drill into a directory using the map or table.
2. Run Smart Clean's scan. Inspect candidates without selecting anything. Close applications before attempting cleanup.
3. Test recycling only in a disposable Windows VM with backed-up data and an enabled Recycle Bin. Start with a single disposable old temporary file. Verify it appears in the Recycle Bin and can be restored.
4. Review the Recycle Bin manually. Moving files there generally does **not** immediately free disk space. CleanFlow does not empty the bin or request permanent deletion.

## Safety model and known limitations

- Cleanup is restricted to the standard user profile's local Temp folder on a fixed Windows drive. A custom scan location is never a cleanup location. Nonstandard profiles are rejected.
- Nothing is preselected; every cleanup requires confirmation. Candidates are revalidated against their original identity, timestamps, size, containment and link attributes. Symlinks, Windows reparse points, hard-linked files, recent files and inaccessible files are skipped. Empty directories are not removed.
- Only the modern Send2Trash Windows backend is used. No legacy shell fallback. Actual recovery depends on Windows shell behavior and Recycle Bin configuration; it is not guaranteed. An old file is not necessarily unused, and an application may permit a file to be moved even while it is open. Close other applications first.
- Path revalidation reduces accidental risk but is not atomic with the shell operation; a concurrent path replacement remains a limitation. This is not a security boundary against malicious local processes. Do not run cleanup against actively changing or untrusted directories.
- Disk scanning is read-only, skips unavailable directories and links, counts logical size (not compressed, sparse, or allocated bytes), and deduplicates recognized hard links within each scan. Results can change as files change. Cancelled disk scans are marked partial; cancelled cleanup scans cannot be used for cleaning.
- The map shows up to 80 largest items; the table up to 10,000. Cleanup lists the first 5,000 largest candidates for review. Larger sets can be handled by subsequent scans. Scans can take time on large disks. There is no promise of performance improvement.
- No registry cleaning, system-folder cleanup, browser-profile cleaning, permanent-delete button, automatic cleaning, or duplicate-file deletion in this release.

## Architecture

```text
CleanFlow/
├── main.py                  # Application entry point
├── cleanflow/
│   ├── __init__.py
│   ├── core.py              # Scanner, file eligibility, recycling adapter
│   ├── treemap.py           # Pure squarified rectangle layout
│   └── ui.py                # Qt pages, drawing, background workers
├── tests/test_core.py       # Isolated safety and geometry tests
├── requirements.txt
├── requirements-dev.txt
├── TESTING.md
└── README.md
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use isolated pytest temporary directories and a mock recycle function; they do not delete real user files. See [TESTING.md](TESTING.md) for the results and manual checklist. 

## Roadmap

After Windows validation: add a dedicated large-file search, additional explicitly documented cache providers, persistent history, a reviewed duplicate-file finder, improved scan performance, packaging and screenshots of real results. No speculative cleanup rules will be enabled by default.

## License

A license has not yet been selected by the project owner. Choose an appropriate license (e.g. MIT) before publishing as open source. Review the PyQt6 GPL/commercial licensing terms and dependency licenses before distribution.
