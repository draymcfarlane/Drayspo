"""Studio's self-update: find a newer build on GitHub Releases, download and check it, swap it in.

The swap happens after Studio has closed: Studio starts the NEW build's exe with
--finish-update, which waits for the old process to exit, moves the old build into
_previous (for rollback), copies itself into the install folder and starts it.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import versioning

TAG_PREFIX = "studio-v"
EXE = "DrayspoStudio.exe"
KEEP = {"_update", "_previous", "install.json"}


class UpdateError(Exception):
    pass


@dataclass
class Update:
    version: str
    zip_url: str
    sha_url: str
    page_url: str
    notes: dict[str, str] = field(default_factory=dict)


def asset_name(version: str) -> str:
    return f"DrayspoStudio-{version}-win64.zip"


def fetch_releases(session, owner: str, repo: str) -> list[dict]:
    r = session.get(f"https://api.github.com/repos/{owner}/{repo}/releases", params={"per_page": 30}, timeout=15)
    r.raise_for_status()
    return r.json()


def find_update(releases: list[dict], installed: str) -> Update | None:
    found: list[Update] = []
    for rel in releases or []:
        tag = rel.get("tag_name", "")
        if not tag.startswith(TAG_PREFIX) or rel.get("draft") or rel.get("prerelease"):
            continue
        ver = tag[len(TAG_PREFIX):]
        try:
            if not versioning.is_newer(ver, installed):
                continue
        except ValueError:
            continue
        assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets") or []}
        z, s = assets.get(asset_name(ver)), assets.get(asset_name(ver) + ".sha256")
        if z and s:
            found.append(Update(ver, z, s, rel.get("html_url", ""), {}))
    if not found:
        return None
    found.sort(key=lambda up: versioning.parse(up.version), reverse=True)
    best = found[0]
    best.notes = {up.version: next((r.get("body") or "" for r in releases if r.get("tag_name") == TAG_PREFIX + up.version), "")
                  for up in found}
    return best


def download(session, url: str, dest: Path, progress: Callable[[int, int], None]) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    resp = None
    try:
        resp = session.get(url, stream=True, timeout=30)
        resp.raise_for_status()
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(part, "wb") as f:
            for chunk in resp.iter_content(chunk_size=256 * 1024):
                if not chunk:
                    continue
                f.write(chunk)
                done += len(chunk)
                progress(done, total)
        if total and done != total:
            raise UpdateError(f"The download was incomplete ({done} of {total} bytes). Try again.")
        part.replace(dest)
        return dest
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    except Exception as e:
        part.unlink(missing_ok=True)
        raise UpdateError(f"The download stopped: {e}") from e
    finally:
        if resp is not None and hasattr(resp, "close"):
            resp.close()


def verify(zip_path: Path, sha_text: str) -> None:
    expected = (sha_text or "").strip().split()[0].lower() if (sha_text or "").strip() else ""
    h = hashlib.sha256()
    with open(zip_path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    if h.hexdigest() != expected:
        raise UpdateError("The download didn't match its checksum, so it wasn't installed. Try again.")


def unpack(zip_path: Path, dest: Path) -> Path:
    dest = Path(dest).resolve()
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if target != dest and dest not in target.parents:
                shutil.rmtree(dest, ignore_errors=True)
                raise UpdateError(f"The update contains an unsafe path ({info.filename}), so it wasn't installed.")
        z.extractall(dest)
    for cand in [dest, *sorted(p for p in dest.iterdir() if p.is_dir())]:
        if (cand / EXE).exists():
            return cand
    raise UpdateError(f"The update doesn't contain {EXE}.")


def _app_names(new_dir: Path) -> set[str]:
    """Only Studio's own files are ever moved or replaced: what the new build contains, plus the exe
    and _internal. Anything else in the folder (if Studio was run from, say, the Desktop) is left alone."""
    return ({p.name for p in Path(new_dir).iterdir()} | {EXE, "_internal"}) - KEEP


def _entries(folder: Path, names: set[str]):
    return [p for p in folder.iterdir() if p.name in names]


def _copy_into(src: Path, dst: Path) -> None:
    for p in src.iterdir():
        if p.is_dir():
            shutil.copytree(p, dst / p.name)
        else:
            shutil.copy2(p, dst / p.name)


def swap_in(new_dir: Path, install_dir: Path) -> None:
    new_dir, install_dir = Path(new_dir), Path(install_dir)
    prev = install_dir / "_previous"
    if prev.exists():
        shutil.rmtree(prev)
    prev.mkdir()
    names = _app_names(new_dir)
    for p in _entries(install_dir, names):
        shutil.move(str(p), str(prev / p.name))
    try:
        _copy_into(new_dir, install_dir)
    except Exception as e:
        for p in _entries(install_dir, names):
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        for p in prev.iterdir():
            shutil.move(str(p), str(install_dir / p.name))
        shutil.rmtree(prev, ignore_errors=True)
        raise UpdateError(f"The update couldn't be copied into place: {e}") from e


def can_roll_back(install_dir: Path) -> bool:
    return (Path(install_dir) / "_previous" / EXE).exists()


def prepare_roll_back(install_dir: Path) -> Path:
    """Copy the previous build to _update/rollback; finish it with start_finish like an update."""
    install_dir = Path(install_dir)
    if not can_roll_back(install_dir):
        raise UpdateError("There's no previous version to go back to.")
    staging = install_dir / "_update" / "rollback"
    if staging.exists():
        shutil.rmtree(staging)
    staging.parent.mkdir(exist_ok=True)
    shutil.copytree(install_dir / "_previous", staging)
    return staging


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def wait_for_exit(pid: int | None, timeout: float = 30) -> None:
    end = time.time() + timeout
    while pid and _pid_alive(pid) and time.time() < end:
        time.sleep(0.25)


def finish_update(new_dir: Path, install_dir: Path, wait_pid: int | None, launch: Callable[[Path], None]) -> None:
    wait_for_exit(wait_pid)
    try:
        swap_in(new_dir, install_dir)
    except UpdateError:
        os.environ["DRAYSPO_UPDATE_FAILED"] = "1"
    launch(Path(install_dir) / EXE)


def launch_exe(exe: Path) -> None:
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(exe)], cwd=str(Path(exe).parent), creationflags=flags, close_fds=True)


def start_finish(new_dir: Path, install_dir: Path) -> None:
    exe = Path(new_dir) / EXE
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0
    subprocess.Popen([str(exe), "--finish-update", str(install_dir), "--wait-pid", str(os.getpid())],
                     cwd=str(new_dir), creationflags=flags, close_fds=True)


def cleanup(install_dir: Path) -> None:
    shutil.rmtree(Path(install_dir) / "_update", ignore_errors=True)
