#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
from contextlib import contextmanager
import os
import socket
import time
from typing import Iterable

import pexpect
import pymysql


SOURCE_CONFIG = {
    "host": os.getenv("TRANSNOVEL_DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("TRANSNOVEL_DB_PORT", "3307")),
    "database": os.getenv("TRANSNOVEL_DB_NAME", "transnovel"),
    "user": os.getenv("TRANSNOVEL_DB_USER", "transnovel"),
    "password": os.getenv("TRANSNOVEL_DB_PASSWORD", "transnovel_local_dev"),
}

TARGET_CONFIG = {
    "host": os.getenv("TRANSNOVEL_SYNC_DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("TRANSNOVEL_SYNC_DB_PORT", "3308")),
    "database": os.getenv("TRANSNOVEL_SYNC_DB_NAME", "transnovel"),
    "user": os.getenv("TRANSNOVEL_SYNC_DB_USER", "transnovel_sync"),
    "password": os.getenv("TRANSNOVEL_SYNC_DB_PASSWORD", ""),
}

SSH_HOST = os.getenv("TRANSNOVEL_SYNC_SSH_HOST", "")
SSH_PORT = int(os.getenv("TRANSNOVEL_SYNC_SSH_PORT", "22"))
SSH_USER = os.getenv("TRANSNOVEL_SYNC_SSH_USER", "")
SSH_PASSWORD = os.getenv("TRANSNOVEL_SYNC_SSH_PASSWORD", "")
TARGET_TUNNEL_REMOTE_HOST = os.getenv("TRANSNOVEL_SYNC_DB_REMOTE_HOST", "127.0.0.1")
TARGET_TUNNEL_REMOTE_PORT = int(os.getenv("TRANSNOVEL_SYNC_DB_REMOTE_PORT", "3306"))
TARGET_TUNNEL_CONNECT_TIMEOUT_SECONDS = float(
    os.getenv("TRANSNOVEL_SYNC_DB_TUNNEL_TIMEOUT_SECONDS", "15")
)
PROGRESS_PATH = os.getenv("TRANSNOVEL_SYNC_PROGRESS_PATH", "").strip()


TABLE_PLANS = [
    {
        "name": "novel_info",
        "select_columns": [
            "ncode",
            "title",
            "translated_title_ko",
            "writer",
            "writer_ko",
            "story",
            "story_ko",
            "keyword_text",
            "genre",
            "biggenre",
            "total_episode_count",
            "general_firstup",
            "general_lastup",
            "global_point",
            "fav_novel_cnt",
            "source_title_input",
            "corrected_query",
            "selected_candidate",
            "selected_jp_candidate",
            "selected_jp_candidate_kind",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "ncode",
            "title",
            "translated_title_ko",
            "writer",
            "writer_ko",
            "story",
            "story_ko",
            "keyword_text",
            "genre",
            "biggenre",
            "total_episode_count",
            "general_firstup",
            "general_lastup",
            "global_point",
            "fav_novel_cnt",
            "source_title_input",
            "corrected_query",
            "selected_candidate",
            "selected_jp_candidate",
            "selected_jp_candidate_kind",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "title",
            "translated_title_ko",
            "writer",
            "writer_ko",
            "story",
            "story_ko",
            "keyword_text",
            "genre",
            "biggenre",
            "total_episode_count",
            "general_firstup",
            "general_lastup",
            "global_point",
            "fav_novel_cnt",
            "source_title_input",
            "corrected_query",
            "selected_candidate",
            "selected_jp_candidate",
            "selected_jp_candidate_kind",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "novel_content",
        "select_columns": [
            "ncode",
            "episode_no",
            "episode_title",
            "episode_title_ko",
            "episode_url",
            "body",
            "body_translated",
            "downloaded_at",
            "updated_at",
        ],
        "insert_columns": [
            "ncode",
            "episode_no",
            "episode_title",
            "episode_title_ko",
            "episode_url",
            "body",
            "body_translated",
            "downloaded_at",
            "updated_at",
        ],
        "update_columns": [
            "episode_title",
            "episode_title_ko",
            "episode_url",
            "body",
            "body_translated",
            "downloaded_at",
            "updated_at",
        ],
    },
    {
        "name": "translation_terms",
        "select_columns": [
            "scope_ncode",
            "source_jp",
            "target_ko",
            "notes",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "scope_ncode",
            "source_jp",
            "target_ko",
            "notes",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "target_ko",
            "notes",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "translation_jobs",
        "select_columns": [
            "ncode",
            "status",
            "requested_episode_count",
            "planned_episode_count",
            "translated_episode_count",
            "failed_episode_count",
            "current_episode_no",
            "last_completed_episode_no",
            "last_error",
            "stopped_reason",
            "started_at",
            "finished_at",
            "updated_at",
        ],
        "insert_columns": [
            "ncode",
            "status",
            "requested_episode_count",
            "planned_episode_count",
            "translated_episode_count",
            "failed_episode_count",
            "current_episode_no",
            "last_completed_episode_no",
            "last_error",
            "stopped_reason",
            "started_at",
            "finished_at",
            "updated_at",
        ],
        "update_columns": [
            "status",
            "requested_episode_count",
            "planned_episode_count",
            "translated_episode_count",
            "failed_episode_count",
            "current_episode_no",
            "last_completed_episode_no",
            "last_error",
            "stopped_reason",
            "started_at",
            "finished_at",
            "updated_at",
        ],
    },
    {
        "name": "jp_title_translation_cache",
        "select_columns": [
            "title_jp",
            "title_ko",
            "status",
            "last_error",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "title_jp",
            "title_ko",
            "status",
            "last_error",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "title_ko",
            "status",
            "last_error",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "manga_info",
        "select_columns": [
            "manga_id",
            "title",
            "title_ko",
            "url",
            "thumbnail",
            "summary",
            "summary_ko",
            "alternative_title",
            "author",
            "artist",
            "genres",
            "status",
            "serialization",
            "provider",
            "source_title_input",
            "corrected_query",
            "selected_candidate",
            "selected_jp_candidate",
            "selected_jp_candidate_kind",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "manga_id",
            "title",
            "title_ko",
            "url",
            "thumbnail",
            "summary",
            "summary_ko",
            "alternative_title",
            "author",
            "artist",
            "genres",
            "status",
            "serialization",
            "provider",
            "source_title_input",
            "corrected_query",
            "selected_candidate",
            "selected_jp_candidate",
            "selected_jp_candidate_kind",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "title",
            "title_ko",
            "url",
            "thumbnail",
            "summary",
            "summary_ko",
            "alternative_title",
            "author",
            "artist",
            "genres",
            "status",
            "serialization",
            "provider",
            "source_title_input",
            "corrected_query",
            "selected_candidate",
            "selected_jp_candidate",
            "selected_jp_candidate_kind",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "anime_library",
        "select_columns": [
            "id",
            "title",
            "m3u8_url",
            "subtitle_url",
            "original_url",
            "thumbnail",
            "is_watched",
            "reg_date",
            "updated_at",
        ],
        "insert_columns": [
            "id",
            "title",
            "m3u8_url",
            "subtitle_url",
            "original_url",
            "thumbnail",
            "is_watched",
            "reg_date",
            "updated_at",
        ],
        "update_columns": [
            "title",
            "m3u8_url",
            "subtitle_url",
            "original_url",
            "thumbnail",
            "is_watched",
            "reg_date",
            "updated_at",
        ],
    },
    {
        "name": "anime_library_episode",
        "select_columns": [
            "id",
            "anime_id",
            "episode_no",
            "episode_title",
            "episode_url",
            "m3u8_url",
            "subtitle_url",
            "thumbnail",
            "is_watched",
            "reg_date",
            "updated_at",
        ],
        "insert_columns": [
            "id",
            "anime_id",
            "episode_no",
            "episode_title",
            "episode_url",
            "m3u8_url",
            "subtitle_url",
            "thumbnail",
            "is_watched",
            "reg_date",
            "updated_at",
        ],
        "update_columns": [
            "anime_id",
            "episode_no",
            "episode_title",
            "episode_url",
            "m3u8_url",
            "subtitle_url",
            "thumbnail",
            "is_watched",
            "reg_date",
            "updated_at",
        ],
    },
    {
        "name": "manga_episode",
        "select_columns": [
            "id",
            "manga_id",
            "episode_no",
            "episode_title",
            "episode_url",
            "status",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "id",
            "manga_id",
            "episode_no",
            "episode_title",
            "episode_url",
            "status",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "manga_id",
            "episode_no",
            "episode_title",
            "episode_url",
            "status",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "manga_image",
        "select_columns": [
            "id",
            "episode_id",
            "image_url",
            "image_path",
            "order_idx",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "id",
            "episode_id",
            "image_url",
            "image_path",
            "order_idx",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "episode_id",
            "image_url",
            "image_path",
            "order_idx",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "manga_ocr_page",
        "select_columns": [
            "id",
            "episode_id",
            "manga_id",
            "page_no",
            "image_url",
            "image_path",
            "width",
            "height",
            "status",
            "last_error",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "id",
            "episode_id",
            "manga_id",
            "page_no",
            "image_url",
            "image_path",
            "width",
            "height",
            "status",
            "last_error",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "episode_id",
            "manga_id",
            "page_no",
            "image_url",
            "image_path",
            "width",
            "height",
            "status",
            "last_error",
            "created_at",
            "updated_at",
        ],
    },
    {
        "name": "manga_ocr_block",
        "select_columns": [
            "id",
            "page_id",
            "block_no",
            "bbox_x",
            "bbox_y",
            "bbox_width",
            "bbox_height",
            "text_original",
            "text_translated",
            "confidence",
            "detection_source",
            "created_at",
            "updated_at",
        ],
        "insert_columns": [
            "id",
            "page_id",
            "block_no",
            "bbox_x",
            "bbox_y",
            "bbox_width",
            "bbox_height",
            "text_original",
            "text_translated",
            "confidence",
            "detection_source",
            "created_at",
            "updated_at",
        ],
        "update_columns": [
            "page_id",
            "block_no",
            "bbox_x",
            "bbox_y",
            "bbox_width",
            "bbox_height",
            "text_original",
            "text_translated",
            "confidence",
            "detection_source",
            "created_at",
            "updated_at",
        ],
    },
]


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


def is_local_target_host(host: str) -> bool:
    normalized = (host or "").strip().lower()
    return normalized in {"127.0.0.1", "localhost", "::1"}


def can_connect(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for_port(host: str, port: int, timeout_seconds: float) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if can_connect(host, port, timeout=0.5):
            return True
        time.sleep(0.2)
    return False


def open_ssh_db_tunnel() -> pexpect.spawn | None:
    target_host = TARGET_CONFIG["host"]
    target_port = TARGET_CONFIG["port"]

    if not is_local_target_host(target_host):
        return None

    if can_connect(target_host, target_port):
        return None

    missing_vars = [
        name
        for name, value in (
            ("TRANSNOVEL_SYNC_SSH_HOST", SSH_HOST),
            ("TRANSNOVEL_SYNC_SSH_USER", SSH_USER),
            ("TRANSNOVEL_SYNC_SSH_PASSWORD", SSH_PASSWORD),
        )
        if not value
    ]
    if missing_vars:
        raise RuntimeError(
            "SSH tunnel is required for Mac mini DB sync, but these vars are missing: "
            + ", ".join(missing_vars)
        )

    ssh_args = [
        "-N",
        "-L",
        f"127.0.0.1:{target_port}:{TARGET_TUNNEL_REMOTE_HOST}:{TARGET_TUNNEL_REMOTE_PORT}",
        "-p",
        str(SSH_PORT),
        "-o",
        "ExitOnForwardFailure=yes",
        "-o",
        "PreferredAuthentications=password",
        "-o",
        "PubkeyAuthentication=no",
        "-o",
        "StrictHostKeyChecking=no",
        f"{SSH_USER}@{SSH_HOST}",
    ]
    child = pexpect.spawn(
        "ssh",
        ssh_args,
        encoding="utf-8",
        timeout=5,
    )
    output_parts: list[str] = []
    password_attempts = 0
    deadline = time.time() + TARGET_TUNNEL_CONNECT_TIMEOUT_SECONDS

    while time.time() < deadline:
        if can_connect(target_host, target_port, timeout=0.5):
            return child

        if not child.isalive():
            break

        try:
            index = child.expect(
                [
                    r"Are you sure you want to continue connecting \(yes/no(/\[fingerprint\])?\)\?",
                    r"[Pp]assword:",
                    r"Permission denied",
                    pexpect.EOF,
                    pexpect.TIMEOUT,
                ],
                timeout=1,
            )
        except pexpect.EOF:
            break

        output_parts.append(child.before or "")

        if index == 0:
            child.sendline("yes")
            continue

        if index == 1:
            password_attempts += 1
            if password_attempts > 3:
                child.close(force=True)
                raise RuntimeError("SSH password authentication failed while opening DB tunnel.")
            child.sendline(SSH_PASSWORD)
            continue

        if index == 2:
            output_parts.append(child.after or "")
            child.close(force=True)
            raise RuntimeError("SSH permission denied while opening DB tunnel.")

        if index == 3:
            break

    output_parts.append(child.before or "")
    child.close(force=True)
    output = " ".join(part.strip() for part in output_parts if part.strip())
    if can_connect(target_host, target_port, timeout=0.5):
        return None
    raise RuntimeError(
        output
        or (
            "Failed to open SSH tunnel for Mac mini DB sync "
            f"(local 127.0.0.1:{target_port} -> {TARGET_TUNNEL_REMOTE_HOST}:{TARGET_TUNNEL_REMOTE_PORT})."
        )
    )


@contextmanager
def ensure_target_db_ready():
    tunnel_child: pexpect.spawn | None = None
    try:
        tunnel_child = open_ssh_db_tunnel()
        target_host = TARGET_CONFIG["host"]
        target_port = TARGET_CONFIG["port"]
        if not can_connect(target_host, target_port):
            if not wait_for_port(
                target_host,
                target_port,
                TARGET_TUNNEL_CONNECT_TIMEOUT_SECONDS,
            ):
                raise RuntimeError(
                    f"Mac mini DB target is not reachable at {target_host}:{target_port}."
                )
        yield
    finally:
        if tunnel_child is not None and tunnel_child.isalive():
            tunnel_child.close(force=True)


def get_connection(config: dict, autocommit: bool) -> pymysql.Connection:
    return pymysql.connect(
        host=config["host"],
        port=config["port"],
        user=config["user"],
        password=config["password"],
        database=config["database"],
        charset="utf8mb4",
        autocommit=autocommit,
        cursorclass=pymysql.cursors.DictCursor,
    )


def chunked(rows: list[dict], size: int) -> Iterable[list[dict]]:
    for index in range(0, len(rows), size):
        yield rows[index : index + size]


def build_where_clause(
    table: str,
    manga_id: str | None = None,
    anime_id: int | None = None,
) -> tuple[str, tuple]:
    if manga_id and anime_id is not None:
        raise ValueError("manga_id and anime_id cannot be used together")

    if not manga_id and anime_id is None:
        return "", ()

    if table == "manga_info":
        if anime_id is not None:
            return "", ()
        return " WHERE manga_id = %s", (manga_id,)
    if table == "manga_episode":
        if anime_id is not None:
            return "", ()
        return " WHERE manga_id = %s", (manga_id,)
    if table == "manga_image":
        if anime_id is not None:
            return "", ()
        return (
            " WHERE episode_id IN (SELECT id FROM manga_episode WHERE manga_id = %s)",
            (manga_id,),
        )
    if table == "manga_ocr_page":
        if anime_id is not None:
            return "", ()
        return " WHERE manga_id = %s", (manga_id,)
    if table == "manga_ocr_block":
        if anime_id is not None:
            return "", ()
        return (
            " WHERE page_id IN (SELECT id FROM manga_ocr_page WHERE manga_id = %s)",
            (manga_id,),
        )
    if table == "anime_library":
        if anime_id is not None:
            return " WHERE id = %s", (anime_id,)
        return "", ()
    if table == "anime_library_episode":
        if anime_id is not None:
            return " WHERE anime_id = %s", (anime_id,)
        return "", ()

    return "", ()


def fetch_rows(
    connection: pymysql.Connection,
    table: str,
    columns: list[str],
    manga_id: str | None = None,
    anime_id: int | None = None,
) -> list[dict]:
    where_clause, params = build_where_clause(table, manga_id, anime_id)
    sql = f"SELECT {', '.join(columns)} FROM {table}{where_clause}"
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def upsert_rows(
    connection: pymysql.Connection,
    table: str,
    insert_columns: list[str],
    update_columns: list[str],
    rows: list[dict],
) -> int:
    if not rows:
        return 0

    placeholders = ", ".join(["%s"] * len(insert_columns))
    update_clause = ", ".join(f"{column}=VALUES({column})" for column in update_columns)
    sql = (
        f"INSERT INTO {table} ({', '.join(insert_columns)}) "
        f"VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {update_clause}"
    )

    values = [tuple(row.get(column) for column in insert_columns) for row in rows]
    with connection.cursor() as cursor:
        cursor.executemany(sql, values)
    return len(rows)


def reset_target_manga_ocr_rows(connection: pymysql.Connection, manga_id: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM manga_ocr_page
            WHERE manga_id = %s
            """,
            (manga_id,),
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync local TransNovel DB data to the Mac mini target DB."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--manga-id",
        help="Sync only the specified manga_id and related manga tables.",
    )
    group.add_argument(
        "--anime-id",
        type=int,
        help="Sync only the specified anime_id and related anime tables.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not TARGET_CONFIG["password"]:
        raise SystemExit("TRANSNOVEL_SYNC_DB_PASSWORD is required")

    with ensure_target_db_ready():
        with get_connection(SOURCE_CONFIG, autocommit=True) as source_connection:
            with get_connection(TARGET_CONFIG, autocommit=False) as target_connection:
                try:
                    sync_mode = "anime" if args.anime_id is not None else ("manga" if args.manga_id else None)
                    total_tables = sum(
                        1
                        for plan in TABLE_PLANS
                        if (
                            not sync_mode
                            or (
                                sync_mode == "manga" and plan["name"].startswith("manga_")
                            )
                            or (
                                sync_mode == "anime" and plan["name"].startswith("anime_")
                            )
                        )
                    )
                    done_tables = 0
                    write_progress(
                        {
                            "manga_id": args.manga_id,
                            "anime_id": args.anime_id,
                            "stage": "db",
                            "status": "running",
                            "total_tables": total_tables,
                            "done_tables": done_tables,
                        }
                    )
                    if args.manga_id:
                        reset_target_manga_ocr_rows(target_connection, args.manga_id)

                    for plan in TABLE_PLANS:
                        if sync_mode == "manga" and not plan["name"].startswith("manga_"):
                            continue
                        if sync_mode == "anime" and not plan["name"].startswith("anime_"):
                            continue

                        write_progress(
                            {
                                "stage": "db",
                                "status": "running",
                                "current_table": plan["name"],
                                "total_tables": total_tables,
                                "done_tables": done_tables,
                            }
                        )
                        rows = fetch_rows(
                            source_connection,
                            plan["name"],
                            plan["select_columns"],
                            manga_id=args.manga_id,
                            anime_id=args.anime_id,
                        )
                        copied = 0
                        for batch in chunked(rows, 200):
                            copied += upsert_rows(
                                target_connection,
                                plan["name"],
                                plan["insert_columns"],
                                plan["update_columns"],
                                batch,
                            )
                        print(f"{plan['name']}: {copied} rows synced")
                        done_tables += 1
                        write_progress(
                            {
                                "stage": "db",
                                "status": "running",
                                "current_table": plan["name"],
                                "total_tables": total_tables,
                                "done_tables": done_tables,
                            }
                        )

                    target_connection.commit()
                    print("Mac mini DB sync completed.")
                    write_progress(
                        {
                            "stage": "db",
                            "status": "completed",
                            "manga_id": args.manga_id,
                            "anime_id": args.anime_id,
                            "total_tables": total_tables,
                            "done_tables": done_tables,
                        }
                    )
                    return 0
                except Exception:
                    target_connection.rollback()
                    write_progress(
                        {
                            "stage": "db",
                            "status": "failed",
                            "manga_id": args.manga_id,
                            "anime_id": args.anime_id,
                        }
                    )
                    raise


if __name__ == "__main__":
    raise SystemExit(main())
