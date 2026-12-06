"""Download repository updates without running the downloaded code.

Runs on Windows with Python 3.9+. By default checks the public main branch of
the configured GitHub repository. Keeps a timestamped backup before replacing
tracked application files; never deletes files absent from the new archive.
"""

import argparse
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path


OWNER = "arslanwahab"
REPO = "mumu-workspace-backup"
BRANCH = "main"
BASE = Path(__file__).resolve().parent
DOWNLOAD_URL = f"https://github.com/{OWNER}/{REPO}/archive/refs/heads/{BRANCH}.zip"
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
SKIP_DIRS = {".git", "__pycache__", "multiline-ultra-report", "platform-tools", "update-backups"}
SKIP_FILES = {".DS_Store", "_env.local.bat"}


def run_git(args):
    return subprocess.run(
        ["git", "-C", str(BASE), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def update_git():
    remote = run_git(["remote", "get-url", "origin"])
    if remote.returncode != 0:
        return None
    expected = f"github.com/{OWNER}/{REPO}"
    if expected not in remote.stdout.lower():
        print(f"Not updating an unrelated Git repository: {remote.stdout.strip()}")
        return 1
    branch = run_git(["branch", "--show-current"])
    if branch.returncode != 0 or branch.stdout.strip() != BRANCH:
        print(f"Git branch is not {BRANCH}; no files changed. Switch branches manually first.")
        return 1
    status = run_git(["status", "--porcelain"])
    if status.returncode != 0 or status.stdout.strip():
        print("Local files have changed. Update stopped to avoid overwriting them.")
        print(status.stdout.strip() or status.stderr.strip())
        return 1
    result = run_git(["pull", "--ff-only", "origin", BRANCH])
    print(result.stdout.strip() or result.stderr.strip())
    if result.returncode != 0:
        print("Git update failed; no forced reset was attempted.")
    return result.returncode


def download_archive(destination):
    request = urllib.request.Request(DOWNLOAD_URL, headers={"User-Agent": "workspace-updater/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as target:
        length = int(response.headers.get("Content-Length") or 0)
        if length > MAX_ARCHIVE_BYTES:
            raise ValueError("Repository archive is larger than expected")
        copied = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            copied += len(chunk)
            if copied > MAX_ARCHIVE_BYTES:
                raise ValueError("Repository archive exceeded the size limit")
            target.write(chunk)


def archive_files(archive):
    prefix = f"{REPO}-{BRANCH}/"
    selected = []
    for info in archive.infolist():
        name = info.filename
        if info.is_dir() or not name.startswith(prefix):
            continue
        raw = name[len(prefix):]
        if "\\" in raw or raw.startswith("/") or any(part in ("", ".", "..") for part in raw.split("/")):
            raise ValueError("Unsafe path in repository archive")
        rel = Path(*raw.split("/"))
        if any(part in SKIP_DIRS for part in rel.parts) or rel.name in SKIP_FILES or rel.name.startswith(".env"):
            continue
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError("Symlinks are not supported in the repository archive")
        if info.file_size > MAX_ARCHIVE_BYTES:
            raise ValueError("A file in the repository archive is larger than expected")
        selected.append((info, rel))
    if not any(rel == Path("pro_trials.py") for _, rel in selected):
        raise ValueError("Archive does not contain pro_trials.py; no update applied")
    return selected


def update_zip():
    print(f"Downloading {DOWNLOAD_URL}")
    with tempfile.TemporaryDirectory(prefix="workspace-update-") as temp:
        temp_dir = Path(temp)
        zip_path = temp_dir / "repository.zip"
        download_archive(zip_path)
        with zipfile.ZipFile(zip_path) as archive:
            files = archive_files(archive)
            staged = temp_dir / "staged"
            for info, rel in files:
                destination = staged / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, destination.open("wb") as target:
                    shutil.copyfileobj(source, target)
            changed = [rel for _, rel in files if not (BASE / rel).exists()
                       or (BASE / rel).read_bytes() != (staged / rel).read_bytes()]
            if not changed:
                print("Already up to date.")
                return
            timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = BASE / "update-backups" / timestamp
            for rel in changed:
                existing = BASE / rel
                if existing.is_file():
                    previous = backup / rel
                    previous.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(existing, previous)
            for rel in changed:
                destination = BASE / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                # Replace files individually; leave untracked and generated files alone.
                replacement = destination.with_name(destination.name + ".update-tmp")
                try:
                    shutil.copy2(staged / rel, replacement)
                    os.replace(replacement, destination)
                finally:
                    replacement.unlink(missing_ok=True)
            print(f"Updated {len(changed)} files. Previous versions: {backup}")
            print("Other local files were not removed. No downloaded code was executed.")


def main():
    parser = argparse.ArgumentParser(description="Update this folder from its GitHub repository")
    parser.add_argument("--zip", action="store_true", help="download ZIP even when this is a Git clone")
    args = parser.parse_args()
    try:
        if not args.zip and shutil.which("git") and (BASE / ".git").exists():
            result = update_git()
            if result is not None:
                return result
        update_zip()
        return 0
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"Update failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
