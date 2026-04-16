#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import posixpath
import shlex

import pexpect


BASE_DIR = Path(__file__).resolve().parents[1]
SSH_HOST = os.getenv("TRANSNOVEL_SYNC_SSH_HOST", "27.35.69.10")
SSH_PORT = int(os.getenv("TRANSNOVEL_SYNC_SSH_PORT", "22"))
SSH_USER = os.getenv("TRANSNOVEL_SYNC_SSH_USER", "koyn")
SSH_PASSWORD = os.getenv("TRANSNOVEL_SYNC_SSH_PASSWORD", "")
REMOTE_STORAGE_ROOT = os.getenv(
    "TRANSNOVEL_SYNC_STORAGE_ROOT",
    "/mnt/fcoin_backup/transnovel/storage",
)
PROGRESS_PATH = os.getenv("TRANSNOVEL_SYNC_PROGRESS_PATH", "").strip()
LOCAL_MANGA_DIR = Path(
    os.path.abspath(
        os.path.expanduser(
            os.getenv("TRANSNOVEL_MANGA_IMAGE_DIR", str(BASE_DIR / "storage" / "manga"))
        )
    )
)
LOCAL_RENDERED_DIR = Path(
    os.path.abspath(
        os.path.expanduser(
            os.getenv(
                "TRANSNOVEL_MANGA_RENDERED_DIR",
                str(BASE_DIR / "storage" / "manga_rendered"),
            )
        )
    )
)
LOCAL_ANIME_THUMBNAIL_DIR = Path(
    os.path.abspath(
        os.path.expanduser(
            os.getenv(
                "TRANSNOVEL_ANIME_THUMBNAIL_DIR",
                str(BASE_DIR / "storage" / "anime_thumbnails"),
            )
        )
    )
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync manga storage directories to the Mac mini."
    )
    parser.add_argument("manga_id", nargs="?", help="Optional manga_id to sync only one title.")
    return parser.parse_args()


def count_files(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return sum(1 for path in directory.rglob("*") if path.is_file())


def write_progress(payload: dict) -> None:
    if not PROGRESS_PATH:
        return
    try:
        os.makedirs(os.path.dirname(PROGRESS_PATH), exist_ok=True)
        current = {}
        if os.path.isfile(PROGRESS_PATH):
            try:
                with open(PROGRESS_PATH, "r", encoding="utf-8") as f:
                    current = json.load(f) or {}
            except json.JSONDecodeError:
                current = {}
        current.update(payload)
        current["updated_at"] = datetime.now().isoformat(timespec="seconds")
        tmp_path = f"{PROGRESS_PATH}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(current, f, ensure_ascii=False)
        os.replace(tmp_path, PROGRESS_PATH)
    except OSError:
        pass


def run_interactive_command(
    command: str,
    timeout: int = 1800,
    *,
    on_output_line=None,
) -> str:
    child = pexpect.spawn(
        "/bin/bash",
        ["-lc", command],
        encoding="utf-8",
        timeout=timeout,
    )
    output_parts: list[str] = []
    password_attempts = 0
    buffered = ""

    while True:
        index = child.expect(
            [
                r"Are you sure you want to continue connecting \(yes/no(/\[fingerprint\])?\)\?",
                r"[Pp]assword:",
                pexpect.EOF,
                pexpect.TIMEOUT,
            ]
        )
        chunk = child.before or ""
        output_parts.append(chunk)
        if on_output_line and chunk:
            buffered += chunk
            while "\n" in buffered:
                line, buffered = buffered.split("\n", 1)
                line = line.strip()
                if line:
                    on_output_line(line)

        if index == 0:
            child.sendline("yes")
            continue

        if index == 1:
            password_attempts += 1
            if password_attempts > 3:
                child.close(force=True)
                raise RuntimeError("SSH password authentication failed.")
            child.sendline(SSH_PASSWORD)
            continue

        if index == 2:
            break

        child.close(force=True)
        raise RuntimeError(f"Command timed out: {command}")

    child.close()
    output = "".join(output_parts).strip()
    if child.exitstatus not in (0, None):
        message = output or f"command failed with exit code {child.exitstatus}"
        raise RuntimeError(message)
    return output


def ensure_remote_dir(remote_dir: str) -> None:
    ssh_command = (
        "ssh "
        f"-p {SSH_PORT} "
        "-o PreferredAuthentications=password "
        "-o PubkeyAuthentication=no "
        "-o StrictHostKeyChecking=no "
        f"{shlex.quote(f'{SSH_USER}@{SSH_HOST}')} "
        f"{shlex.quote(f'mkdir -p {shlex.quote(remote_dir)}')}"
    )
    run_interactive_command(ssh_command, timeout=120)


def sync_dir(
    local_dir: Path,
    remote_dir: str,
    *,
    substage: str,
    overall_total: int,
    overall_done: int,
) -> tuple[int, int]:
    if not local_dir.is_dir():
        print(f"skip: local dir not found: {local_dir}")
        return 0, overall_done

    ensure_remote_dir(remote_dir)
    file_count = count_files(local_dir)
    transferred = 0

    def handle_line(line: str) -> None:
        nonlocal transferred, overall_done
        if line.startswith("sending incremental file list"):
            return
        if line.startswith("total size is"):
            return
        if line.startswith("sent ") or line.startswith("received "):
            return
        if line.endswith("/"):
            return
        transferred += 1
        overall_done += 1
        if transferred % 10 == 0 or transferred == file_count:
            write_progress(
                {
                    "stage": "storage",
                    "status": "running",
                    "substage": substage,
                    "substage_total_files": file_count,
                    "substage_transferred_files": transferred,
                    "overall_total_files": overall_total,
                    "overall_transferred_files": overall_done,
                    "last_file": line,
                }
            )

    rsync_command = (
        "rsync -az --out-format=%n "
        f"-e {shlex.quote(f'ssh -p {SSH_PORT} -o PreferredAuthentications=password -o PubkeyAuthentication=no -o StrictHostKeyChecking=no')} "
        f"{shlex.quote(str(local_dir))}/ "
        f"{shlex.quote(f'{SSH_USER}@{SSH_HOST}:{remote_dir}/')}"
    )
    write_progress(
        {
            "stage": "storage",
            "status": "running",
            "substage": substage,
            "substage_total_files": file_count,
            "substage_transferred_files": 0,
            "overall_total_files": overall_total,
            "overall_transferred_files": overall_done,
        }
    )
    run_interactive_command(rsync_command, on_output_line=handle_line)
    write_progress(
        {
            "stage": "storage",
            "status": "running",
            "substage": substage,
            "substage_total_files": file_count,
            "substage_transferred_files": file_count,
            "overall_total_files": overall_total,
            "overall_transferred_files": overall_done,
        }
    )
    return file_count, overall_done


def main() -> int:
    args = parse_args()
    if not SSH_PASSWORD:
        raise SystemExit("TRANSNOVEL_SYNC_SSH_PASSWORD is required")

    manga_id = (args.manga_id or "").strip()
    local_manga_dir = LOCAL_MANGA_DIR / manga_id if manga_id else LOCAL_MANGA_DIR
    local_rendered_dir = LOCAL_RENDERED_DIR / manga_id if manga_id else LOCAL_RENDERED_DIR
    local_anime_thumbnail_dir = LOCAL_ANIME_THUMBNAIL_DIR
    remote_manga_dir = posixpath.join(REMOTE_STORAGE_ROOT, "manga")
    remote_rendered_dir = posixpath.join(REMOTE_STORAGE_ROOT, "manga_rendered")
    remote_anime_thumbnail_dir = posixpath.join(REMOTE_STORAGE_ROOT, "anime_thumbnails")
    if manga_id:
        remote_manga_dir = posixpath.join(remote_manga_dir, manga_id)
        remote_rendered_dir = posixpath.join(remote_rendered_dir, manga_id)

    overall_total = (
        count_files(local_manga_dir)
        + count_files(local_rendered_dir)
        + count_files(local_anime_thumbnail_dir)
    )
    overall_done = 0
    write_progress(
        {
            "manga_id": manga_id or None,
            "stage": "storage",
            "status": "running",
            "substage": None,
            "overall_total_files": overall_total,
            "overall_transferred_files": overall_done,
        }
    )

    manga_file_count, overall_done = sync_dir(
        local_manga_dir,
        remote_manga_dir,
        substage="manga",
        overall_total=overall_total,
        overall_done=overall_done,
    )
    rendered_file_count, overall_done = sync_dir(
        local_rendered_dir,
        remote_rendered_dir,
        substage="rendered",
        overall_total=overall_total,
        overall_done=overall_done,
    )
    anime_thumbnail_file_count, overall_done = sync_dir(
        local_anime_thumbnail_dir,
        remote_anime_thumbnail_dir,
        substage="anime_thumbnails",
        overall_total=overall_total,
        overall_done=overall_done,
    )

    print(
        "Mac mini storage sync completed. "
        f"manga_files={manga_file_count} rendered_files={rendered_file_count} "
        f"anime_thumbnail_files={anime_thumbnail_file_count}"
    )
    write_progress(
        {
            "stage": "storage",
            "status": "completed",
            "overall_total_files": overall_total,
            "overall_transferred_files": overall_done,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
