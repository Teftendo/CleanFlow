"""Read-only scanning and narrowly scoped, explicitly approved recycling."""
from __future__ import annotations
import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Callable

REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
MIN_AGE_SECONDS = 48 * 3600


def unsafe_link(s: os.stat_result) -> bool:
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, 'st_file_attributes', 0) & REPARSE)


def checked_path(path: Path) -> os.stat_result:
    """Reject symlinks/junctions in every component, including the root."""
    path = Path(os.path.abspath(path))
    for part in [*reversed(path.parents), path]:
        s = part.lstat()
        if unsafe_link(s):
            raise ValueError(f'Link or reparse point: {part}')
    return s


def identity(s: os.stat_result) -> tuple[int, int, int, int, int]:
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def root_identity(s: os.stat_result) -> tuple[int, int]:
    return s.st_dev, s.st_ino


def user_temp_root() -> Path:
    if os.name != 'nt':
        raise RuntimeError('Cleanup is supported on Windows only.')
    base = os.environ.get('LOCALAPPDATA')
    if not base:
        raise RuntimeError('LOCALAPPDATA is not available.')
    # No arbitrary scan target can become a cleanup target. Verify the standard
    # user profile path, not a custom TEMP environment variable or drive root.
    profile = os.environ.get('USERPROFILE')
    if not profile:
        raise RuntimeError('USERPROFILE is not available.')
    expected = Path(os.path.abspath(profile)) / 'AppData' / 'Local'
    if os.path.normcase(os.path.abspath(base)) != os.path.normcase(str(expected)):
        raise RuntimeError('Nonstandard Local AppData location: cleanup disabled.')
    root = expected / 'Temp'
    if not stat.S_ISDIR(checked_path(root).st_mode):
        raise RuntimeError('Temporary folder is not a directory.')
    return root


@dataclass(frozen=True)
class Candidate:
    path: Path
    fingerprint: tuple[int, int, int, int, int]
    @property
    def size(self):
        return self.fingerprint[2]


@dataclass
class ScanResult:
    root: Path
    root_id: tuple[int, int]
    candidates: list[Candidate] = field(default_factory=list)
    skipped: int = 0
    cancelled: bool = False
    @property
    def size(self):
        return sum(c.size for c in self.candidates)


def scan_temp(root: Path, cancel: Event, progress: Callable[[int], None] = lambda _: None,
              now: float | None = None) -> ScanResult:
    """Core scanner accepts an explicit root for isolated tests only."""
    root = Path(os.path.abspath(root))
    root_stat = checked_path(root)
    if not stat.S_ISDIR(root_stat.st_mode):
        raise ValueError('Not a directory')
    result = ScanResult(root, root_identity(root_stat))
    cutoff = (time.time() if now is None else now) - MIN_AGE_SECONDS
    pending = [root]
    seen = 0
    while pending and not cancel.is_set():
        folder = pending.pop()
        try:
            if root_identity(checked_path(root)) != result.root_id:
                raise RuntimeError('Temporary folder changed during scan')
            folder_stat = checked_path(folder)
            if folder_stat.st_dev != root_stat.st_dev or not stat.S_ISDIR(folder_stat.st_mode):
                result.skipped += 1
                continue
            with os.scandir(folder) as entries:
                for e in entries:
                    if cancel.is_set():
                        break
                    seen += 1
                    if seen % 100 == 0:
                        progress(seen)
                    try:
                        s = os.stat(e.path, follow_symlinks=False)
                        if unsafe_link(s) or s.st_dev != root_stat.st_dev:
                            result.skipped += 1
                        elif stat.S_ISDIR(s.st_mode):
                            pending.append(Path(e.path))
                        elif (stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_ino
                              and s.st_mtime < cutoff and s.st_atime < cutoff):
                            result.candidates.append(Candidate(Path(e.path), identity(s)))
                        else:
                            result.skipped += 1
                    except OSError:
                        result.skipped += 1
        except (OSError, ValueError):
            result.skipped += 1
    result.cancelled = cancel.is_set()
    result.candidates.sort(key=lambda c: (-c.size, str(c.path).lower()))
    progress(seen)
    return result


def validate_candidate(result: ScanResult, c: Candidate, now: float | None = None) -> None:
    """Recheck identity, containment, age and all path components before action."""
    root = Path(os.path.abspath(result.root))
    p = Path(os.path.abspath(c.path))
    if p == root or not p.is_relative_to(root):
        raise ValueError('Outside approved temporary folder')
    if root_identity(checked_path(root)) != result.root_id:
        raise ValueError('Temporary folder changed')
    s = checked_path(p)
    cutoff = (time.time() if now is None else now) - MIN_AGE_SECONDS
    if (not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or not s.st_ino
            or identity(s) != c.fingerprint or s.st_dev != result.root_id[0]
            or s.st_mtime >= cutoff or s.st_atime >= cutoff):
        raise ValueError('File changed, recently used or not eligible')


@dataclass
class CleanupResult:
    moved: int = 0
    moved_bytes: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False


def recycle_candidates(result: ScanResult, selected: list[Candidate], cancel: Event,
                       recycle: Callable[[str], None], progress: Callable[[int], None] = lambda _: None) -> CleanupResult:
    """No permanent deletion. The Windows shell may refuse locked files.

    Path checks reduce accidental traversal, but a path-based shell operation
    is not an atomic defense against a hostile concurrent filesystem mutation.
    """
    if result.cancelled:
        raise ValueError('A cancelled scan cannot be used for cleanup')
    approved = set(result.candidates)
    out = CleanupResult()
    for i, c in enumerate(dict.fromkeys(selected)):
        if cancel.is_set():
            break
        try:
            if c not in approved:
                raise ValueError('Not in scan results')
            validate_candidate(result, c)
            recycle(str(c.path))
            out.moved += 1
            out.moved_bytes += c.size
        except Exception as exc:
            out.errors.append((str(c.path), str(exc)))
        progress(i + 1)
    out.cancelled = cancel.is_set()
    return out


def windows_recycle(result: ScanResult, selected: list[Candidate], cancel: Event,
                    progress: Callable[[int], None]) -> CleanupResult:
    # Require the modern Windows IFileOperation backend; never use legacy fallback.
    from send2trash.win.modern import send2trash
    import ctypes
    # Do not send files from network, removable, or unknown volumes to the shell.
    if ctypes.windll.kernel32.GetDriveTypeW(str(result.root.anchor)) != 3:
        raise RuntimeError('Cleanup is limited to fixed local Windows drives.')
    if os.path.normcase(str(result.root)) != os.path.normcase(str(user_temp_root())):
        raise ValueError('Cleanup is restricted to the standard user Temp directory')
    return recycle_candidates(result, selected, cancel, send2trash, progress)


@dataclass(frozen=True)
class DiskItem:
    name: str
    path: Path
    size: int
    is_dir: bool


@dataclass
class DiskResult:
    root: Path
    items: list[DiskItem] = field(default_factory=list)
    files: int = 0
    skipped: int = 0
    cancelled: bool = False
    @property
    def total(self):
        return sum(i.size for i in self.items)


def scan_disk(root: Path, cancel: Event, progress: Callable[[int], None] = lambda _: None) -> DiskResult:
    """Size of immediate children, recursively measured; no link traversal."""
    root = Path(os.path.abspath(root))
    rs = checked_path(root)
    if not stat.S_ISDIR(rs.st_mode):
        raise ValueError('Not a directory')
    result = DiskResult(root)
    seen_files = set()

    def measure(p: Path, s: os.stat_result) -> int:
        if not stat.S_ISREG(s.st_mode):
            result.skipped += 1
            return 0
        if s.st_nlink > 1 and s.st_ino:
            key = (s.st_dev, s.st_ino)
            if key in seen_files:
                return 0
            seen_files.add(key)
        result.files += 1
        if result.files % 250 == 0:
            progress(result.files)
        return s.st_size

    def subtree(folder: Path) -> int:
        pending = [folder]
        total = 0
        while pending and not cancel.is_set():
            current = pending.pop()
            try:
                cs = checked_path(current)
                if cs.st_dev != rs.st_dev or not stat.S_ISDIR(cs.st_mode):
                    result.skipped += 1
                    continue
                with os.scandir(current) as entries:
                    for e in entries:
                        if cancel.is_set():
                            break
                        try:
                            s = os.stat(e.path, follow_symlinks=False)
                            if unsafe_link(s) or s.st_dev != rs.st_dev:
                                result.skipped += 1
                            elif stat.S_ISDIR(s.st_mode):
                                pending.append(Path(e.path))
                            else:
                                total += measure(Path(e.path), s)
                        except OSError:
                            result.skipped += 1
            except (OSError, ValueError):
                result.skipped += 1
        return total

    with os.scandir(root) as entries:
        for e in entries:
            if cancel.is_set():
                break
            try:
                s = os.stat(e.path, follow_symlinks=False)
                if unsafe_link(s) or s.st_dev != rs.st_dev:
                    result.skipped += 1
                    continue
                p = Path(e.path)
                directory = stat.S_ISDIR(s.st_mode)
                size = subtree(p) if directory else measure(p, s)
                result.items.append(DiskItem(e.name, p, size, directory))
            except OSError:
                result.skipped += 1
    result.cancelled = cancel.is_set()
    result.items.sort(key=lambda i: (-i.size, i.name.lower()))
    progress(result.files)
    return result


def human_size(n: int) -> str:
    value = float(n)
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'):
        if value < 1024 or unit == 'PiB':
            return f'{value:.0f} {unit}' if unit == 'B' else f'{value:.2f} {unit}'
        value /= 1024
