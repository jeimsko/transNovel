from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, TimeoutError as FutureTimeoutError
from contextlib import contextmanager
from datetime import datetime
import asyncio
import fcntl
import gc
import hashlib
from html import unescape
import importlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import multiprocessing
from threading import Event, Lock, Thread, Timer
import time
from typing import List
import unicodedata
from urllib.parse import quote, urljoin, urlparse

import pymysql
import requests
from bs4 import BeautifulSoup, Tag
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

# Install when needed:
#   ./.venv/bin/pip install playwright
#   ./.venv/bin/python -m playwright install chromium
try:
    from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
except ImportError:
    async_playwright = None
    PlaywrightTimeoutError = Exception

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFile, ImageOps
except ImportError:
    Image = None
    ImageDraw = None
    ImageFont = None
    ImageFile = None
    ImageOps = None

if ImageFile is not None:
    # 원본 이미지가 끝부분만 손상된 경우에도 OCR/렌더링을 계속 진행한다.
    ImageFile.LOAD_TRUNCATED_IMAGES = True

try:
    from manga_ocr import MangaOcr
except ImportError:
    MangaOcr = None

try:
    import easyocr
except ImportError:
    easyocr = None

try:
    from pykakasi import kakasi as pykakasi_factory
except ImportError:
    pykakasi_factory = None

try:
    import torch
except ImportError:
    torch = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    import cv2
except ImportError:
    cv2 = None

try:
    from selenium import webdriver
    from selenium.common.exceptions import StaleElementReferenceException, WebDriverException
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.chrome.options import Options as SeleniumChromeOptions
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait
except ImportError:
    webdriver = None
    WebDriverException = Exception
    StaleElementReferenceException = Exception
    By = None
    Keys = None
    SeleniumChromeOptions = None
    EC = None
    WebDriverWait = None


app = FastAPI()
BACKEND_CORS_ALLOW_ORIGINS = [
    origin
    for origin in dict.fromkeys(
        origin.strip()
        for origin in (
            os.getenv("TRANSNOVEL_CORS_ORIGINS")
            or "http://127.0.0.1:3000,http://localhost:3000,http://127.0.0.1:3001,http://localhost:3001"
        ).split(",")
    )
    if origin
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=BACKEND_CORS_ALLOW_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_simple_env_file(path: str) -> None:
    if not os.path.isfile(path):
        return

    try:
        with open(path, "r", encoding="utf-8") as file:
            for raw_line in file:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        return


load_simple_env_file(os.path.join(BASE_DIR, ".env"))

NAVER_SEARCH_URL = "https://search.naver.com/search.naver?where=nexearch&query={query}"
NAROU_NOVEL_URL = "https://ncode.syosetu.com/{ncode}/"
OLLAMA_GENERATE_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "qwen3:8b"
OPENROUTER_CHAT_COMPLETIONS_URL = "https://openrouter.ai/api/v1/chat/completions"
BACKEND_PUBLIC_BASE_URL = (
    os.getenv("TRANSNOVEL_PUBLIC_BACKEND_BASE_URL") or "http://127.0.0.1:8000"
).rstrip("/")
OLLAMA_CONNECT_TIMEOUT_SECONDS = float(
    os.getenv("TRANSNOVEL_OLLAMA_CONNECT_TIMEOUT_SECONDS", "10")
)
OLLAMA_TIMEOUT_RETRY_EXTRA_SECONDS = int(
    os.getenv("TRANSNOVEL_OLLAMA_TIMEOUT_RETRY_EXTRA_SECONDS", "240")
)
OPENROUTER_CONNECT_TIMEOUT_SECONDS = float(
    os.getenv("OPENROUTER_CONNECT_TIMEOUT_SECONDS", "10")
)
OPENROUTER_API_KEY = (os.getenv("OPENROUTER_API_KEY") or "").strip()
OPENROUTER_SITE_URL = (os.getenv("OPENROUTER_SITE_URL") or BACKEND_PUBLIC_BASE_URL).strip()
OPENROUTER_SITE_NAME = (os.getenv("OPENROUTER_SITE_NAME") or "TransNovel").strip()
OPENROUTER_MODEL = (os.getenv("OPENROUTER_MODEL") or "openai/gpt-5.2").strip()
OPENROUTER_FREE_MODEL = (
    os.getenv("OPENROUTER_FREE_MODEL") or "openai/gpt-oss-120b:free"
).strip()
OPENROUTER_TRANSLATION_TIMEOUT_SECONDS = int(
    os.getenv("OPENROUTER_TRANSLATION_TIMEOUT_SECONDS", "90")
)
OLLAMA_RELEASE_OCR_RESOURCES_BEFORE_REQUEST = (
    os.getenv("TRANSNOVEL_OLLAMA_RELEASE_OCR_RESOURCES", "1").strip().lower()
    in {"1", "true", "yes", "on"}
)
OCR_RELEASE_OLLAMA_MODEL_BEFORE_RUN = (
    os.getenv("TRANSNOVEL_OCR_RELEASE_OLLAMA_MODEL", "1").strip().lower()
    in {"1", "true", "yes", "on"}
)
OLLAMA_EPISODE_TRANSLATION_MAX_CHARS = 1800
NAROU_RAW_BATCH_MAX_EPISODES = int(os.getenv("TRANSNOVEL_RAW_BATCH_MAX_EPISODES", "30"))
NAROU_RAW_BATCH_DELAY_SECONDS = float(
    os.getenv("TRANSNOVEL_RAW_BATCH_DELAY_SECONDS", "1.5")
)
TRANSLATE_BATCH_MAX_EPISODES = int(os.getenv("TRANSNOVEL_TRANSLATE_BATCH_MAX_EPISODES", "30"))
MARIADB_HOST = os.getenv("TRANSNOVEL_DB_HOST", "127.0.0.1")
MARIADB_PORT = int(os.getenv("TRANSNOVEL_DB_PORT", "3307"))
MARIADB_DATABASE = os.getenv("TRANSNOVEL_DB_NAME", "transnovel")
MARIADB_USER = os.getenv("TRANSNOVEL_DB_USER", "transnovel")
MARIADB_PASSWORD = os.getenv("TRANSNOVEL_DB_PASSWORD", "transnovel_local_dev")
_manga_image_storage_dir_raw = os.getenv("TRANSNOVEL_MANGA_IMAGE_DIR")
MANGA_IMAGE_STORAGE_DIR = (
    os.path.abspath(os.path.expanduser(_manga_image_storage_dir_raw))
    if _manga_image_storage_dir_raw
    else os.path.join(BASE_DIR, "storage", "manga")
)
_manga_render_storage_dir_raw = os.getenv("TRANSNOVEL_MANGA_RENDERED_DIR")
MANGA_RENDERED_STORAGE_DIR = (
    os.path.abspath(os.path.expanduser(_manga_render_storage_dir_raw))
    if _manga_render_storage_dir_raw
    else os.path.join(BASE_DIR, "storage", "manga_rendered")
)
_anime_thumbnail_storage_dir_raw = os.getenv("TRANSNOVEL_ANIME_THUMBNAIL_DIR")
ANIME_THUMBNAIL_STORAGE_DIR = (
    os.path.abspath(os.path.expanduser(_anime_thumbnail_storage_dir_raw))
    if _anime_thumbnail_storage_dir_raw
    else os.path.join(BASE_DIR, "storage", "anime_thumbnails")
)
MANGA_RENDER_FONT_PATH = (os.getenv("TRANSNOVEL_MANGA_RENDER_FONT") or "").strip()
MANGA_OCR_FORCE_CPU = os.getenv("TRANSNOVEL_MANGA_OCR_FORCE_CPU", "0").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
MANGA_TEXT_DETECTOR_BACKEND = (
    os.getenv("TRANSNOVEL_MANGA_TEXT_DETECTOR") or "comic-text-detector"
).strip().lower()
MANGA_OCR_LANE_COUNT = max(1, int(os.getenv("TRANSNOVEL_MANGA_OCR_LANE_COUNT", "2")))
MANGA_OCR_LANE_START_METHOD = (
    os.getenv("TRANSNOVEL_MANGA_OCR_LANE_START_METHOD") or "spawn"
).strip().lower()
MANGA_OCR_LANE_IDLE_SHUTDOWN_SECONDS = max(
    0.0,
    float(os.getenv("TRANSNOVEL_MANGA_OCR_LANE_IDLE_SHUTDOWN_SECONDS", "30")),
)
COMIC_TEXT_DETECTOR_DIR = os.path.abspath(
    os.path.expanduser(
        os.getenv("TRANSNOVEL_COMIC_TEXT_DETECTOR_DIR")
        or os.path.join(BASE_DIR, ".local", "vendor", "comic-text-detector")
    )
)
COMIC_TEXT_DETECTOR_MODEL_PATH = os.path.abspath(
    os.path.expanduser(
        os.getenv("TRANSNOVEL_COMIC_TEXT_DETECTOR_MODEL")
        or os.path.join(COMIC_TEXT_DETECTOR_DIR, "data", "comictextdetector.pt.onnx")
    )
)
NAVER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    )
}
RAWKUMA_BROWSER_HEADERS = {
    "User-Agent": NAVER_HEADERS["User-Agent"],
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7,ja;q=0.6",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Upgrade-Insecure-Requests": "1",
}
RAWKUMA_FETCH_BACKEND = (
    os.getenv("TRANSNOVEL_RAWKUMA_FETCH_BACKEND") or "auto"
).strip().lower()
SELENIUM_HEADLESS = os.getenv("TRANSNOVEL_SELENIUM_HEADLESS", "1").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
SELENIUM_PAGELOAD_TIMEOUT_SECONDS = max(
    5.0,
    float(os.getenv("TRANSNOVEL_SELENIUM_PAGELOAD_TIMEOUT_SECONDS", "25")),
)
SELENIUM_WAIT_TIMEOUT_SECONDS = max(
    0.0,
    float(os.getenv("TRANSNOVEL_SELENIUM_WAIT_TIMEOUT_SECONDS", "6")),
)
SELENIUM_CHROME_BINARY = (os.getenv("TRANSNOVEL_SELENIUM_CHROME_BINARY") or "").strip()
DEEPSEEK_WEB_URL = (os.getenv("TRANSNOVEL_DEEPSEEK_WEB_URL") or "https://chat.deepseek.com/").strip()
DEEPSEEK_WEB_HEADLESS = os.getenv("TRANSNOVEL_DEEPSEEK_WEB_HEADLESS", "1").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
DEEPSEEK_WEB_TIMEOUT_SECONDS = max(
    30.0,
    float(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_TIMEOUT_SECONDS", "180")),
)
DEEPSEEK_WEB_STABILITY_SECONDS = max(
    1.5,
    float(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_STABILITY_SECONDS", "3")),
)
DEEPSEEK_WEB_DEBUGGER_ADDRESS = (
    os.getenv("TRANSNOVEL_DEEPSEEK_WEB_DEBUGGER_ADDRESS") or ""
).strip()
DEEPSEEK_WEB_USER_DATA_DIR = (
    os.getenv("TRANSNOVEL_DEEPSEEK_WEB_USER_DATA_DIR")
    or os.path.expanduser("~/.config/google-chrome-transnovel-deepseek")
).strip()
DEEPSEEK_WEB_PROFILE_DIRECTORY = (
    os.getenv("TRANSNOVEL_DEEPSEEK_WEB_PROFILE_DIRECTORY") or "Default"
).strip()
DEEPSEEK_WEB_EMAIL = (os.getenv("TRANSNOVEL_DEEPSEEK_EMAIL") or "").strip()
DEEPSEEK_WEB_PASSWORD = os.getenv("TRANSNOVEL_DEEPSEEK_PASSWORD") or ""
DEEPSEEK_WEB_FORCE_EXPERT = os.getenv("TRANSNOVEL_DEEPSEEK_WEB_FORCE_EXPERT", "1").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
DEEPSEEK_WEB_EXPERT_LABELS = ["Expert", "전문가"]
DEEPSEEK_WEB_DEEPTHINK_LABELS = ["깊은 생각", "DeepThink", "Deep Think"]
DEEPSEEK_WEB_INPUT_CHUNK_SIZE = max(
    60,
    int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_INPUT_CHUNK_SIZE", "120")),
)
DEEPSEEK_WEB_INPUT_CHUNK_DELAY_SECONDS = max(
    0.05,
    float(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_INPUT_CHUNK_DELAY_SECONDS", "0.25")),
)
DEEPSEEK_WEB_INPUT_VERIFY_TIMEOUT_SECONDS = max(
    1.0,
    float(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_INPUT_VERIFY_TIMEOUT_SECONDS", "5")),
)
DEEPSEEK_WEB_FORCE_DEEPTHINK = os.getenv(
    "TRANSNOVEL_DEEPSEEK_WEB_FORCE_DEEPTHINK",
    "1",
).strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
DEEPSEEK_WEB_EPISODES_PER_CHAT = max(
    1,
    int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_EPISODES_PER_CHAT", "6")),
)
DEEPSEEK_WEB_SESSION_RETRY_COUNT = max(
    0,
    int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_SESSION_RETRY_COUNT", "2")),
)
DEEPSEEK_WEB_SUPPORTED_LANES = (1, 2)
DEEPSEEK_WEB_LANE_CONFIGS: dict[int, dict[str, object]] = {
    1: {
        "headless": DEEPSEEK_WEB_HEADLESS,
        "debugger_address": DEEPSEEK_WEB_DEBUGGER_ADDRESS,
        "user_data_dir": DEEPSEEK_WEB_USER_DATA_DIR,
        "profile_directory": DEEPSEEK_WEB_PROFILE_DIRECTORY,
        "email": DEEPSEEK_WEB_EMAIL,
        "password": DEEPSEEK_WEB_PASSWORD,
        "force_expert": DEEPSEEK_WEB_FORCE_EXPERT,
        "force_deepthink": DEEPSEEK_WEB_FORCE_DEEPTHINK,
        "episodes_per_chat": DEEPSEEK_WEB_EPISODES_PER_CHAT,
        "session_retry_count": DEEPSEEK_WEB_SESSION_RETRY_COUNT,
        "chunk_max_items": max(
            1,
            int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_CHUNK_MAX_ITEMS", "40")),
        ),
        "chunk_max_chars": max(
            200,
            int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_CHUNK_MAX_CHARS", "2200")),
        ),
    },
    2: {
        "headless": (os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_HEADLESS") or ("1" if DEEPSEEK_WEB_HEADLESS else "0")).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        },
        "debugger_address": (os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_DEBUGGER_ADDRESS") or "").strip(),
        "user_data_dir": (
            os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_USER_DATA_DIR")
            or os.path.expanduser("~/.config/google-chrome-transnovel-deepseek-2")
        ).strip(),
        "profile_directory": (
            os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_PROFILE_DIRECTORY") or DEEPSEEK_WEB_PROFILE_DIRECTORY
        ).strip(),
        "email": (os.getenv("TRANSNOVEL_DEEPSEEK_2_EMAIL") or "").strip(),
        "password": os.getenv("TRANSNOVEL_DEEPSEEK_2_PASSWORD") or "",
        "force_expert": (os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_FORCE_EXPERT") or ("1" if DEEPSEEK_WEB_FORCE_EXPERT else "0")).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        },
        "force_deepthink": (os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_FORCE_DEEPTHINK") or ("1" if DEEPSEEK_WEB_FORCE_DEEPTHINK else "0")).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        },
        "episodes_per_chat": max(
            1,
            int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_EPISODES_PER_CHAT", str(DEEPSEEK_WEB_EPISODES_PER_CHAT))),
        ),
        "session_retry_count": max(
            0,
            int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_SESSION_RETRY_COUNT", str(DEEPSEEK_WEB_SESSION_RETRY_COUNT))),
        ),
        "chunk_max_items": max(
            1,
            int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_CHUNK_MAX_ITEMS", "80")),
        ),
        "chunk_max_chars": max(
            200,
            int(os.getenv("TRANSNOVEL_DEEPSEEK_WEB_2_CHUNK_MAX_CHARS", "4400")),
        ),
    },
}
HLS_PROXY_REFERER = os.getenv("TRANSNOVEL_HLS_PROXY_REFERER", "https://play.sub3.top/")

HLS_PROXY_HEADERS = {
    "Referer": HLS_PROXY_REFERER,
    "User-Agent": RAWKUMA_BROWSER_HEADERS["User-Agent"],
}
MANGA_OCR_TRANSLATION_SKIP_SENTINEL = "__TRANSNOVEL_SKIP__"

SOURCE_WEIGHTS = {
    "ko.wikipedia.org": 5.0,
    "series.naver.com": 5.0,
    "page.kakao.com": 5.0,
    "ridibooks.com": 4.5,
    "novelpia.com": 4.5,
    "novel.munpia.com": 4.5,
    "joara.com": 4.0,
    "namu.wiki": 3.5,
    "bookcube.com": 3.5,
    "yes24.com": 3.0,
    "aladin.co.kr": 3.0,
    "blog.naver.com": 1.5,
}

NOISE_TEXT_RE = re.compile(
    r"(Keep에 저장|Keep에 바로가기|도움말|검색결과 보기|관련문서 더보기|"
    r"줄거리|외부 링크|개요|옵션 초기화|검색옵션 가이드)"
)
REVIEW_SUFFIX_RE = re.compile(
    r"\s+(애니 완결 리뷰|애니 리뷰|완결 리뷰|리뷰|후기|감상|정보|정리|줄거리).*$"
)
LEADING_LABEL_RE = re.compile(r"^\[[^\]]{1,40}\]\s*")
TITLE_SUFFIX_PATTERNS = [
    re.compile(r"\s*-\s*(웹\s*소설|웹소설|웹툰|만화|코믹|라이트\s*노벨|소설)\s*$"),
    re.compile(r"\s*\[(단행본|웹툰|만화|코믹)\]\s*$"),
    re.compile(r"\s*/\s*(애니메이션|애니|만화)\s*$"),
]
TITLE_NOISE_RE = re.compile(
    r"(라프텔|교보문고|블로그|다시보기|미리보기|스트리밍 서비스|애니리뷰|웹\s*소설\s*/\s*소설)"
)
NCODE_RE = re.compile(r"N\d{4}[A-Z]{1,2}")
TRANSLATION_JOB_ACTIVE_STATUSES = {"running", "stopping"}
MANGA_OCR_BATCH_ACTIVE_STATUSES = {"running", "stopping"}
KO_POST_EDIT_RULES_BY_NCODE: dict[str, list[tuple[str, str]]] = {
    "N1785EK": [
        (r"상태와 고유 스킬", "스테이터스와 고유 스킬"),
        (r"스테이[a-zA-Z]+", "스테이터스"),
        (r"스테이트스", "스테이터스"),
        (r"必勝", "필승"),
        (r"とにかく", "어쨌든"),
        (r"バサッ", "바사삭"),
        (r"바사ッ", "바사삭"),
        (r"うっ", "우읏"),
        (r"우っ", "우읏"),
        (r"▽", ""),
        (r"ぐるるるる〜?[、,]?", "그르르르르~"),
        (r"きゅぅぅぅ〜", "끼이이잉~"),
        (r"ぎゅるる〜?[、,]?", "꼬르르륵~"),
        (r"ぐぅ〜", "꼬르륵~"),
        (r"なるほど[.。]?", "과연."),
        (r"무駄격치", "헛공격"),
        (r"MP의 무駄 사용은", "MP 낭비는"),
        (r"은어쨌든", "은 어쨌든"),
        (r"ドクッ,ドクッ,ドクッ――――", "두근, 두근, 두근――――"),
        (r"그렇言えば", "그러고 보니"),
        (r"言えば", "고 보니"),
        (r"ポワップポワップ", "포왑포왑"),
        (r"포wap포wap", "포왑포왑"),
        (r"ピこ、ビこ、パ、こ、ピ！\s*ぷゥ、ぷチこロ", "피코, 비코, 파, 코, 피! 푸우, 푸치코로"),
        (r"カァァンッ！", "까앙!"),
        (r"グリッ", "쑥"),
        (r"가ッツ포즈", "주먹불끈 포즈"),
        (r"喰ら、え", "받아라"),
        (r"ブォンッ！", "붕!"),
        (r"ガキィンッ！", "깡!"),
        (r"ぐ、ぁっ！？", "윽, 아악!?"),
        (r"気持ち悪い", "기분 나빠"),
        (r"ジュゥゥゥッ！", "지이이익!"),
        (r"ジュゥッ！", "지익!"),
        (r"주우+utsch!", "지익!"),
        (r"주우우+utsch!", "지이익!"),
        (r"う、ぁ……っ！？\s*ぁ、がっ！？", "으, 아...!? 아, 윽!?"),
        (r"あ、ぁぁああ゛あ゛", "아, 아아아아악"),
        (r"ダメだ！", "안 돼!"),
        (r"被りつく[.。]?", "덥석 문다."),
        (r"がぶっ！", "와작!"),
        (r"ぶは", "푸핫"),
        (r"ぺっ", "퉤"),
        (r"げほっ", "콜록"),
        (r"ごほっ", "콜록"),
        (r"ふぅ", "후우"),
        (r"钝く、", "묵직하게, "),
        (r"龟裂", "균열"),
        (r"あ……", "아……"),
        (r"이상 세계물", "이세계물"),
        (r"이상 세계", "이세계"),
        (r"이易 모드", "이지 모드"),
        (r"정수 측정", "수정 측정"),
        (r"정수의 앞에", "수정 앞에"),
        (r"桐原", "키리하라"),
        (r"ふーん", "흐음"),
        (r"イケメンすぎる〜", "너무 이케멘이야〜"),
        (r"이케멘너무해〜", "너무 이케멘이야〜"),
        (r"겸손해요よねー", "겸손하네요ー"),
        (r"겸손해요그렇네ー", "겸손하네요ー"),
        (r"すぎる〜", "너무해〜"),
        (r"よねー", "그렇네ー"),
    ],
}
translation_job_lock = Lock()
translation_jobs: dict[str, dict] = {}
MANGA_OCR_BATCH_JOB_STAGES = {"prepare", "run"}
manga_ocr_job_lock = Lock()
manga_ocr_jobs: dict[str, dict] = {}
title_translation_cache_lock = Lock()
title_translation_cache_worker_running = False
manga_ocr_translation_progress_lock = Lock()
manga_ocr_translation_progress: dict[str, dict] = {}
MANGA_OCR_LANE_EXECUTORS: dict[int, ProcessPoolExecutor] = {}
MANGA_OCR_LANE_EXECUTORS_LOCK = Lock()
MANGA_OCR_LANE_IDLE_TIMERS: dict[int, Timer] = {}
MANGA_OCR_LANE_LOCK_DIR = os.path.join(BASE_DIR, ".local", "locks", "manga_ocr")
deepseek_web_translation_locks: dict[int, Lock] = {
    lane: Lock() for lane in DEEPSEEK_WEB_SUPPORTED_LANES
}
deepseek_web_attached_tab_handles: dict[int, str | None] = {
    lane: None for lane in DEEPSEEK_WEB_SUPPORTED_LANES
}
deepseek_web_episode_count_in_chat: dict[int, int] = {
    lane: 0 for lane in DEEPSEEK_WEB_SUPPORTED_LANES
}
deepseek_web_persistent_drivers: dict[int, object | None] = {
    lane: None for lane in DEEPSEEK_WEB_SUPPORTED_LANES
}
BACKEND_RUNTIME_LOCK_DIR = os.path.join(BASE_DIR, ".local", "locks", "backend")
BACKEND_PRIMARY_INSTANCE_LOCK_PATH = os.path.join(
    BACKEND_RUNTIME_LOCK_DIR, "primary-instance.lock"
)
BACKEND_PRIMARY_INSTANCE_LOCK_FILE = None
BACKEND_PRIMARY_INSTANCE_ACTIVE = False


class SearchRequest(BaseModel):
    title_input: str


class RawHit(BaseModel):
    query_used: str
    title: str
    snippet: str
    url: str


class SearchResponse(BaseModel):
    title_input: str
    corrected_query: str | None = None
    estimated_title: str | None = None
    title_candidates: List[str]
    raw_hits: List[RawHit]


class JpCandidateRequest(BaseModel):
    normalized_ko: str
    raw_hits: List[RawHit] = Field(default_factory=list)


class JpCandidateResponse(BaseModel):
    normalized_ko: str
    candidates_jp: List[str]
    keyword_candidates_jp: List[str]
    romaji_candidates_jp: List[str] = []


class JpTitleTranslationRequest(BaseModel):
    titles: List[str]


class JpTitleTranslationItem(BaseModel):
    title_jp: str
    title_ko: str | None = None


class JpTitleTranslationResponse(BaseModel):
    items: List[JpTitleTranslationItem]


class CachedJpTitleTranslationItem(BaseModel):
    title_jp: str
    title_ko: str | None = None
    status: str
    updated_at: str | None = None


class CachedJpTitleTranslationResponse(BaseModel):
    items: List[CachedJpTitleTranslationItem]


class EpisodeTranslationRequest(BaseModel):
    ncode: str | None = None
    episode_title_jp: str
    body_jp: str


class EpisodeTranslationResponse(BaseModel):
    episode_title_jp: str
    episode_title_ko: str | None = None
    body_jp: str
    body_ko: str
    chunk_count: int


class LibraryNovelUpsertRequest(BaseModel):
    title: str
    translated_title_ko: str | None = None
    ncode: str
    writer: str = ""
    writer_ko: str | None = None
    story: str = ""
    story_ko: str | None = None
    keyword: str = ""
    genre: int | None = None
    biggenre: int | None = None
    general_firstup: str | None = None
    general_lastup: str | None = None
    general_all_no: int | None = None
    global_point: int | None = None
    fav_novel_cnt: int | None = None
    source_title_input: str | None = None
    corrected_query: str | None = None
    selected_candidate: str | None = None
    selected_jp_candidate: str | None = None
    selected_jp_candidate_kind: str | None = None


class LibraryNovelResponse(BaseModel):
    ncode: str
    title: str
    translated_title_ko: str | None = None
    writer: str
    writer_ko: str | None = None
    story: str
    story_ko: str | None = None
    keyword: str
    genre: int | None = None
    biggenre: int | None = None
    general_firstup: str | None = None
    general_lastup: str | None = None
    total_episode_count: int | None = None
    global_point: int | None = None
    fav_novel_cnt: int | None = None
    source_title_input: str | None = None
    corrected_query: str | None = None
    selected_candidate: str | None = None
    selected_jp_candidate: str | None = None
    selected_jp_candidate_kind: str | None = None
    raw_downloaded_episode_count: int
    translated_episode_count: int
    downloaded_episode_count: int
    latest_downloaded_episode_no: int | None = None
    translation_job: "TranslationJobStatusResponse | None" = None
    added_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class LibraryNovelListResponse(BaseModel):
    items: List[LibraryNovelResponse]


class DownloadedEpisodeInfo(BaseModel):
    ncode: str
    episode_no: int
    episode_title: str
    episode_title_ko: str | None = None
    episode_url: str
    chunk_count: int


class DownloadNextEpisodeResponse(BaseModel):
    novel: LibraryNovelResponse
    episode: DownloadedEpisodeInfo


class RawBatchDownloadRequest(BaseModel):
    episode_count: int = 10


class RawBatchDownloadResponse(BaseModel):
    novel: LibraryNovelResponse
    episodes: List[DownloadedEpisodeInfo]
    requested_episode_count: int
    downloaded_episode_count: int
    throttle_seconds: float
    stopped_reason: str | None = None


class LibraryNovelRefreshResponse(BaseModel):
    novel: LibraryNovelResponse
    refreshed_at: str


class LatestRankingItemResponse(BaseModel):
    rank: int
    ranking_point: int | None = None
    ncode: str
    title: str
    writer: str
    writer_ko: str | None = None
    story: str
    story_ko: str | None = None
    keyword: str
    genre: int | None = None
    biggenre: int | None = None
    general_firstup: str | None = None
    general_lastup: str | None = None
    total_episode_count: int | None = None
    global_point: int | None = None
    fav_novel_cnt: int | None = None
    narou_url: str


class LatestRankingResponse(BaseModel):
    period: str
    genre: int
    genre_label: str
    month: str | None = None
    item_count: int
    items: List[LatestRankingItemResponse]
    fetched_at: str


class TranslateBatchRequest(BaseModel):
    episode_count: int = 10


class TranslateJobStartRequest(BaseModel):
    episode_count: int | None = None


class TranslateNextEpisodeResponse(BaseModel):
    novel: LibraryNovelResponse
    episode: DownloadedEpisodeInfo


class TranslateBatchResponse(BaseModel):
    novel: LibraryNovelResponse
    episodes: List[DownloadedEpisodeInfo]
    requested_episode_count: int
    translated_episode_count: int
    stopped_reason: str | None = None


class TranslationJobStatusResponse(BaseModel):
    ncode: str
    status: str
    requested_episode_count: int | None = None
    planned_episode_count: int = 0
    translated_episode_count: int = 0
    failed_episode_count: int = 0
    current_episode_no: int | None = None
    last_completed_episode_no: int | None = None
    last_error: str | None = None
    stopped_reason: str | None = None
    started_at: str | None = None
    updated_at: str | None = None
    finished_at: str | None = None


class LibraryEpisodeResponse(BaseModel):
    ncode: str
    episode_no: int
    episode_title: str
    episode_title_ko: str | None = None
    episode_url: str | None = None
    body: str
    body_translated: str | None = None
    downloaded_at: str | None = None
    updated_at: str | None = None


class LibraryEpisodeListResponse(BaseModel):
    items: List[LibraryEpisodeResponse]


class TranslationTermUpsertRequest(BaseModel):
    source_jp: str
    target_ko: str
    notes: str | None = None


class TranslationTermResponse(BaseModel):
    id: int
    scope_ncode: str
    source_jp: str
    target_ko: str
    notes: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class TranslationTermListResponse(BaseModel):
    items: List[TranslationTermResponse]


class LibraryNovelDetailResponse(LibraryNovelResponse):
    translation_terms: List[TranslationTermResponse]


LibraryNovelResponse.model_rebuild()
LibraryNovelDetailResponse.model_rebuild()


class MangaSearchItem(BaseModel):
    title: str
    url: str
    thumbnail: str | None = None


class MangaSearchResponse(BaseModel):
    items: List[MangaSearchItem]


JP_GENERIC_KEYWORD_BLOCKLIST = {
    "異世界",
    "転生",
    "転移",
    "最強",
    "チート",
    "魔法",
    "冒険",
    "冒険者",
    "学園",
    "復讐",
    "スキル",
    "状態異常",
}
JP_INVENTED_TITLE_SUFFIX_BLOCKLIST = (
    "物語",
    "冒険譚",
    "戦記",
    "記録",
    "譚",
    "伝",
    "クロニクル",
)
KO_STORY_TITLE_HINTS = (
    "이야기",
    "모험",
    "전기",
    "기록",
    "전설",
    "연대기",
    "담",
    "크로니클",
)
LATEST_RANKING_LIMIT = 100
LATEST_RANKING_GENRES = {201: "하이 판타지", 202: "로우 판타지"}
ROMAJI_ENGLISH_TOKEN_MAP = {
    "sukiru": "skill",
    "paatii": "party",
    "paatei": "party",
    "paateii": "party",
    "paati": "party",
    "reberu": "level",
    "kurasu": "class",
    "chiito": "cheat",
    "suteetasu": "status",
    "jobu": "job",
    "bosu": "boss",
    "doragon": "dragon",
    "goburin": "goblin",
    "masutaa": "master",
}
ROMAJI_SEARCH_PARTICLES = {"de", "ni", "no", "ga", "wo", "o", "to", "made", "kara", "yori", "he", "wa", "mo"}
ROMAJI_SEARCH_PRIORITY_TOKENS = {
    "hazure",
    "waku",
    "joutai",
    "ijou",
    "skill",
    "sukiru",
    "status",
    "saikyou",
    "party",
    "cheat",
    "level",
    "class",
}
ROMAJI_SEARCH_GENERIC_TOKENS = {
    "ore",
    "boku",
    "watashi",
    "subete",
    "hakai",
    "monogatari",
    "sekai",
    "natta",
    "ninaru",
    "saikyou",
}

PYKAKASI_CONVERTER = pykakasi_factory() if pykakasi_factory else None
MANGA_OCR_ENGINE = None
MANGA_OCR_ENGINE_LOCK = Lock()
MANGA_OCR_DETECTOR = None
MANGA_OCR_DETECTOR_LOCK = Lock()
MANGA_COMIC_TEXT_DETECTOR = None
MANGA_COMIC_TEXT_DETECTOR_LOCK = Lock()
MANGA_COMIC_TEXT_DETECTOR_INFERENCE = None
MANGA_RENDER_FONT_CACHE_PATH = None
MANGA_RENDER_FONT_LOCK = Lock()


def clean_text(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"【\s+", "【", text)
    text = re.sub(r"\s+】", "】", text)
    text = re.sub(r"<\s+", "<", text)
    text = re.sub(r"\s+>", ">", text)
    return text.strip()


def slugify_storage_component(value: str | None, fallback: str) -> str:
    cleaned = clean_text(value or "")
    cleaned = re.sub(r"[^\w.-]+", "-", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-.")
    if not cleaned:
        return fallback
    return cleaned[:80]


def make_repo_relative_path(path: str) -> str:
    absolute_path = os.path.abspath(path)
    try:
        if os.path.commonpath([BASE_DIR, absolute_path]) == BASE_DIR:
            return os.path.relpath(absolute_path, BASE_DIR)
    except ValueError:
        pass
    return absolute_path


def get_manga_episode_storage_dir(
    manga_id: str, episode_no: int, episode_title: str | None
) -> str:
    title_slug = slugify_storage_component(
        episode_title,
        fallback=f"episode-{episode_no:04d}",
    )
    return os.path.join(
        MANGA_IMAGE_STORAGE_DIR,
        manga_id,
        f"{episode_no:04d}_{title_slug}",
    )


def get_manga_episode_rendered_dir(
    manga_id: str, episode_no: int, episode_title: str | None
) -> str:
    title_slug = slugify_storage_component(
        episode_title,
        fallback=f"episode-{episode_no:04d}",
    )
    return os.path.join(
        MANGA_RENDERED_STORAGE_DIR,
        manga_id,
        f"{episode_no:04d}_{title_slug}",
    )


def get_anime_thumbnail_storage_dir(anime_id: int) -> str:
    return os.path.join(ANIME_THUMBNAIL_STORAGE_DIR, str(anime_id))


def list_anime_thumbnail_files(anime_id: int) -> list[str]:
    thumbnail_dir = get_anime_thumbnail_storage_dir(anime_id)
    if not os.path.isdir(thumbnail_dir):
        return []

    files = [
        os.path.join(thumbnail_dir, filename)
        for filename in os.listdir(thumbnail_dir)
        if os.path.isfile(os.path.join(thumbnail_dir, filename))
    ]
    return sorted(files)


def find_anime_thumbnail_file(anime_id: int) -> str | None:
    files = list_anime_thumbnail_files(anime_id)
    return files[0] if files else None


def get_anime_thumbnail_public_url(anime_id: int) -> str:
    return f"/api/anime-thumbnails/{anime_id}"


def download_anime_thumbnail_file(
    thumbnail_url: str,
    referer_url: str,
    anime_id: int,
) -> str:
    response = None
    absolute_thumbnail_url = urljoin(referer_url, thumbnail_url)
    session = create_rawkuma_session()
    thumbnail_dir = get_anime_thumbnail_storage_dir(anime_id)

    try:
        response = rawkuma_get(
            session,
            absolute_thumbnail_url,
            referer=referer_url,
            timeout=30,
            stream=True,
            accept="image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"anime thumbnail download failed: {exc}") from exc

    extension = infer_anime_thumbnail_extension(
        absolute_thumbnail_url,
        response.headers.get("Content-Type"),
    )
    filename = f"poster{extension}"
    final_path = os.path.join(thumbnail_dir, filename)
    temp_path = f"{final_path}.tmp"

    try:
        os.makedirs(thumbnail_dir, exist_ok=True)
        for existing_file in list_anime_thumbnail_files(anime_id):
            if os.path.abspath(existing_file) != os.path.abspath(final_path):
                try:
                    os.remove(existing_file)
                except OSError:
                    pass
        with open(temp_path, "wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 64):
                if chunk:
                    file.write(chunk)
        os.replace(temp_path, final_path)
    finally:
        if response is not None:
            response.close()
        if os.path.exists(temp_path):
            os.remove(temp_path)

    return final_path


def serve_anime_thumbnail(anime_id: int) -> Response | FileResponse:
    row = fetch_anime_library_row_by_id(anime_id)
    raw_thumbnail_url = normalize_anime_library_url(row.get("thumbnail"))
    cached_thumbnail_path = find_anime_thumbnail_file(anime_id)

    if not cached_thumbnail_path and raw_thumbnail_url and is_absolute_http_url(raw_thumbnail_url):
        referer_url = normalize_anime_library_url(row.get("original_url")) or raw_thumbnail_url
        try:
            cached_thumbnail_path = download_anime_thumbnail_file(
                raw_thumbnail_url,
                referer_url,
                anime_id,
            )
        except HTTPException:
            cached_thumbnail_path = None

    if not cached_thumbnail_path or not os.path.isfile(cached_thumbnail_path):
        raise HTTPException(status_code=404, detail="anime thumbnail not found")

    media_type = mimetypes.guess_type(cached_thumbnail_path)[0] or "image/jpeg"
    return FileResponse(cached_thumbnail_path, media_type=media_type)


def list_manga_episode_rendered_files(
    manga_id: str,
    episode_no: int,
    episode_title: str | None,
) -> list[str]:
    rendered_dir = get_manga_episode_rendered_dir(manga_id, episode_no, episode_title)
    if not os.path.isdir(rendered_dir):
        return []

    image_paths: list[str] = []
    for filename in os.listdir(rendered_dir):
        absolute_path = os.path.join(rendered_dir, filename)
        if not os.path.isfile(absolute_path):
            continue
        _, extension = os.path.splitext(filename)
        if extension.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            continue
        image_paths.append(absolute_path)

    def sort_key(path: str) -> tuple[int, str]:
        filename = os.path.basename(path)
        stem, _ = os.path.splitext(filename)
        try:
            return (int(stem), filename)
        except ValueError:
            return (10**9, filename)

    return sorted(image_paths, key=sort_key)


def resolve_manga_render_font_path() -> str | None:
    global MANGA_RENDER_FONT_CACHE_PATH

    if MANGA_RENDER_FONT_CACHE_PATH is not None:
        return MANGA_RENDER_FONT_CACHE_PATH

    with MANGA_RENDER_FONT_LOCK:
        if MANGA_RENDER_FONT_CACHE_PATH is not None:
            return MANGA_RENDER_FONT_CACHE_PATH

        candidate_paths = []
        if MANGA_RENDER_FONT_PATH:
            candidate_paths.append(os.path.abspath(os.path.expanduser(MANGA_RENDER_FONT_PATH)))

        candidate_paths.extend(
            [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
                "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ]
        )

        for candidate_path in candidate_paths:
            if candidate_path and os.path.isfile(candidate_path):
                MANGA_RENDER_FONT_CACHE_PATH = candidate_path
                return candidate_path

        if shutil.which("fc-match"):
            for family_name in ("Noto Sans CJK KR", "Noto Sans KR", "NanumGothic", "DejaVu Sans"):
                try:
                    result = subprocess.run(
                        ["fc-match", "-f", "%{file}\n", family_name],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        check=True,
                    )
                except (OSError, subprocess.SubprocessError):
                    continue

                font_path = clean_text(result.stdout)
                if font_path and os.path.isfile(font_path):
                    MANGA_RENDER_FONT_CACHE_PATH = font_path
                    return font_path

        MANGA_RENDER_FONT_CACHE_PATH = ""
        return None


def load_manga_render_font(size: int):
    if ImageFont is None:
        raise HTTPException(status_code=503, detail="Pillow font support is unavailable.")

    font_path = resolve_manga_render_font_path()
    if font_path:
        try:
            return ImageFont.truetype(font_path, size=size)
        except OSError:
            pass

    return ImageFont.load_default()


def infer_manga_image_extension(image_url: str, content_type: str | None) -> str:
    normalized_content_type = clean_text(content_type or "").split(";", 1)[0].lower()
    if normalized_content_type == "image/jpeg":
        return ".jpg"
    if normalized_content_type == "image/png":
        return ".png"
    if normalized_content_type == "image/webp":
        return ".webp"
    if normalized_content_type == "image/gif":
        return ".gif"
    if normalized_content_type == "image/avif":
        return ".avif"

    _, ext = os.path.splitext(urlparse(image_url).path)
    normalized_ext = ext.lower()
    if normalized_ext in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}:
        return ".jpg" if normalized_ext == ".jpeg" else normalized_ext

    guessed_ext = mimetypes.guess_extension(normalized_content_type) if normalized_content_type else None
    if guessed_ext in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}:
        return ".jpg" if guessed_ext == ".jpeg" else guessed_ext

    return ".jpg"


def infer_anime_thumbnail_extension(image_url: str, content_type: str | None) -> str:
    normalized_content_type = clean_text(content_type or "").split(";", 1)[0].lower()
    if normalized_content_type == "image/jpeg":
        return ".jpg"
    if normalized_content_type == "image/png":
        return ".png"
    if normalized_content_type == "image/webp":
        return ".webp"
    if normalized_content_type == "image/gif":
        return ".gif"
    if normalized_content_type == "image/avif":
        return ".avif"

    _, ext = os.path.splitext(urlparse(image_url).path)
    normalized_ext = ext.lower()
    if normalized_ext in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}:
        return ".jpg" if normalized_ext == ".jpeg" else normalized_ext

    guessed_ext = mimetypes.guess_extension(normalized_content_type) if normalized_content_type else None
    if guessed_ext in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}:
        return ".jpg" if guessed_ext == ".jpeg" else guessed_ext

    return ".jpg"


def resolve_local_path(path: str | None) -> str | None:
    normalized = clean_text(path or "")
    if not normalized:
        return None
    if os.path.isabs(normalized):
        return normalized
    return os.path.join(BASE_DIR, normalized)


def boxes_overlap_or_touch(
    left_box: tuple[int, int, int, int],
    right_box: tuple[int, int, int, int],
    padding: int = 18,
) -> bool:
    left_x1, left_y1, left_x2, left_y2 = left_box
    right_x1, right_y1, right_x2, right_y2 = right_box

    return not (
        left_x2 + padding < right_x1
        or right_x2 + padding < left_x1
        or left_y2 + padding < right_y1
        or right_y2 + padding < left_y1
    )


def merge_detected_boxes(
    boxes: list[tuple[int, int, int, int]], padding: int = 18
) -> list[tuple[int, int, int, int]]:
    merged = list(boxes)
    changed = True

    while changed:
        changed = False
        next_boxes: list[tuple[int, int, int, int]] = []

        while merged:
            current = merged.pop(0)
            current_x1, current_y1, current_x2, current_y2 = current
            remaining: list[tuple[int, int, int, int]] = []

            for candidate in merged:
                if boxes_overlap_or_touch(
                    (current_x1, current_y1, current_x2, current_y2),
                    candidate,
                    padding=padding,
                ):
                    candidate_x1, candidate_y1, candidate_x2, candidate_y2 = candidate
                    current_x1 = min(current_x1, candidate_x1)
                    current_y1 = min(current_y1, candidate_y1)
                    current_x2 = max(current_x2, candidate_x2)
                    current_y2 = max(current_y2, candidate_y2)
                    changed = True
                else:
                    remaining.append(candidate)

            next_boxes.append((current_x1, current_y1, current_x2, current_y2))
            merged = remaining

        merged = next_boxes

    return merged


def should_skip_easyocr_detected_box(
    page_width: int,
    page_height: int,
    box_x1: int,
    box_y1: int,
    box_x2: int,
    box_y2: int,
) -> bool:
    box_width = max(box_x2 - box_x1 + 1, 1)
    box_height = max(box_y2 - box_y1 + 1, 1)
    if box_width < 10 or box_height < 10:
        return True

    width_ratio = box_width / max(page_width, 1)
    height_ratio = box_height / max(page_height, 1)
    area_ratio = (box_width * box_height) / max(page_width * page_height, 1)

    if width_ratio >= 0.9 and height_ratio >= 0.9:
        return True
    if area_ratio >= 0.45:
        return True

    return False


def dedupe_easyocr_boxes(
    boxes: list[tuple[int, int, int, int]],
    overlap_threshold: float = 0.85,
) -> list[tuple[int, int, int, int]]:
    deduped: list[tuple[int, int, int, int]] = []

    for candidate in sorted(boxes, key=lambda item: ((item[2] - item[0]) * (item[3] - item[1]))):
        keep = True
        candidate_area = max((candidate[2] - candidate[0]) * (candidate[3] - candidate[1]), 1)
        for existing in deduped:
            inter_x1 = max(candidate[0], existing[0])
            inter_y1 = max(candidate[1], existing[1])
            inter_x2 = min(candidate[2], existing[2])
            inter_y2 = min(candidate[3], existing[3])
            if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
                continue

            intersection = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)
            if intersection / candidate_area >= overlap_threshold:
                keep = False
                break

        if keep:
            deduped.append(candidate)

    return sorted(deduped, key=lambda item: (item[1], item[0]))


def get_box_axis_overlap(start_a: int, end_a: int, start_b: int, end_b: int) -> int:
    return max(0, min(end_a, end_b) - max(start_a, start_b) + 1)


def get_box_axis_gap(start_a: int, end_a: int, start_b: int, end_b: int) -> int:
    overlap = get_box_axis_overlap(start_a, end_a, start_b, end_b)
    if overlap > 0:
        return 0
    if end_a < start_b:
        return start_b - end_a
    return start_a - end_b


def should_merge_easyocr_boxes(
    left_box: tuple[int, int, int, int],
    right_box: tuple[int, int, int, int],
) -> bool:
    if boxes_overlap_or_touch(left_box, right_box, padding=12):
        return True

    left_x1, left_y1, left_x2, left_y2 = left_box
    right_x1, right_y1, right_x2, right_y2 = right_box
    left_width = max(left_x2 - left_x1 + 1, 1)
    left_height = max(left_y2 - left_y1 + 1, 1)
    right_width = max(right_x2 - right_x1 + 1, 1)
    right_height = max(right_y2 - right_y1 + 1, 1)
    min_width = min(left_width, right_width)
    min_height = min(left_height, right_height)
    max_width = max(left_width, right_width)
    max_height = max(left_height, right_height)

    x_overlap = get_box_axis_overlap(left_x1, left_x2, right_x1, right_x2)
    y_overlap = get_box_axis_overlap(left_y1, left_y2, right_y1, right_y2)
    x_gap = get_box_axis_gap(left_x1, left_x2, right_x1, right_x2)
    y_gap = get_box_axis_gap(left_y1, left_y2, right_y1, right_y2)

    x_overlap_ratio = x_overlap / max(min_width, 1)
    y_overlap_ratio = y_overlap / max(min_height, 1)
    left_center_x = (left_x1 + left_x2) / 2
    left_center_y = (left_y1 + left_y2) / 2
    right_center_x = (right_x1 + right_x2) / 2
    right_center_y = (right_y1 + right_y2) / 2
    center_x_diff = abs(left_center_x - right_center_x)
    center_y_diff = abs(left_center_y - right_center_y)

    merged_width = max(left_x2, right_x2) - min(left_x1, right_x1) + 1
    merged_height = max(left_y2, right_y2) - min(left_y1, right_y1) + 1

    vertical_stack = (
        y_gap <= max(26, int(min_height * 0.6))
        and (
            x_overlap_ratio >= 0.38
            or center_x_diff <= max(28, int(max_width * 0.7))
            or x_gap <= max(16, int(min_width * 0.45))
        )
        and merged_width <= max_width + min_width + max(28, int(min_width * 0.9))
    )
    horizontal_stack = (
        x_gap <= max(26, int(min_width * 0.6))
        and (
            y_overlap_ratio >= 0.45
            or center_y_diff <= max(28, int(max_height * 0.7))
            or y_gap <= max(16, int(min_height * 0.45))
        )
        and merged_height <= max_height + min_height + max(28, int(min_height * 0.9))
    )

    return vertical_stack or horizontal_stack


def merge_easyocr_boxes(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    merged = sorted(boxes, key=lambda item: (item[1], item[0]))
    changed = True

    while changed:
        changed = False
        next_boxes: list[tuple[int, int, int, int]] = []

        while merged:
            current_x1, current_y1, current_x2, current_y2 = merged.pop(0)
            remaining: list[tuple[int, int, int, int]] = []

            for candidate in merged:
                if should_merge_easyocr_boxes(
                    (current_x1, current_y1, current_x2, current_y2),
                    candidate,
                ):
                    candidate_x1, candidate_y1, candidate_x2, candidate_y2 = candidate
                    current_x1 = min(current_x1, candidate_x1)
                    current_y1 = min(current_y1, candidate_y1)
                    current_x2 = max(current_x2, candidate_x2)
                    current_y2 = max(current_y2, candidate_y2)
                    changed = True
                else:
                    remaining.append(candidate)

            next_boxes.append((current_x1, current_y1, current_x2, current_y2))
            merged = remaining

        merged = dedupe_easyocr_boxes(next_boxes, overlap_threshold=0.92)

    return sorted(merged, key=lambda item: (item[1], item[0]))


def patch_legacy_numpy_aliases() -> None:
    if np is None:
        return

    alias_map = {
        "bool8": np.bool_,
        "float_": np.float64,
        "int_": np.int64,
        "complex_": np.complex128,
    }
    for alias_name, alias_value in alias_map.items():
        if not hasattr(np, alias_name):
            setattr(np, alias_name, alias_value)


def load_comic_text_detector_inference_module():
    global MANGA_COMIC_TEXT_DETECTOR_INFERENCE

    if MANGA_COMIC_TEXT_DETECTOR_INFERENCE is not None:
        return MANGA_COMIC_TEXT_DETECTOR_INFERENCE

    if not os.path.isdir(COMIC_TEXT_DETECTOR_DIR):
        raise HTTPException(
            status_code=503,
            detail=f"comic-text-detector directory not found: {COMIC_TEXT_DETECTOR_DIR}",
        )
    if not os.path.isfile(COMIC_TEXT_DETECTOR_MODEL_PATH):
        raise HTTPException(
            status_code=503,
            detail=f"comic-text-detector model not found: {COMIC_TEXT_DETECTOR_MODEL_PATH}",
        )

    patch_legacy_numpy_aliases()
    if COMIC_TEXT_DETECTOR_DIR not in sys.path:
        sys.path.insert(0, COMIC_TEXT_DETECTOR_DIR)

    try:
        MANGA_COMIC_TEXT_DETECTOR_INFERENCE = importlib.import_module("inference")
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"comic-text-detector import failed: {exc}",
        ) from exc

    return MANGA_COMIC_TEXT_DETECTOR_INFERENCE


def get_manga_comic_text_detector():
    global MANGA_COMIC_TEXT_DETECTOR

    if cv2 is None:
        raise HTTPException(status_code=503, detail="opencv-python is not installed.")

    if MANGA_COMIC_TEXT_DETECTOR is not None:
        return MANGA_COMIC_TEXT_DETECTOR

    with MANGA_COMIC_TEXT_DETECTOR_LOCK:
        if MANGA_COMIC_TEXT_DETECTOR is None:
            inference_module = load_comic_text_detector_inference_module()
            try:
                detector_device = "cuda" if (torch is not None and torch.cuda.is_available() and not MANGA_OCR_FORCE_CPU) else "cpu"
                MANGA_COMIC_TEXT_DETECTOR = inference_module.TextDetector(
                    model_path=COMIC_TEXT_DETECTOR_MODEL_PATH,
                    input_size=1024,
                    device=detector_device,
                    act="leaky",
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"comic-text-detector initialization failed: {exc}",
                ) from exc

    return MANGA_COMIC_TEXT_DETECTOR


def analyze_manga_page_image_via_comic_text_detector(image_path: str) -> dict:
    if Image is None:
        raise HTTPException(
            status_code=503,
            detail="Pillow is not installed. OCR prepare is unavailable.",
        )

    if cv2 is None:
        raise HTTPException(status_code=503, detail="opencv-python is not installed.")

    resolved_path = resolve_local_path(image_path)
    if not resolved_path or not os.path.isfile(resolved_path):
        raise HTTPException(status_code=404, detail="OCR 대상 이미지 파일을 찾지 못했습니다.")

    try:
        with Image.open(resolved_path) as original_image:
            width, height = original_image.size
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"OCR 이미지 열기 실패: {exc}") from exc

    image = cv2.imread(resolved_path, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=502, detail="comic-text-detector 이미지 로딩 실패")

    detector = get_manga_comic_text_detector()
    inference_module = load_comic_text_detector_inference_module()

    try:
        _, _, block_list = detector(
            image,
            refine_mode=inference_module.REFINEMASK_ANNOTATION,
            keep_undetected_mask=True,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"comic-text-detector inference failed: {exc}",
        ) from exc

    blocks: list[dict[str, int | None | str]] = []
    for block in block_list or []:
        xyxy = getattr(block, "xyxy", None)
        if not xyxy or len(xyxy) != 4:
            continue

        box_x1, box_y1, box_x2, box_y2 = [int(round(float(value))) for value in xyxy]
        if should_skip_easyocr_detected_box(width, height, box_x1, box_y1, box_x2, box_y2):
            continue

        pad_x = max(4, int((box_x2 - box_x1 + 1) * 0.06))
        pad_y = max(4, int((box_y2 - box_y1 + 1) * 0.08))
        x1 = max(box_x1 - pad_x, 0)
        y1 = max(box_y1 - pad_y, 0)
        x2 = min(box_x2 + pad_x, width - 1)
        y2 = min(box_y2 + pad_y, height - 1)
        blocks.append(
            {
                "bbox_x": x1,
                "bbox_y": y1,
                "bbox_width": max(x2 - x1 + 1, 1),
                "bbox_height": max(y2 - y1 + 1, 1),
                "confidence": None,
                "detection_source": "comic-text-detector",
            }
        )

    return {
        "width": width,
        "height": height,
        "blocks": blocks,
    }


def get_manga_ocr_detector():
    global MANGA_OCR_DETECTOR

    if easyocr is None:
        return None

    if MANGA_OCR_DETECTOR is not None:
        return MANGA_OCR_DETECTOR

    with MANGA_OCR_DETECTOR_LOCK:
        if MANGA_OCR_DETECTOR is None:
            try:
                use_gpu = False
                try:
                    use_gpu = bool(not MANGA_OCR_FORCE_CPU and torch.cuda.is_available())
                except Exception:
                    use_gpu = False

                MANGA_OCR_DETECTOR = easyocr.Reader(
                    ["ja", "en"],
                    gpu=use_gpu,
                    detector=True,
                    recognizer=False,
                    verbose=False,
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"easyocr initialization failed: {exc}",
                ) from exc

    return MANGA_OCR_DETECTOR


def analyze_manga_page_image_via_easyocr(image_path: str) -> dict:
    if Image is None:
        raise HTTPException(
            status_code=503,
            detail="Pillow is not installed. OCR prepare is unavailable.",
        )

    detector = get_manga_ocr_detector()
    if detector is None:
        raise HTTPException(status_code=503, detail="easyocr is not installed.")

    resolved_path = resolve_local_path(image_path)
    if not resolved_path or not os.path.isfile(resolved_path):
        raise HTTPException(status_code=404, detail="OCR 대상 이미지 파일을 찾지 못했습니다.")

    try:
        with Image.open(resolved_path) as original_image:
            width, height = original_image.size
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"OCR 이미지 열기 실패: {exc}") from exc

    try:
        detect_result = detector.detect(
            resolved_path,
            min_size=8,
            text_threshold=0.6,
            low_text=0.3,
            link_threshold=0.2,
            canvas_size=2560,
            mag_ratio=1.5,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"easyocr detect failed: {exc}") from exc

    horizontal_list = detect_result[0][0] if detect_result and detect_result[0] else []
    free_list = detect_result[1][0] if len(detect_result) > 1 and detect_result[1] else []

    detected_boxes: list[tuple[int, int, int, int]] = []
    for box in horizontal_list:
        try:
            x_min, x_max, y_min, y_max = [int(round(float(value))) for value in box]
        except (TypeError, ValueError):
            continue

        if should_skip_easyocr_detected_box(width, height, x_min, y_min, x_max, y_max):
            continue
        detected_boxes.append((x_min, y_min, x_max, y_max))

    for polygon in free_list:
        try:
            points = [(float(point[0]), float(point[1])) for point in polygon]
        except (TypeError, ValueError, IndexError):
            continue

        x_values = [point[0] for point in points]
        y_values = [point[1] for point in points]
        x_min = int(round(min(x_values)))
        x_max = int(round(max(x_values)))
        y_min = int(round(min(y_values)))
        y_max = int(round(max(y_values)))
        if should_skip_easyocr_detected_box(width, height, x_min, y_min, x_max, y_max):
            continue
        detected_boxes.append((x_min, y_min, x_max, y_max))

    deduped_boxes = dedupe_easyocr_boxes(detected_boxes)
    merged_boxes = merge_easyocr_boxes(deduped_boxes)
    blocks: list[dict[str, int | None | str]] = []
    for box_x1, box_y1, box_x2, box_y2 in merged_boxes:
        pad_x = max(4, int((box_x2 - box_x1 + 1) * 0.06))
        pad_y = max(4, int((box_y2 - box_y1 + 1) * 0.08))
        x1 = max(box_x1 - pad_x, 0)
        y1 = max(box_y1 - pad_y, 0)
        x2 = min(box_x2 + pad_x, width - 1)
        y2 = min(box_y2 + pad_y, height - 1)
        blocks.append(
            {
                "bbox_x": x1,
                "bbox_y": y1,
                "bbox_width": max(x2 - x1 + 1, 1),
                "bbox_height": max(y2 - y1 + 1, 1),
                "confidence": None,
                "detection_source": "easyocr",
            }
        )

    return {
        "width": width,
        "height": height,
        "blocks": blocks,
    }


def analyze_manga_page_image_via_heuristic(image_path: str) -> dict:
    if Image is None:
        raise HTTPException(
            status_code=503,
            detail="Pillow is not installed. OCR prepare is unavailable.",
        )

    resolved_path = resolve_local_path(image_path)
    if not resolved_path or not os.path.isfile(resolved_path):
        raise HTTPException(status_code=404, detail="OCR 대상 이미지 파일을 찾지 못했습니다.")

    try:
        with Image.open(resolved_path) as original_image:
            width, height = original_image.size
            grayscale = original_image.convert("L")
            if ImageOps is not None:
                grayscale = ImageOps.autocontrast(grayscale)

            working = grayscale
            max_dimension = 1400
            if max(width, height) > max_dimension:
                if width >= height:
                    resized_width = max_dimension
                    resized_height = max(int(height * (max_dimension / width)), 1)
                else:
                    resized_height = max_dimension
                    resized_width = max(int(width * (max_dimension / height)), 1)
                working = grayscale.resize((resized_width, resized_height))

            working_width, working_height = working.size
            scale_x = width / working_width if working_width else 1
            scale_y = height / working_height if working_height else 1
            pixels = working.load()

            histogram = working.histogram()
            total_pixels = max(working_width * working_height, 1)
            mean_value = sum(level * count for level, count in enumerate(histogram)) / total_pixels
            threshold = max(90, min(190, int(mean_value * 0.82)))

            min_dark_per_row = max(6, working_width // 85)
            max_row_gap = max(4, working_height // 220)
            row_spans: list[tuple[int, int]] = []
            active_start: int | None = None
            quiet_rows = 0

            for y in range(working_height):
                dark_count = 0
                for x in range(working_width):
                    if pixels[x, y] < threshold:
                        dark_count += 1

                if dark_count >= min_dark_per_row:
                    if active_start is None:
                        active_start = y
                    quiet_rows = 0
                elif active_start is not None:
                    quiet_rows += 1
                    if quiet_rows > max_row_gap:
                        end_y = y - quiet_rows
                        if end_y - active_start + 1 >= max(12, working_height // 90):
                            row_spans.append((active_start, end_y))
                        active_start = None
                        quiet_rows = 0

            if active_start is not None:
                end_y = working_height - 1
                if end_y - active_start + 1 >= max(12, working_height // 90):
                    row_spans.append((active_start, end_y))

            detected_boxes: list[tuple[int, int, int, int]] = []
            min_span_width = max(18, working_width // 45)
            min_span_height = max(18, working_height // 70)
            max_col_gap = max(4, working_width // 220)

            for start_y, end_y in row_spans:
                span_height = end_y - start_y + 1
                if span_height < min_span_height:
                    continue

                min_dark_per_col = max(4, span_height // 8)
                active_col_start: int | None = None
                quiet_cols = 0

                for x in range(working_width):
                    dark_count = 0
                    for y in range(start_y, end_y + 1):
                        if pixels[x, y] < threshold:
                            dark_count += 1

                    if dark_count >= min_dark_per_col:
                        if active_col_start is None:
                            active_col_start = x
                        quiet_cols = 0
                    elif active_col_start is not None:
                        quiet_cols += 1
                        if quiet_cols > max_col_gap:
                            end_x = x - quiet_cols
                            if end_x - active_col_start + 1 >= min_span_width:
                                pad_x = max(8, working_width // 120)
                                pad_y = max(8, working_height // 150)
                                box_x1 = max(active_col_start - pad_x, 0)
                                box_y1 = max(start_y - pad_y, 0)
                                box_x2 = min(end_x + pad_x, working_width - 1)
                                box_y2 = min(end_y + pad_y, working_height - 1)
                                detected_boxes.append((box_x1, box_y1, box_x2, box_y2))
                            active_col_start = None
                            quiet_cols = 0

                if active_col_start is not None:
                    end_x = working_width - 1
                    if end_x - active_col_start + 1 >= min_span_width:
                        pad_x = max(8, working_width // 120)
                        pad_y = max(8, working_height // 150)
                        box_x1 = max(active_col_start - pad_x, 0)
                        box_y1 = max(start_y - pad_y, 0)
                        box_x2 = min(end_x + pad_x, working_width - 1)
                        box_y2 = min(end_y + pad_y, working_height - 1)
                        detected_boxes.append((box_x1, box_y1, box_x2, box_y2))

            merged_boxes = merge_detected_boxes(detected_boxes, padding=max(12, working_width // 90))

            blocks: list[dict[str, int | None]] = []
            for box_x1, box_y1, box_x2, box_y2 in sorted(
                merged_boxes,
                key=lambda item: (item[1], item[0]),
            ):
                scaled_x = max(int(round(box_x1 * scale_x)), 0)
                scaled_y = max(int(round(box_y1 * scale_y)), 0)
                scaled_width = max(int(round((box_x2 - box_x1 + 1) * scale_x)), 1)
                scaled_height = max(int(round((box_y2 - box_y1 + 1) * scale_y)), 1)

                if scaled_width < 36 or scaled_height < 24:
                    continue
                if scaled_width >= width * 0.98 and scaled_height >= height * 0.98:
                    continue

                blocks.append(
                    {
                        "bbox_x": scaled_x,
                        "bbox_y": scaled_y,
                        "bbox_width": scaled_width,
                        "bbox_height": scaled_height,
                        "confidence": None,
                    }
                )

            return {
                "width": width,
                "height": height,
                "blocks": blocks,
            }
    except HTTPException:
        raise
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"OCR 이미지 분석 실패: {exc}") from exc


def analyze_manga_page_image(image_path: str) -> dict:
    if MANGA_TEXT_DETECTOR_BACKEND in {"comic-text-detector", "comic_text_detector", "comic"}:
        return analyze_manga_page_image_via_comic_text_detector(image_path)

    if MANGA_TEXT_DETECTOR_BACKEND == "easyocr":
        return analyze_manga_page_image_via_easyocr(image_path)

    if MANGA_TEXT_DETECTOR_BACKEND == "heuristic":
        heuristic_result = analyze_manga_page_image_via_heuristic(image_path)
        for block in heuristic_result.get("blocks") or []:
            if not block.get("detection_source"):
                block["detection_source"] = "heuristic"
        return heuristic_result

    raise HTTPException(
        status_code=400,
        detail=f"지원하지 않는 만화 텍스트 검출기입니다: {MANGA_TEXT_DETECTOR_BACKEND}",
    )


def get_manga_ocr_engine():
    global MANGA_OCR_ENGINE

    if MangaOcr is None:
        raise HTTPException(
            status_code=503,
            detail="manga-ocr is not installed. OCR run is unavailable.",
        )

    if MANGA_OCR_ENGINE is not None:
        return MANGA_OCR_ENGINE

    with MANGA_OCR_ENGINE_LOCK:
        if MANGA_OCR_ENGINE is None:
            try:
                MANGA_OCR_ENGINE = MangaOcr(force_cpu=MANGA_OCR_FORCE_CPU)
            except Exception as exc:
                raise HTTPException(
                    status_code=502,
                    detail=f"manga-ocr initialization failed: {exc}",
                ) from exc

    return MANGA_OCR_ENGINE


def release_manga_ocr_resources() -> bool:
    global MANGA_OCR_ENGINE
    global MANGA_OCR_DETECTOR
    global MANGA_COMIC_TEXT_DETECTOR

    released = False

    with MANGA_OCR_ENGINE_LOCK:
        if MANGA_OCR_ENGINE is not None:
            MANGA_OCR_ENGINE = None
            released = True

    with MANGA_OCR_DETECTOR_LOCK:
        if MANGA_OCR_DETECTOR is not None:
            MANGA_OCR_DETECTOR = None
            released = True

    with MANGA_COMIC_TEXT_DETECTOR_LOCK:
        if MANGA_COMIC_TEXT_DETECTOR is not None:
            MANGA_COMIC_TEXT_DETECTOR = None
            released = True

    if released:
        gc.collect()
        if torch is not None:
            try:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass

    return released


def release_ollama_model_resources() -> bool:
    if not OCR_RELEASE_OLLAMA_MODEL_BEFORE_RUN:
        return False

    try:
        completed = subprocess.run(
            ["ollama", "stop", OLLAMA_MODEL],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return False

    return completed.returncode == 0


def preprocess_manga_ocr_crop(image) -> "Image.Image":
    working = image.convert("L")
    if ImageOps is not None:
        working = ImageOps.autocontrast(working)

    width, height = working.size
    scale_ratio = 1.0
    if width < 180:
        scale_ratio = max(scale_ratio, 180 / max(width, 1))
    if height < 180:
        scale_ratio = max(scale_ratio, 180 / max(height, 1))
    scale_ratio = min(scale_ratio, 2.0)

    if scale_ratio > 1.01:
        working = working.resize(
            (
                max(int(round(width * scale_ratio)), 1),
                max(int(round(height * scale_ratio)), 1),
            )
        )

    return working.convert("RGB")


def run_manga_ocr_on_image(ocr_engine, image) -> str | None:
    recognized_text = clean_text(ocr_engine(preprocess_manga_ocr_crop(image)))
    return normalize_db_text(recognized_text)


def build_vertical_manga_ocr_slices(image) -> list["Image.Image"]:
    width, height = image.size
    if width < 160 or height < 420 or height < width * 2:
        return [image]

    split_count = 2 if width < 280 else 3
    slice_width = width / split_count
    overlap = max(20, int(slice_width * 0.18))
    slices: list["Image.Image"] = []

    for index in range(split_count):
        right = width - int(round(index * slice_width))
        left = max(0, width - int(round((index + 1) * slice_width)) - overlap)
        if index == split_count - 1:
            left = 0
        cropped = image.crop((left, 0, right, height))
        slices.append(cropped)

    return slices


def trim_manga_ocr_text_overlap(previous_text: str, current_text: str) -> str:
    max_overlap = min(len(previous_text), len(current_text), 18)
    for overlap_size in range(max_overlap, 2, -1):
        if previous_text[-overlap_size:] == current_text[:overlap_size]:
            return current_text[overlap_size:]
    return current_text


def run_manga_ocr_with_vertical_slices(ocr_engine, crop) -> str | None:
    slice_images = build_vertical_manga_ocr_slices(crop)
    if len(slice_images) <= 1:
        return run_manga_ocr_on_image(ocr_engine, crop)

    recognized_parts: list[str] = []
    for slice_image in slice_images:
        text = run_manga_ocr_on_image(ocr_engine, slice_image)
        if not text:
            continue
        if recognized_parts:
            text = trim_manga_ocr_text_overlap(recognized_parts[-1], text)
        if text:
            recognized_parts.append(text)

    merged_text = clean_text(" ".join(part for part in recognized_parts if part))
    return normalize_db_text(merged_text) if merged_text else None


def run_manga_ocr_on_block_image(
    page_image_path: str,
    bbox_x: int,
    bbox_y: int,
    bbox_width: int,
    bbox_height: int,
) -> str | None:
    if Image is None:
        raise HTTPException(
            status_code=503,
            detail="Pillow is not installed. OCR run is unavailable.",
        )

    resolved_path = resolve_local_path(page_image_path)
    if not resolved_path or not os.path.isfile(resolved_path):
        raise HTTPException(status_code=404, detail="OCR 대상 이미지 파일을 찾지 못했습니다.")

    try:
        with Image.open(resolved_path) as original_image:
            width, height = original_image.size
            pad_x = max(10, int(bbox_width * 0.08))
            pad_y = max(10, int(bbox_height * 0.08))
            left = max(int(bbox_x) - pad_x, 0)
            top = max(int(bbox_y) - pad_y, 0)
            right = min(int(bbox_x + bbox_width) + pad_x, width)
            bottom = min(int(bbox_y + bbox_height) + pad_y, height)

            crop = original_image.crop((left, top, right, bottom)).convert("RGB")
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"OCR 이미지 열기 실패: {exc}") from exc

    try:
        ocr_engine = get_manga_ocr_engine()
        recognized_text = run_manga_ocr_with_vertical_slices(ocr_engine, crop)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OCR 판독 실패: {exc}") from exc

    return normalize_db_text(recognized_text)


def normalize_manga_ocr_lane(lane: int | None) -> int:
    try:
        normalized_lane = int(lane or 1)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="OCR lane 번호가 올바르지 않습니다.") from exc

    if normalized_lane < 1 or normalized_lane > MANGA_OCR_LANE_COUNT:
        raise HTTPException(
            status_code=400,
            detail=f"OCR lane 번호는 1부터 {MANGA_OCR_LANE_COUNT} 사이여야 합니다.",
        )

    return normalized_lane


def get_manga_ocr_lane_multiprocessing_context():
    start_method = (
        MANGA_OCR_LANE_START_METHOD
        if MANGA_OCR_LANE_START_METHOD in {"spawn", "fork", "forkserver"}
        else "spawn"
    )
    try:
        return multiprocessing.get_context(start_method)
    except ValueError:
        return multiprocessing.get_context("spawn")


def cancel_manga_ocr_lane_idle_shutdown(lane: int) -> None:
    normalized_lane = normalize_manga_ocr_lane(lane)

    with MANGA_OCR_LANE_EXECUTORS_LOCK:
        timer = MANGA_OCR_LANE_IDLE_TIMERS.pop(normalized_lane, None)

    if timer is not None:
        timer.cancel()


def schedule_manga_ocr_lane_idle_shutdown(lane: int) -> None:
    normalized_lane = normalize_manga_ocr_lane(lane)

    cancel_manga_ocr_lane_idle_shutdown(normalized_lane)
    if MANGA_OCR_LANE_IDLE_SHUTDOWN_SECONDS <= 0:
        return

    timer = Timer(
        MANGA_OCR_LANE_IDLE_SHUTDOWN_SECONDS,
        shutdown_manga_ocr_lane_executor,
        args=(normalized_lane,),
    )
    timer.daemon = True

    with MANGA_OCR_LANE_EXECUTORS_LOCK:
        MANGA_OCR_LANE_IDLE_TIMERS[normalized_lane] = timer

    timer.start()


def get_manga_ocr_lane_executor(lane: int) -> ProcessPoolExecutor:
    normalized_lane = normalize_manga_ocr_lane(lane)
    cancel_manga_ocr_lane_idle_shutdown(normalized_lane)

    with MANGA_OCR_LANE_EXECUTORS_LOCK:
        executor = MANGA_OCR_LANE_EXECUTORS.get(normalized_lane)
        if executor is None:
            executor = ProcessPoolExecutor(
                max_workers=1,
                mp_context=get_manga_ocr_lane_multiprocessing_context(),
            )
            MANGA_OCR_LANE_EXECUTORS[normalized_lane] = executor

    return executor


def shutdown_manga_ocr_lane_executor(lane: int) -> bool:
    normalized_lane = normalize_manga_ocr_lane(lane)
    conflict_detail = f"OCR {normalized_lane}번 lane이 이미 다른 작업을 처리 중입니다."

    cancel_manga_ocr_lane_idle_shutdown(normalized_lane)

    try:
        with acquire_manga_ocr_named_lock(f"lane-{normalized_lane}", conflict_detail):
            with MANGA_OCR_LANE_EXECUTORS_LOCK:
                executor = MANGA_OCR_LANE_EXECUTORS.pop(normalized_lane, None)

            if executor is None:
                return False

            executor.shutdown(wait=True, cancel_futures=False)
    except HTTPException:
        return False

    gc.collect()
    if torch is not None:
        try:
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    return True


def force_shutdown_manga_ocr_lane_executor(lane: int) -> bool:
    normalized_lane = normalize_manga_ocr_lane(lane)
    cancel_manga_ocr_lane_idle_shutdown(normalized_lane)

    with MANGA_OCR_LANE_EXECUTORS_LOCK:
        executor = MANGA_OCR_LANE_EXECUTORS.pop(normalized_lane, None)

    if executor is None:
        return False

    worker_processes = []
    raw_processes = getattr(executor, "_processes", None)
    if isinstance(raw_processes, dict):
        worker_processes = [process for process in raw_processes.values() if process is not None]

    try:
        executor.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass

    for process in worker_processes:
        try:
            if process.is_alive():
                process.terminate()
        except Exception:
            pass

    deadline = time.monotonic() + 5.0
    for process in worker_processes:
        try:
            remaining = max(0.0, deadline - time.monotonic())
            process.join(timeout=remaining)
        except Exception:
            pass

        try:
            if process.is_alive():
                process.kill()
        except Exception:
            pass

        try:
            process.join(timeout=1.0)
        except Exception:
            pass

    gc.collect()
    if torch is not None:
        try:
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    return True


def release_idle_manga_ocr_lane_workers() -> bool:
    released = False

    for lane in range(1, MANGA_OCR_LANE_COUNT + 1):
        if shutdown_manga_ocr_lane_executor(lane):
            released = True

    return released


@contextmanager
def acquire_manga_ocr_named_lock(lock_name: str, conflict_detail: str):
    os.makedirs(MANGA_OCR_LANE_LOCK_DIR, exist_ok=True)
    lock_path = os.path.join(MANGA_OCR_LANE_LOCK_DIR, f"{lock_name}.lock")

    try:
        with open(lock_path, "a+", encoding="utf-8") as lock_file:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise HTTPException(status_code=409, detail=conflict_detail) from exc

            try:
                lock_file.seek(0)
                lock_file.truncate()
                lock_file.write(str(os.getpid()))
                lock_file.flush()
                yield
            finally:
                try:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
    except HTTPException:
        raise
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"OCR 락 파일 처리 실패: {exc}") from exc


def run_manga_ocr_lane_job(stage: str, manga_id: str, episode_id: int, lane: int) -> dict:
    normalized_lane = normalize_manga_ocr_lane(lane)

    try:
        try:
            if stage == "prepare":
                payload = prepare_library_manga_episode_ocr(manga_id, episode_id)
            elif stage == "run":
                payload = run_library_manga_episode_ocr(manga_id, episode_id)
            else:
                raise HTTPException(status_code=400, detail="지원하지 않는 OCR 작업 단계입니다.")
        except HTTPException as exc:
            return {
                "ok": False,
                "status_code": int(exc.status_code),
                "detail": str(exc.detail),
                "lane": normalized_lane,
            }
        except Exception as exc:
            return {
                "ok": False,
                "status_code": 502,
                "detail": f"OCR lane {normalized_lane} worker failed: {exc}",
                "lane": normalized_lane,
            }

        if isinstance(payload, dict):
            payload = dict(payload)
            payload["lane"] = normalized_lane

        return {
            "ok": True,
            "payload": payload,
            "lane": normalized_lane,
        }
    finally:
        release_manga_ocr_resources()


def run_library_manga_episode_ocr_in_lane(
    stage: str,
    manga_id: str,
    episode_id: int,
    lane: int | None = None,
    cancel_event: Event | None = None,
) -> dict:
    normalized_lane = normalize_manga_ocr_lane(lane)
    lane_conflict_detail = f"OCR {normalized_lane}번 lane이 이미 다른 작업을 처리 중입니다."
    episode_conflict_detail = "이 회차의 OCR 작업이 이미 다른 lane에서 실행 중입니다."

    try:
        with acquire_manga_ocr_named_lock(f"lane-{normalized_lane}", lane_conflict_detail):
            with acquire_manga_ocr_named_lock(f"episode-{episode_id}", episode_conflict_detail):
                executor = get_manga_ocr_lane_executor(normalized_lane)
                future = executor.submit(
                    run_manga_ocr_lane_job,
                    stage,
                    manga_id,
                    episode_id,
                    normalized_lane,
                )

                while True:
                    try:
                        result = future.result(timeout=1.0)
                        break
                    except FutureTimeoutError:
                        if cancel_event is not None and cancel_event.is_set():
                            future.cancel()
                            force_shutdown_manga_ocr_lane_executor(normalized_lane)
                            raise HTTPException(status_code=499, detail="사용자 중지 요청")
                    except Exception as exc:
                        raise HTTPException(
                            status_code=502,
                            detail=f"OCR {normalized_lane}번 lane 실행 중 오류가 발생했습니다: {exc}",
                        ) from exc
    finally:
        schedule_manga_ocr_lane_idle_shutdown(normalized_lane)

    if not isinstance(result, dict):
        raise HTTPException(status_code=502, detail="OCR lane 응답 형식이 올바르지 않습니다.")

    if not result.get("ok"):
        raise HTTPException(
            status_code=int(result.get("status_code") or 502),
            detail=str(result.get("detail") or f"OCR {normalized_lane}번 lane 실행 실패"),
        )

    payload = result.get("payload")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="OCR lane 결과를 해석하지 못했습니다.")

    payload["lane"] = normalized_lane
    return payload


def get_manga_ocr_lane_worker_metadata(lane: int) -> dict:
    normalized_lane = normalize_manga_ocr_lane(lane)
    return {
        "lane": normalized_lane,
        "pid": os.getpid(),
        "start_method": get_manga_ocr_lane_multiprocessing_context().get_start_method(),
    }


def strip_html_to_text(text: str | None) -> str | None:
    if not text:
        return None

    normalized = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    normalized = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", normalized)
    normalized = clean_text(unescape(normalized))
    return normalized or None


def extract_json_payload(text: str):
    text = text.strip()
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if match:
        text = match.group(1)

    return json.loads(text, strict=False)


def make_manga_ocr_translation_progress_key(manga_id: str, episode_id: int) -> str:
    return f"{manga_id}:{episode_id}"


def set_manga_ocr_translation_progress(manga_id: str, episode_id: int, **fields) -> dict:
    key = make_manga_ocr_translation_progress_key(manga_id, episode_id)
    with manga_ocr_translation_progress_lock:
        current = dict(
            manga_ocr_translation_progress.get(key)
            or {
                "manga_id": manga_id,
                "episode_id": int(episode_id),
                "episode_no": None,
                "state": "idle",
                "total_blocks": 0,
                "completed_blocks": 0,
                "passthrough_block_count": 0,
                "current_chunk_index": 0,
                "total_chunks": 0,
                "current_chunk_block_count": 0,
                "retry_count": 0,
                "last_retry_message": None,
                "last_error": None,
                "updated_at": None,
            }
        )
        current.update(fields)
        current["manga_id"] = manga_id
        current["episode_id"] = int(episode_id)
        current["updated_at"] = datetime.now().isoformat(timespec="seconds")
        manga_ocr_translation_progress[key] = current
        return dict(current)


def get_manga_ocr_translation_progress(manga_id: str, episode_id: int) -> dict:
    key = make_manga_ocr_translation_progress_key(manga_id, episode_id)
    with manga_ocr_translation_progress_lock:
        stored = manga_ocr_translation_progress.get(key)
        if stored:
            return dict(stored)

    return {
        "manga_id": manga_id,
        "episode_id": int(episode_id),
        "episode_no": None,
        "state": "idle",
        "total_blocks": 0,
        "completed_blocks": 0,
        "passthrough_block_count": 0,
        "current_chunk_index": 0,
        "total_chunks": 0,
        "current_chunk_block_count": 0,
        "retry_count": 0,
        "last_retry_message": None,
        "last_error": None,
        "updated_at": None,
    }


def dedupe_keep_order(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        cleaned = clean_text(item)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        result.append(cleaned)
    return result


def contains_japanese_text(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]", text))


def contains_korean_text(text: str) -> bool:
    return bool(re.search(r"[가-힣]", text))


def normalize_japanese_title_candidate(text: str) -> str:
    cleaned = clean_text(text)
    cleaned = re.sub(r"^(TVアニメ|アニメ|漫画|コミック|公式サイト)[『「]?", "", cleaned)
    cleaned = re.sub(r"[』」].*$", "", cleaned)
    cleaned = re.sub(r"\s*\(.*?\)$", "", cleaned)
    cleaned = re.sub(r"\s*公式.*$", "", cleaned)
    return clean_text(cleaned)


def extract_japanese_title_candidates_from_raw_hits(raw_hits: list[RawHit] | None) -> list[str]:
    if not raw_hits:
        return []

    extracted: list[str] = []
    quoted_patterns = [
        r"[『「]([^』」]{4,120})[』」]",
        r"TVアニメ[『「]?([^』」\n]{4,120})",
    ]

    for hit in raw_hits:
        for source_text in (hit.title, hit.snippet):
            if not source_text or not contains_japanese_text(source_text):
                continue

            for pattern in quoted_patterns:
                for match in re.findall(pattern, source_text):
                    normalized = normalize_japanese_title_candidate(match)
                    if contains_japanese_text(normalized) and len(normalized) >= 4:
                        extracted.append(normalized)

            normalized_source = normalize_japanese_title_candidate(source_text)
            if (
                contains_japanese_text(normalized_source)
                and 6 <= len(normalized_source) <= 80
                and not any(token in normalized_source for token in ("公式", "アニメ", "放送", "レビュー", "ラフテル"))
            ):
                extracted.append(normalized_source)

    return dedupe_keep_order(extracted)


def extract_japanese_keywords_from_evidence(evidence_candidates: list[str]) -> list[str]:
    extracted: list[str] = []

    for candidate in evidence_candidates:
        cleaned_candidate = clean_text(candidate)
        if contains_japanese_text(cleaned_candidate):
            extracted.append(cleaned_candidate)

        for match in re.findall(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fffA-Za-zー・]{2,24}", candidate):
            cleaned = clean_text(match)
            if not cleaned or not contains_japanese_text(cleaned):
                continue
            if cleaned in JP_GENERIC_KEYWORD_BLOCKLIST:
                continue
            extracted.append(cleaned)

    return dedupe_keep_order(extracted)


def filter_generated_title_candidates(
    normalized_ko: str,
    candidates: list[str],
    *,
    has_evidence_candidates: bool,
) -> list[str]:
    hinted_story_title = any(token in normalized_ko for token in KO_STORY_TITLE_HINTS)
    filtered: list[str] = []

    for item in candidates:
        cleaned = normalize_japanese_title_candidate(str(item))
        if not cleaned or not contains_japanese_text(cleaned):
            continue
        if (
            not hinted_story_title
            and not has_evidence_candidates
            and cleaned.endswith(JP_INVENTED_TITLE_SUFFIX_BLOCKLIST)
        ):
            continue
        if (
            not has_evidence_candidates
            and len(normalized_ko) <= 6
            and len(cleaned) >= 10
        ):
            continue
        filtered.append(cleaned)

    return dedupe_keep_order(filtered)


def normalize_romaji_search_text(text: str) -> str:
    normalized = clean_text(text).lower()
    normalized = normalized.replace("’", "'").replace("`", "'")
    normalized = re.sub(r"[^a-z0-9\s\-']", " ", normalized)
    normalized = re.sub(r"[-_]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def englishize_romaji_tokens(romaji: str) -> str | None:
    tokens = normalize_romaji_search_text(romaji).split()
    if not tokens:
        return None

    replaced = [ROMAJI_ENGLISH_TOKEN_MAP.get(token, token) for token in tokens]
    englishized = normalize_romaji_search_text(" ".join(replaced))
    if not englishized or englishized == normalize_romaji_search_text(romaji):
        return None
    return englishized


def score_romaji_search_phrase(phrase: str) -> tuple[int, int, int, str]:
    tokens = normalize_romaji_search_text(phrase).split()
    if not tokens:
        return (-999, 0, 0, phrase)

    token_count = len(tokens)
    particle_count = sum(1 for token in tokens if token in ROMAJI_SEARCH_PARTICLES)
    priority_count = sum(1 for token in tokens if token in ROMAJI_SEARCH_PRIORITY_TOKENS)
    generic_count = sum(1 for token in tokens if token in ROMAJI_SEARCH_GENERIC_TOKENS)
    english_mix_count = sum(1 for token in tokens if token in ROMAJI_ENGLISH_TOKEN_MAP.values())

    score = 0
    if token_count == 3:
        score += 46
    elif token_count == 2:
        score += 48
    elif token_count == 4:
        score += 26
    elif token_count == 5:
        score += 10
    else:
        score += max(0, 10 - token_count)

    score += priority_count * 9
    score += english_mix_count * 6
    score -= particle_count * 4
    score -= generic_count * 6

    if "hazure" in tokens and "waku" in tokens:
        score += 14
    if "joutai" in tokens and "ijou" in tokens:
        score += 14
    if token_count == 2 and tokens == ["hazure", "waku"]:
        score += 24
    if token_count == 3 and tokens == ["joutai", "ijou", "skill"]:
        score += 18
    if any(token in {"skill", "sukiru"} for token in tokens) and token_count <= 4:
        score += 8

    if tokens[0] == "hazure":
        score += 16
    elif tokens[0] == "joutai":
        score += 14
    elif tokens[0] in {"waku", "ijou"}:
        score -= 10

    if tokens[0] in ROMAJI_SEARCH_PRIORITY_TOKENS:
        score += 6
    if tokens[-1] in {"skill", "sukiru", "ijou", "joutai", "party", "status"}:
        score += 4
    if token_count <= 4 and particle_count == 0:
        score += 8

    return (score, -token_count, -priority_count, phrase)


def build_short_romaji_phrase_variants(romaji: str) -> list[str]:
    tokens = normalize_romaji_search_text(romaji).split()
    if len(tokens) < 2:
        return []

    content_tokens = [token for token in tokens if token not in ROMAJI_SEARCH_PARTICLES]

    variants: list[str] = []

    for size in (4, 3, 2, 5):
        if len(tokens) >= size:
            variants.append(" ".join(tokens[:size]))

    for size in (4, 3, 2, 5):
        if len(content_tokens) >= size:
            variants.append(" ".join(content_tokens[:size]))

    for size in (3, 4, 2):
        if len(content_tokens) < size:
            continue
        for start in range(0, min(len(content_tokens) - size + 1, 4)):
            variants.append(" ".join(content_tokens[start : start + size]))

    deduped = dedupe_keep_order(variants)
    return [
        phrase
        for _, _, _, phrase in sorted(
            (score_romaji_search_phrase(phrase) for phrase in deduped),
            reverse=True,
        )
    ]


def build_romaji_search_variants(romaji: str, max_variants: int = 6) -> list[str]:
    base = normalize_romaji_search_text(romaji)
    if not base:
        return []

    englishized_base = englishize_romaji_tokens(base)
    seed_forms = dedupe_keep_order(
        [candidate for candidate in [englishized_base, base] if candidate]
    )

    token_level_transforms = [
        lambda text: re.sub(r"(?<![a-z])wo(?![a-z])", "o", text),
        lambda text: re.sub(r"(?<![a-z])o(?![a-z])", "wo", text),
    ]
    word_level_transforms = [
        lambda text: text.replace("shi", "si"),
        lambda text: text.replace("chi", "ti"),
        lambda text: text.replace("tsu", "tu"),
        lambda text: text.replace("fu", "hu"),
        lambda text: text.replace("sha", "sya"),
        lambda text: text.replace("shu", "syu"),
        lambda text: text.replace("sho", "syo"),
        lambda text: text.replace("cha", "tya"),
        lambda text: text.replace("chu", "tyu"),
        lambda text: text.replace("cho", "tyo"),
        lambda text: text.replace("ja", "jya"),
        lambda text: text.replace("ju", "jyu"),
        lambda text: text.replace("jo", "jyo"),
        lambda text: text.replace("ji", "zi"),
        lambda text: text.replace("aa", "a"),
        lambda text: text.replace("ii", "i"),
        lambda text: text.replace("uu", "u"),
        lambda text: text.replace("ee", "e"),
        lambda text: text.replace("oo", "o"),
        lambda text: text.replace("ou", "o"),
        lambda text: text.replace("ei", "e"),
        lambda text: text.replace("nn", "n"),
        lambda text: text.replace("'", ""),
    ]

    queue = list(seed_forms)
    seen = set()
    expanded: list[str] = []

    while queue and len(expanded) < 24:
        current = normalize_romaji_search_text(queue.pop(0))
        if not current or current in seen:
            continue

        seen.add(current)
        expanded.append(current)

        for transform in token_level_transforms + word_level_transforms:
            transformed = normalize_romaji_search_text(transform(current))
            if transformed and transformed not in seen:
                queue.append(transformed)

    rendered: list[str] = []
    for seed in seed_forms:
        rendered.extend(build_short_romaji_phrase_variants(seed))
    rendered.extend(seed_forms)
    for item in expanded:
        if item not in seed_forms:
            rendered.append(item)
        if " " in item:
            rendered.append(item.replace(" ", "-"))

    return dedupe_keep_order(rendered)[:max_variants]


def romanize_japanese_candidates_to_romaji_via_llm(candidates: list[str]) -> list[str]:
    cleaned_candidates = [
        item for item in dedupe_keep_order(candidates) if contains_japanese_text(item)
    ]
    if not cleaned_candidates:
        return []

    prompt_lines = "\n".join(f"- {item}" for item in cleaned_candidates[:8])
    prompt = f"""
당신의 역할은 일본어 제목/검색어를 로마자 표기로 바꾸는 변환기입니다.

규칙:
- 입력된 일본어 문자열만 로마자로 바꾸세요.
- 설명, 주석, 번호, 불릿 없이 결과만 JSON으로 출력하세요.
- 일본어 문자열 하나당 대응하는 로마자 문자열 하나만 출력하세요.
- 영어 번역 금지
- 가능한 한 웹검색에 쓰기 쉬운 공백 구분 로마자로 출력하세요.
- 장음은 aa, ii, uu, ei, ou 같이 자연스럽게 표기해도 됩니다.
- 반드시 JSON만 출력하세요.

형식:
{{
  "items": [
    {{"source": "日本語", "romaji": "nihongo"}}
  ]
}}

입력:
{prompt_lines}
""".strip()

    try:
        response_text = request_ollama_response_text(prompt, timeout=30)
        parsed = extract_json_payload(response_text)
    except (HTTPException, ValueError):
        return []

    items = parsed.get("items", [])
    if not isinstance(items, list):
        return []

    romanized_items: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        romaji = clean_text(str(item.get("romaji", "")))
        if not romaji or contains_japanese_text(romaji):
            continue
        romanized_items.extend(build_romaji_search_variants(romaji, max_variants=6))

    return dedupe_keep_order(romanized_items)


def romanize_japanese_candidates_to_romaji(candidates: list[str]) -> list[str]:
    cleaned_candidates = [
        item for item in dedupe_keep_order(candidates) if contains_japanese_text(item)
    ]
    if not cleaned_candidates:
        return []

    if PYKAKASI_CONVERTER:
        per_source_variants: list[list[str]] = []
        for item in cleaned_candidates:
            try:
                converted = PYKAKASI_CONVERTER.convert(item)
            except Exception:
                continue

            base_romaji = normalize_romaji_search_text(
                " ".join(
                    clean_text(
                        str(
                            part.get("hepburn")
                            or part.get("passport")
                            or part.get("kunrei")
                            or ""
                        )
                    )
                    for part in converted
                    if isinstance(part, dict)
                )
            )
            if not base_romaji:
                continue
            variants = build_romaji_search_variants(base_romaji, max_variants=12)
            if variants:
                per_source_variants.append(variants)

        if per_source_variants:
            romanized_items: list[str] = []
            max_len = max(len(variants) for variants in per_source_variants)
            for index in range(max_len):
                for variants in per_source_variants:
                    if index < len(variants):
                        romanized_items.append(variants[index])
            return dedupe_keep_order(romanized_items)

    return romanize_japanese_candidates_to_romaji_via_llm(cleaned_candidates)


def normalize_ncode(ncode: str) -> str:
    normalized = clean_text(ncode).upper()
    if not NCODE_RE.fullmatch(normalized):
        raise HTTPException(status_code=400, detail="invalid ncode")
    return normalized


def get_mariadb_connection(database: str | None = MARIADB_DATABASE):
    connect_args = {
        "host": MARIADB_HOST,
        "port": MARIADB_PORT,
        "user": MARIADB_USER,
        "password": MARIADB_PASSWORD,
        "charset": "utf8mb4",
        "autocommit": True,
        "cursorclass": pymysql.cursors.DictCursor,
    }
    if database:
        connect_args["database"] = database

    return pymysql.connect(**connect_args)


def ensure_database_exists():
    with get_mariadb_connection(None) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{MARIADB_DATABASE}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )


def init_mariadb_schema():
    try:
        ensure_database_exists()
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS novel_info (
                        ncode VARCHAR(10) NOT NULL PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        translated_title_ko VARCHAR(255) NULL,
                        writer VARCHAR(255) NOT NULL DEFAULT '',
                        writer_ko VARCHAR(255) NULL,
                        story MEDIUMTEXT NOT NULL,
                        story_ko MEDIUMTEXT NULL,
                        keyword_text TEXT NOT NULL,
                        genre INT NULL,
                        biggenre INT NULL,
                        total_episode_count INT NULL,
                        general_firstup DATETIME NULL,
                        general_lastup DATETIME NULL,
                        global_point INT NULL,
                        fav_novel_cnt INT NULL,
                        source_title_input VARCHAR(255) NULL,
                        corrected_query VARCHAR(255) NULL,
                        selected_candidate VARCHAR(255) NULL,
                        selected_jp_candidate VARCHAR(255) NULL,
                        selected_jp_candidate_kind VARCHAR(20) NULL,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS novel_content (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        ncode VARCHAR(10) NOT NULL,
                        episode_no INT NOT NULL,
                        episode_title VARCHAR(255) NOT NULL DEFAULT '',
                        episode_title_ko VARCHAR(255) NULL,
                        episode_url VARCHAR(255) NULL,
                        body LONGTEXT NOT NULL,
                        body_translated LONGTEXT NULL,
                        downloaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_novel_content_ncode_episode (ncode, episode_no),
                        CONSTRAINT fk_novel_content_ncode
                            FOREIGN KEY (ncode) REFERENCES novel_info(ncode)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE novel_info
                    ADD COLUMN IF NOT EXISTS translated_title_ko VARCHAR(255) NULL AFTER title
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE novel_info
                    ADD COLUMN IF NOT EXISTS writer_ko VARCHAR(255) NULL AFTER writer
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE novel_info
                    ADD COLUMN IF NOT EXISTS story_ko MEDIUMTEXT NULL AFTER story
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE novel_content
                    ADD COLUMN IF NOT EXISTS episode_title_ko VARCHAR(255) NULL AFTER episode_title
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE novel_content
                    ADD COLUMN IF NOT EXISTS episode_url VARCHAR(255) NULL AFTER episode_title_ko
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE novel_content
                    ADD COLUMN IF NOT EXISTS body_translated LONGTEXT NULL AFTER body
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS translation_terms (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        scope_ncode VARCHAR(10) NOT NULL,
                        source_jp VARCHAR(255) NOT NULL,
                        target_ko VARCHAR(255) NOT NULL,
                        notes VARCHAR(255) NULL,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_translation_terms_scope_source (scope_ncode, source_jp)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS translation_jobs (
                        ncode VARCHAR(10) NOT NULL PRIMARY KEY,
                        status VARCHAR(32) NOT NULL,
                        requested_episode_count INT NULL,
                        planned_episode_count INT NOT NULL DEFAULT 0,
                        translated_episode_count INT NOT NULL DEFAULT 0,
                        failed_episode_count INT NOT NULL DEFAULT 0,
                        current_episode_no INT NULL,
                        last_completed_episode_no INT NULL,
                        last_error TEXT NULL,
                        stopped_reason TEXT NULL,
                        started_at DATETIME NULL,
                        finished_at DATETIME NULL,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        CONSTRAINT fk_translation_jobs_ncode
                            FOREIGN KEY (ncode) REFERENCES novel_info(ncode)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS jp_title_translation_cache (
                        title_jp VARCHAR(255) NOT NULL PRIMARY KEY,
                        title_ko VARCHAR(255) NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'pending',
                        last_error TEXT NULL,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS manga_info (
                        manga_id VARCHAR(32) NOT NULL PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        title_ko VARCHAR(255) NULL,
                        url VARCHAR(512) NOT NULL,
                        thumbnail VARCHAR(512) NULL,
                        summary TEXT NULL,
                        summary_ko TEXT NULL,
                        alternative_title TEXT NULL,
                        author VARCHAR(255) NULL,
                        artist VARCHAR(255) NULL,
                        genres VARCHAR(255) NULL,
                        status VARCHAR(64) NULL,
                        serialization VARCHAR(255) NULL,
                        provider VARCHAR(64) NOT NULL DEFAULT 'rawkuma',
                        source_title_input VARCHAR(255) NULL,
                        corrected_query VARCHAR(255) NULL,
                        selected_candidate VARCHAR(255) NULL,
                        selected_jp_candidate VARCHAR(255) NULL,
                        selected_jp_candidate_kind VARCHAR(32) NULL,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS anime_library (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        title VARCHAR(255) NOT NULL,
                        m3u8_url VARCHAR(1024) NOT NULL,
                        subtitle_url VARCHAR(1024) NULL,
                        original_url VARCHAR(1024) NOT NULL,
                        thumbnail VARCHAR(512) NULL,
                        is_watched TINYINT(1) NOT NULL DEFAULT 0,
                        reg_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_anime_library_original_url (original_url),
                        UNIQUE KEY uq_anime_library_m3u8_url (m3u8_url)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                ensure_anime_library_schema(cursor)
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS title_ko VARCHAR(255) NULL AFTER title
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS summary TEXT NULL AFTER thumbnail
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS summary_ko TEXT NULL AFTER summary
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS alternative_title TEXT NULL AFTER summary_ko
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS author VARCHAR(255) NULL AFTER alternative_title
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS artist VARCHAR(255) NULL AFTER author
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS genres VARCHAR(255) NULL AFTER artist
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS status VARCHAR(64) NULL AFTER genres
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS serialization VARCHAR(255) NULL AFTER status
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS source_title_input VARCHAR(255) NULL AFTER provider
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS corrected_query VARCHAR(255) NULL AFTER source_title_input
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS selected_candidate VARCHAR(255) NULL AFTER corrected_query
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS selected_jp_candidate VARCHAR(255) NULL AFTER selected_candidate
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_info
                    ADD COLUMN IF NOT EXISTS selected_jp_candidate_kind VARCHAR(32) NULL AFTER selected_jp_candidate
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS manga_ocr_jobs (
                        manga_id VARCHAR(32) NOT NULL,
                        stage VARCHAR(16) NOT NULL,
                        lane INT NOT NULL,
                        status VARCHAR(32) NOT NULL,
                        planned_episode_count INT NOT NULL DEFAULT 0,
                        completed_episode_count INT NOT NULL DEFAULT 0,
                        failed_episode_count INT NOT NULL DEFAULT 0,
                        current_episode_no INT NULL,
                        last_completed_episode_no INT NULL,
                        last_error TEXT NULL,
                        stopped_reason TEXT NULL,
                        started_at DATETIME NULL,
                        finished_at DATETIME NULL,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        PRIMARY KEY (manga_id, stage),
                        CONSTRAINT fk_manga_ocr_jobs_manga_id
                            FOREIGN KEY (manga_id) REFERENCES manga_info(manga_id)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS manga_episode (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        manga_id VARCHAR(32) NOT NULL,
                        episode_no INT NOT NULL,
                        episode_title VARCHAR(255) NOT NULL DEFAULT '',
                        episode_url VARCHAR(512) NOT NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'pending',
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_manga_episode_manga_episode_no (manga_id, episode_no),
                        UNIQUE KEY uq_manga_episode_url (episode_url),
                        CONSTRAINT fk_manga_episode_manga_id
                            FOREIGN KEY (manga_id) REFERENCES manga_info(manga_id)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS manga_image (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        episode_id BIGINT NOT NULL,
                        image_url VARCHAR(512) NOT NULL,
                        image_path VARCHAR(1024) NULL,
                        order_idx INT NOT NULL,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_manga_image_episode_order (episode_id, order_idx),
                        CONSTRAINT fk_manga_image_episode_id
                            FOREIGN KEY (episode_id) REFERENCES manga_episode(id)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    ALTER TABLE manga_image
                    ADD COLUMN IF NOT EXISTS image_path VARCHAR(1024) NULL AFTER image_url
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS manga_ocr_page (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        episode_id BIGINT NOT NULL,
                        manga_id VARCHAR(32) NOT NULL,
                        page_no INT NOT NULL,
                        image_url VARCHAR(512) NULL,
                        image_path VARCHAR(1024) NOT NULL,
                        width INT NULL,
                        height INT NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'ready',
                        last_error TEXT NULL,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_manga_ocr_page_episode_page (episode_id, page_no),
                        CONSTRAINT fk_manga_ocr_page_episode_id
                            FOREIGN KEY (episode_id) REFERENCES manga_episode(id)
                            ON DELETE CASCADE,
                        CONSTRAINT fk_manga_ocr_page_manga_id
                            FOREIGN KEY (manga_id) REFERENCES manga_info(manga_id)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS manga_ocr_block (
                        id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                        page_id BIGINT NOT NULL,
                        block_no INT NOT NULL,
                        bbox_x INT NOT NULL,
                        bbox_y INT NOT NULL,
                        bbox_width INT NOT NULL,
                        bbox_height INT NOT NULL,
                        text_original MEDIUMTEXT NULL,
                        text_translated MEDIUMTEXT NULL,
                        confidence DOUBLE NULL,
                        detection_source VARCHAR(32) NOT NULL DEFAULT 'heuristic',
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        UNIQUE KEY uq_manga_ocr_block_page_block (page_id, block_no),
                        CONSTRAINT fk_manga_ocr_block_page_id
                            FOREIGN KEY (page_id) REFERENCES manga_ocr_page(id)
                            ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
    except pymysql.MySQLError as exc:
        raise RuntimeError(f"failed to initialize MariaDB schema: {exc}") from exc


def acquire_backend_primary_instance_lock() -> bool:
    global BACKEND_PRIMARY_INSTANCE_LOCK_FILE
    global BACKEND_PRIMARY_INSTANCE_ACTIVE

    if BACKEND_PRIMARY_INSTANCE_LOCK_FILE is not None:
        return BACKEND_PRIMARY_INSTANCE_ACTIVE

    os.makedirs(BACKEND_RUNTIME_LOCK_DIR, exist_ok=True)

    try:
        lock_file = open(BACKEND_PRIMARY_INSTANCE_LOCK_PATH, "a+", encoding="utf-8")
    except OSError:
        BACKEND_PRIMARY_INSTANCE_ACTIVE = False
        return False

    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock_file.close()
        BACKEND_PRIMARY_INSTANCE_ACTIVE = False
        return False

    try:
        lock_file.seek(0)
        lock_file.truncate()
        lock_file.write(str(os.getpid()))
        lock_file.flush()
    except OSError:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        lock_file.close()
        BACKEND_PRIMARY_INSTANCE_ACTIVE = False
        return False

    BACKEND_PRIMARY_INSTANCE_LOCK_FILE = lock_file
    BACKEND_PRIMARY_INSTANCE_ACTIVE = True
    return True


@app.on_event("startup")
def startup_event():
    init_mariadb_schema()
    os.makedirs(MANGA_IMAGE_STORAGE_DIR, exist_ok=True)
    os.makedirs(MANGA_RENDERED_STORAGE_DIR, exist_ok=True)
    os.makedirs(ANIME_THUMBNAIL_STORAGE_DIR, exist_ok=True)
    if acquire_backend_primary_instance_lock():
        reconcile_translation_jobs_on_startup()
        reconcile_manga_ocr_jobs_on_startup()
        maybe_start_cached_jp_title_translation_worker()
    else:
        print(
            f"[startup] secondary backend instance detected; "
            f"skip job reconciliation (pid={os.getpid()})",
            file=sys.stderr,
        )


def normalize_db_text(value: str | None) -> str | None:
    if value is None:
        return None

    cleaned = clean_text(value)
    return cleaned or None


def format_db_datetime(value) -> str | None:
    if value is None:
        return None
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_refresh_timestamp(value: datetime | None = None) -> str:
    target = value or datetime.now()
    return target.strftime("%Y-%m-%d %H:%M:%S")


def get_site_root_referer(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url
    return f"{parsed.scheme}://{parsed.netloc}/"


def build_rawkuma_headers(
    *,
    referer: str | None = None,
    ajax: bool = False,
    accept: str | None = None,
) -> dict[str, str]:
    headers = dict(RAWKUMA_BROWSER_HEADERS)
    if referer:
        headers["Referer"] = referer
    if accept:
        headers["Accept"] = accept
    if ajax:
        headers["HX-Request"] = "true"
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Accept"] = accept or "text/html, */*; q=0.01"
    return headers


def create_rawkuma_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(RAWKUMA_BROWSER_HEADERS)
    return session


def normalize_rawkuma_fetch_backend(value: str | None = None) -> str:
    normalized = clean_text(value or RAWKUMA_FETCH_BACKEND).lower()
    if normalized in {"requests", "selenium", "auto"}:
        return normalized
    return "auto"


def build_selenium_chrome_options(
    *,
    headless: bool | None = None,
    user_data_dir: str | None = None,
    profile_directory: str | None = None,
    debugger_address: str | None = None,
):
    if SeleniumChromeOptions is None:
        return None

    options = SeleniumChromeOptions()
    if debugger_address:
        options.add_experimental_option("debuggerAddress", debugger_address)
    if headless if headless is not None else SELENIUM_HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1440,3200")
    options.add_argument("--lang=ko-KR")
    options.add_argument(f"--user-agent={RAWKUMA_BROWSER_HEADERS['User-Agent']}")
    if user_data_dir:
        options.add_argument(f"--user-data-dir={user_data_dir}")
    if profile_directory:
        options.add_argument(f"--profile-directory={profile_directory}")
    if SELENIUM_CHROME_BINARY:
        options.binary_location = SELENIUM_CHROME_BINARY
    return options


def create_selenium_driver(
    *,
    headless: bool | None = None,
    user_data_dir: str | None = None,
    profile_directory: str | None = None,
    debugger_address: str | None = None,
):
    if webdriver is None:
        raise HTTPException(
            status_code=503,
            detail="selenium is not installed. Browser automation is unavailable.",
        )

    options = build_selenium_chrome_options(
        headless=headless,
        user_data_dir=user_data_dir,
        profile_directory=profile_directory,
        debugger_address=debugger_address,
    )
    if options is None:
        raise HTTPException(
            status_code=503,
            detail="selenium chrome options are unavailable.",
        )
    try:
        return webdriver.Chrome(options=options)
    except WebDriverException as exc:
        raise HTTPException(status_code=502, detail=f"selenium browser launch failed: {exc}") from exc


def is_rawkuma_html_blocked(page_html: str | None) -> bool:
    normalized = clean_text(page_html or "").lower()
    if not normalized:
        return True

    blocked_markers = (
        "just a moment",
        "checking your browser",
        "attention required",
        "cf-chl",
        "cloudflare",
        "captcha",
    )
    return any(marker in normalized for marker in blocked_markers)


def rawkuma_html_matches_expected(page_html: str, expected_selectors: list[str] | None = None) -> bool:
    if not expected_selectors:
        return True

    soup = BeautifulSoup(page_html, "html.parser")
    return any(soup.select_one(selector) is not None for selector in expected_selectors)


def fetch_html_with_selenium(
    url: str,
    *,
    expected_selectors: list[str] | None = None,
    timeout: int | float = 20,
) -> str:
    driver = None
    try:
        driver = create_selenium_driver()
        driver.set_page_load_timeout(max(timeout, SELENIUM_PAGELOAD_TIMEOUT_SECONDS))
        driver.get(url)

        deadline = time.monotonic() + max(SELENIUM_WAIT_TIMEOUT_SECONDS, 0.5)
        page_html = driver.page_source or ""
        while time.monotonic() < deadline:
            if page_html and not is_rawkuma_html_blocked(page_html):
                if rawkuma_html_matches_expected(page_html, expected_selectors):
                    return page_html
            time.sleep(0.4)
            page_html = driver.page_source or ""

        if not page_html:
            raise HTTPException(status_code=502, detail="selenium returned an empty page source")
        return page_html
    except HTTPException:
        raise
    except WebDriverException as exc:
        raise HTTPException(status_code=502, detail=f"selenium browser fetch failed: {exc}") from exc
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


def fetch_rawkuma_html(
    session: requests.Session,
    url: str,
    *,
    referer: str | None = None,
    timeout: int | float = 20,
    accept: str | None = None,
    expected_selectors: list[str] | None = None,
) -> tuple[str, requests.Response | None]:
    backend = normalize_rawkuma_fetch_backend()
    request_error: requests.RequestException | None = None
    request_response: requests.Response | None = None

    if backend in {"requests", "auto"}:
        try:
            request_response = rawkuma_get(
                session,
                url,
                referer=referer,
                timeout=timeout,
                accept=accept,
            )
            request_response.raise_for_status()
            page_html = request_response.text
            if (
                not is_rawkuma_html_blocked(page_html)
                and rawkuma_html_matches_expected(page_html, expected_selectors)
            ):
                return page_html, request_response
        except requests.RequestException as exc:
            request_error = exc
            request_response = None

        if backend == "requests":
            if request_error is not None:
                raise HTTPException(status_code=502, detail=f"rawkuma request failed: {request_error}") from request_error
            return page_html, request_response

    page_html = fetch_html_with_selenium(
        url,
        expected_selectors=expected_selectors,
        timeout=timeout,
    )
    return page_html, request_response


def is_deepseek_sign_in_page(driver) -> bool:
    current_url = clean_text(getattr(driver, "current_url", "") or "").lower()
    if "sign_in" in current_url or "login" in current_url:
        return True

    try:
        email_inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='text'], input[type='email']")
        password_inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='password']")
    except Exception:
        return False
    return bool(email_inputs and password_inputs)


def get_first_visible_deepseek_element(driver, selectors: list[str]):
    for selector in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
        except Exception:
            continue
        for element in elements:
            try:
                if element.is_displayed():
                    return element
            except Exception:
                continue
    return None


def click_visible_button_with_text(
    driver,
    labels: list[str],
    *,
    require: bool = False,
    description: str = "button",
) -> bool:
    normalized_labels = [clean_text(label).lower() for label in labels if clean_text(label)]
    if not normalized_labels:
        return False

    result = driver.execute_script(
        """
        const labels = arguments[0];
        const isVisible = (element) => {
          if (!element) return false;
          const style = window.getComputedStyle(element);
          if (!style || style.display === 'none' || style.visibility === 'hidden') return false;
          const rect = element.getBoundingClientRect();
          return rect.width > 0 && rect.height > 0;
        };
        const isActive = (element) => {
          const className = String(element.className || '').toLowerCase();
          const pressed = String(element.getAttribute('aria-pressed') || '').toLowerCase();
          const checked = String(element.getAttribute('aria-checked') || '').toLowerCase();
          return (
            pressed === 'true' ||
            checked === 'true' ||
            className.includes('active') ||
            className.includes('selected') ||
            className.includes('checked')
          );
        };
        const candidates = Array.from(
          document.querySelectorAll("button, [role='button'], [aria-pressed], [aria-checked]")
        );
        for (const element of candidates) {
          if (!isVisible(element)) continue;
          const text = String(element.innerText || element.textContent || '').trim().toLowerCase();
          if (!text) continue;
          if (!labels.some((label) => text.includes(label))) continue;
          if (isActive(element)) return 'already';
          element.click();
          return 'clicked';
        }
        return '';
        """,
        normalized_labels,
    )
    if result in {"clicked", "already"}:
        return True
    if require:
        joined = ", ".join(labels)
        raise HTTPException(
            status_code=502,
            detail=f"딥시크 웹에서 {description} ({joined}) 을 찾지 못했습니다.",
        )
    return False


def extract_deepseek_response_candidates(driver) -> list[str]:
    texts = driver.execute_script(
        """
        const isVisible = (element) => {
          if (!element) return false;
          const style = window.getComputedStyle(element);
          if (!style || style.display === 'none' || style.visibility === 'hidden') return false;
          const rect = element.getBoundingClientRect();
          return rect.width > 0 && rect.height > 0;
        };
        const selectors = [
          "[data-role='assistant']",
          "[data-testid*='assistant']",
          "[class*='assistant']",
          ".ds-markdown",
          "[class*='markdown']",
          "main article",
          "main section"
        ];
        const seen = new Set();
        const items = [];
        for (const selector of selectors) {
          for (const element of document.querySelectorAll(selector)) {
            if (seen.has(element) || !isVisible(element)) continue;
            if (element.closest('form, nav, header, footer, aside')) continue;
            seen.add(element);
            const text = String(element.innerText || element.textContent || '').trim();
            if (!text || text.length < 4) continue;
            items.push(text);
          }
        }
        return items.slice(-30);
        """
    )
    if not isinstance(texts, list):
        return []

    filtered: list[str] = []
    for item in texts:
        text = clean_text(str(item))
        if not text:
            continue
        if "You are a professional translator" in text and "Blocks:" in text:
            continue
        filtered.append(text)
    return filtered


def get_deepseek_blocked_page_reason(driver) -> str | None:
    try:
        title = clean_text(getattr(driver, "title", "") or "").lower()
        body_text = clean_text(driver.find_element(By.TAG_NAME, "body").text if driver else "").lower()
    except Exception:
        return None

    haystack = f"{title}\n{body_text}"
    if "403 error" in haystack and "request blocked" in haystack:
        return "cloudfront_403"
    if "the request could not be satisfied" in haystack and "request blocked" in haystack:
        return "cloudfront_403"
    return None


def wait_for_deepseek_chat_input(driver, *, timeout: float | None = None):
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 5.0)
    selectors = ["textarea", "div[contenteditable='true']"]
    while time.monotonic() < deadline:
        blocked_reason = get_deepseek_blocked_page_reason(driver)
        if blocked_reason == "cloudfront_403":
            raise HTTPException(
                status_code=503,
                detail=(
                    "딥시크 웹이 CloudFront 403으로 차단되었습니다. "
                    "새 딥시크 프로필은 보이는 크롬으로 먼저 한 번 열어서 로그인/워밍업이 필요합니다."
                ),
            )
        element = get_first_visible_deepseek_element(driver, selectors)
        if element is not None:
            return element
        time.sleep(0.4)
    raise HTTPException(status_code=504, detail="딥시크 웹 입력창을 찾지 못했습니다.")


def click_deepseek_initial_model(driver, model_type: str) -> bool:
    normalized = clean_text(model_type).lower()
    return bool(
        driver.execute_script(
            """
            const modelType = arguments[0];
            const target = document.querySelector(`[data-model-type="${modelType}"]`);
            if (!target) return false;
            target.click();
            return true;
            """,
            normalized,
        )
    )


def get_deepseek_chat_input_value(driver) -> str | None:
    value = driver.execute_script(
        """
        const textarea = document.querySelector('textarea');
        return textarea ? String(textarea.value || '') : null;
        """
    )
    return None if value is None else str(value)


def focus_deepseek_chat_input(driver, *, timeout: float | None = None):
    textarea = wait_for_deepseek_chat_input(driver, timeout=timeout)
    try:
        textarea.click()
        driver.execute_script("arguments[0].focus();", textarea)
        return textarea
    except StaleElementReferenceException:
        textarea = wait_for_deepseek_chat_input(driver, timeout=timeout)
        textarea.click()
        driver.execute_script("arguments[0].focus();", textarea)
        return textarea


def clear_deepseek_chat_input(driver) -> None:
    textarea = focus_deepseek_chat_input(driver, timeout=5)
    driver.execute_script(
        """
        const textarea = arguments[0];
        if (!textarea) return;
        textarea.focus();
        const descriptor = Object.getOwnPropertyDescriptor(
          window.HTMLTextAreaElement.prototype,
          'value'
        );
        if (descriptor && typeof descriptor.set === 'function') {
          descriptor.set.call(textarea, '');
        } else {
          textarea.value = '';
        }
        textarea.selectionStart = 0;
        textarea.selectionEnd = 0;
        textarea.dispatchEvent(new InputEvent('input', { bubbles: true, data: '', inputType: 'deleteContentBackward' }));
        textarea.dispatchEvent(new Event('change', { bubbles: true }));
        """,
        textarea,
    )
    time.sleep(0.15)

    if get_deepseek_chat_input_value(driver) == "":
        return

    textarea = focus_deepseek_chat_input(driver, timeout=5)
    textarea.send_keys(Keys.CONTROL, "a")
    textarea.send_keys(Keys.BACKSPACE)


def wait_for_deepseek_empty_input(driver, *, timeout: float | None = None) -> None:
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 5.0)
    while time.monotonic() < deadline:
        if get_deepseek_chat_input_value(driver) == "":
            return
        time.sleep(0.15)
    raise HTTPException(status_code=502, detail="딥시크 입력창이 비워지지 않았습니다.")


def is_deepseek_response_in_progress(driver) -> bool:
    try:
        return bool(
            driver.execute_script(
                """
                const isVisible = (element) => {
                  if (!element) return false;
                  const style = window.getComputedStyle(element);
                  if (!style || style.display === 'none' || style.visibility === 'hidden') return false;
                  const rect = element.getBoundingClientRect();
                  return rect.width > 0 && rect.height > 0;
                };
                const textMatches = ['stop', '중지', '정지', '취소', 'abort', 'cancel'];
                const buttons = Array.from(document.querySelectorAll("button, [role='button']"));
                for (const button of buttons) {
                  if (!isVisible(button)) continue;
                  const text = String(button.innerText || button.textContent || '').trim().toLowerCase();
                  const aria = String(button.getAttribute('aria-label') || '').trim().toLowerCase();
                  if (textMatches.some((item) => text.includes(item) || aria.includes(item))) {
                    return true;
                  }
                }
                return false;
                """
            )
        )
    except Exception:
        return False


def wait_for_deepseek_previous_response_complete(driver, *, timeout: float | None = None) -> None:
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 10.0)
    stable_since: float | None = None
    last_tail: str | None = None

    while time.monotonic() < deadline:
        wait_for_deepseek_chat_input(driver, timeout=5)
        if is_deepseek_response_in_progress(driver):
            stable_since = None
            time.sleep(0.5)
            continue

        candidates = extract_deepseek_response_candidates(driver)
        tail = candidates[-1] if candidates else ""
        if tail != last_tail:
            last_tail = tail
            stable_since = time.monotonic()
            time.sleep(0.4)
            continue
        if stable_since is None:
            stable_since = time.monotonic()
        elif time.monotonic() - stable_since >= DEEPSEEK_WEB_STABILITY_SECONDS:
            return
        time.sleep(0.4)

    raise HTTPException(status_code=504, detail="이전 딥시크 응답 완료 대기 시간이 초과되었습니다.")


def set_deepseek_chat_input_value(driver, text: str) -> None:
    focus_deepseek_chat_input(driver, timeout=5)
    driver.execute_script(
        """
        const textarea = document.querySelector('textarea');
        if (!textarea) return false;
        textarea.focus();
        const descriptor = Object.getOwnPropertyDescriptor(
          window.HTMLTextAreaElement.prototype,
          'value'
        );
        if (descriptor && typeof descriptor.set === 'function') {
          descriptor.set.call(textarea, arguments[0]);
        } else {
          textarea.value = arguments[0];
        }
        textarea.selectionStart = textarea.value.length;
        textarea.selectionEnd = textarea.value.length;
        textarea.dispatchEvent(new InputEvent('input', { bubbles: true, data: arguments[0], inputType: 'insertText' }));
        textarea.dispatchEvent(new Event('change', { bubbles: true }));
        textarea.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: 'Process' }));
        return true;
        """,
        text,
    )
    deadline = time.monotonic() + min(DEEPSEEK_WEB_INPUT_VERIFY_TIMEOUT_SECONDS, 2.0)
    while time.monotonic() < deadline:
        if get_deepseek_chat_input_value(driver) == text:
            return
        time.sleep(0.15)

    for start in range(0, len(text), DEEPSEEK_WEB_INPUT_CHUNK_SIZE):
        chunk = text[start : start + DEEPSEEK_WEB_INPUT_CHUNK_SIZE]
        textarea = focus_deepseek_chat_input(driver, timeout=5)
        textarea.send_keys(chunk)
        time.sleep(DEEPSEEK_WEB_INPUT_CHUNK_DELAY_SECONDS)

    deadline = time.monotonic() + DEEPSEEK_WEB_INPUT_VERIFY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if get_deepseek_chat_input_value(driver) == text:
            return
        time.sleep(0.15)

    raise HTTPException(status_code=502, detail="딥시크 입력창에 프롬프트를 안정적으로 넣지 못했습니다.")


def submit_deepseek_chat_input(driver, *, timeout: float | None = None) -> None:
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 5.0)
    while time.monotonic() < deadline:
        result = driver.execute_script(
            """
            const isVisible = (element) => {
              if (!element) return false;
              const style = window.getComputedStyle(element);
              if (!style || style.display === 'none' || style.visibility === 'hidden') return false;
              const rect = element.getBoundingClientRect();
              return rect.width > 0 && rect.height > 0;
            };
            const textarea = document.querySelector('textarea');
            if (!textarea) return '';
            if (!String(textarea.value || '').trim()) return '';
            const root = textarea.closest('form')
              || textarea.parentElement?.parentElement?.parentElement
              || textarea.parentElement;
            if (!root) return '';
            const buttons = Array.from(root.querySelectorAll("[role='button']"))
              .filter((element) =>
                isVisible(element)
                && String(element.getAttribute('aria-disabled') || '').toLowerCase() !== 'true'
              );
            if (!buttons.length) return '';
            const target = buttons[buttons.length - 1];
            target.click();
            return 'clicked';
            """
        )
        if result == "clicked":
            return
        time.sleep(0.3)
    raise HTTPException(status_code=504, detail="딥시크 전송 버튼이 활성화되지 않았습니다.")


def wait_for_deepseek_response_text(
    driver,
    *,
    previous_candidates: list[str] | None = None,
    timeout: float | None = None,
) -> str:
    previous_candidates = previous_candidates or []
    previous_tail = previous_candidates[-1] if previous_candidates else None
    previous_count = len(previous_candidates)
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 10.0)
    stable_since: float | None = None
    last_candidate: str | None = None

    while time.monotonic() < deadline:
        candidates = extract_deepseek_response_candidates(driver)
        if candidates:
            candidate_source = candidates[previous_count:] if len(candidates) > previous_count else candidates[-1:]
            pipe_candidates = [
                text for text in candidate_source if re.search(r"(?m)^\s*\d+\|", text)
            ]
            candidate = pipe_candidates[-1] if pipe_candidates else (candidate_source[-1] if candidate_source else None)
            is_new_response = len(candidates) > previous_count or (candidate is not None and candidate != previous_tail)
            if candidate and is_new_response:
                if candidate == last_candidate:
                    if stable_since is None:
                        stable_since = time.monotonic()
                    elif time.monotonic() - stable_since >= DEEPSEEK_WEB_STABILITY_SECONDS:
                        return candidate
                else:
                    last_candidate = candidate
                    stable_since = time.monotonic()
        time.sleep(1.0)

    if last_candidate:
        return last_candidate
    raise HTTPException(status_code=504, detail="딥시크 웹 응답 대기 시간이 초과되었습니다.")


def wait_for_deepseek_new_response_text(
    driver,
    *,
    previous_candidates: list[str] | None = None,
    timeout: float | None = None,
) -> str:
    previous_candidates = previous_candidates or []
    previous_tail = previous_candidates[-1] if previous_candidates else None
    previous_count = len(previous_candidates)
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 10.0)

    while time.monotonic() < deadline:
        candidates = extract_deepseek_response_candidates(driver)
        if candidates:
            candidate_source = candidates[previous_count:] if len(candidates) > previous_count else candidates[-1:]
            pipe_candidates = [
                text for text in candidate_source if re.search(r"(?m)^\s*\d+\|", text)
            ]
            candidate = pipe_candidates[-1] if pipe_candidates else (candidate_source[-1] if candidate_source else None)
            is_new_response = len(candidates) > previous_count or (candidate is not None and candidate != previous_tail)
            if candidate and is_new_response:
                return candidate
        time.sleep(0.5)

    raise HTTPException(status_code=504, detail="딥시크 새 응답 시작 대기 시간이 초과되었습니다.")


def wait_for_deepseek_response_complete(
    driver,
    *,
    current_candidate: str | None = None,
    previous_candidates: list[str] | None = None,
    timeout: float | None = None,
) -> str:
    if not current_candidate:
        current_candidate = wait_for_deepseek_new_response_text(
            driver,
            previous_candidates=previous_candidates,
            timeout=timeout,
        )
    deadline = time.monotonic() + max(timeout or DEEPSEEK_WEB_TIMEOUT_SECONDS, 10.0)
    stable_since: float | None = None

    while time.monotonic() < deadline:
        candidates = extract_deepseek_response_candidates(driver)
        if candidates:
            candidate = candidates[-1]
            if candidate != current_candidate:
                current_candidate = candidate
                stable_since = None
            elif not is_deepseek_response_in_progress(driver):
                if stable_since is None:
                    stable_since = time.monotonic()
                elif time.monotonic() - stable_since >= DEEPSEEK_WEB_STABILITY_SECONDS:
                    return current_candidate
        time.sleep(0.5)

    if current_candidate:
        return current_candidate
    raise HTTPException(status_code=504, detail="딥시크 응답 완료 대기 시간이 초과되었습니다.")


def normalize_deepseek_web_lane(lane: int) -> int:
    normalized_lane = int(lane)
    if normalized_lane not in DEEPSEEK_WEB_SUPPORTED_LANES:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 딥시크 lane 입니다: {lane}")
    return normalized_lane


def ensure_deepseek_chat_tab(driver, lane: int):
    normalized_lane = normalize_deepseek_web_lane(lane)
    known_handle = deepseek_web_attached_tab_handles.get(normalized_lane)
    window_handles = list(getattr(driver, "window_handles", []) or [])

    if known_handle and known_handle in window_handles:
        driver.switch_to.window(known_handle)
        return

    for handle in window_handles:
        try:
            driver.switch_to.window(handle)
            current_url = clean_text(getattr(driver, "current_url", "") or "").lower()
        except Exception:
            continue
        if "chat.deepseek.com" in current_url:
            deepseek_web_attached_tab_handles[normalized_lane] = handle
            return

    if window_handles:
        try:
            driver.switch_to.window(window_handles[-1])
        except Exception:
            pass

    try:
        driver.switch_to.new_window("tab")
    except Exception:
        pass
    driver.get(DEEPSEEK_WEB_URL)
    deepseek_web_attached_tab_handles[normalized_lane] = getattr(driver, "current_window_handle", None)


def rotate_deepseek_chat_session(driver, lane: int) -> None:
    normalized_lane = normalize_deepseek_web_lane(lane)
    previous_handle = getattr(driver, "current_window_handle", None)

    try:
        driver.switch_to.new_window("tab")
    except Exception:
        driver.execute_script("window.open(arguments[0], '_blank');", DEEPSEEK_WEB_URL)
        driver.switch_to.window(driver.window_handles[-1])

    driver.get(DEEPSEEK_WEB_URL)
    new_handle = getattr(driver, "current_window_handle", None)
    deepseek_web_attached_tab_handles[normalized_lane] = new_handle
    deepseek_web_episode_count_in_chat[normalized_lane] = 0

    if previous_handle and previous_handle != new_handle and previous_handle in driver.window_handles:
        try:
            driver.switch_to.window(previous_handle)
            driver.close()
        except Exception:
            pass
        finally:
            if new_handle in getattr(driver, "window_handles", []):
                driver.switch_to.window(new_handle)


def is_deepseek_web_session_disconnect_error(exc: Exception) -> bool:
    message = clean_text(str(exc)).lower()
    if not message:
        return False

    return any(
        marker in message
        for marker in [
            "invalid session id",
            "session deleted as the browser has closed the connection",
            "not connected to devtools",
            "disconnected",
            "chrome not reachable",
            "target window already closed",
            "web view not found",
        ]
    )


class DeepSeekWebTranslator:
    def __init__(self, lane: int = 1):
        self.lane = normalize_deepseek_web_lane(lane)
        self.config = DEEPSEEK_WEB_LANE_CONFIGS[self.lane]
        self.driver = None
        self.attached_existing_browser = bool(self.config["debugger_address"])
        self.owns_persistent_driver = False

    def __enter__(self):
        self._open_driver()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.driver is None:
            return
        if self.attached_existing_browser or DEEPSEEK_WEB_HEADLESS:
            self.driver = None
            return
        try:
            self.driver.quit()
        except Exception:
            pass
        finally:
            self.driver = None

    def _open_driver(self) -> None:
        if self.attached_existing_browser:
            self.driver = create_selenium_driver(
                headless=bool(self.config["headless"]),
                user_data_dir=str(self.config["user_data_dir"] or "") or None,
                profile_directory=str(self.config["profile_directory"] or "") or None,
                debugger_address=str(self.config["debugger_address"] or "") or None,
            )
        else:
            reusable_driver = deepseek_web_persistent_drivers.get(self.lane)
            if reusable_driver is not None:
                try:
                    _ = reusable_driver.current_url
                    self.driver = reusable_driver
                except Exception:
                    try:
                        reusable_driver.quit()
                    except Exception:
                        pass
                    deepseek_web_persistent_drivers[self.lane] = None
            if self.driver is None:
                self.driver = create_selenium_driver(
                    headless=bool(self.config["headless"]),
                    user_data_dir=str(self.config["user_data_dir"] or "") or None,
                    profile_directory=str(self.config["profile_directory"] or "") or None,
                    debugger_address=None,
                )
                deepseek_web_persistent_drivers[self.lane] = self.driver
                self.owns_persistent_driver = True

        self.driver.set_page_load_timeout(DEEPSEEK_WEB_TIMEOUT_SECONDS)
        ensure_deepseek_chat_tab(self.driver, self.lane)
        current_url = clean_text(getattr(self.driver, "current_url", "") or "").lower()
        if "chat.deepseek.com" not in current_url:
            self.driver.get(DEEPSEEK_WEB_URL)
        self.ensure_ready()

    def _reset_driver_after_disconnect(self) -> None:
        current_driver = self.driver
        if not self.attached_existing_browser and current_driver is not None:
            try:
                current_driver.quit()
            except Exception:
                pass

        if deepseek_web_persistent_drivers.get(self.lane) is current_driver:
            deepseek_web_persistent_drivers[self.lane] = None

        deepseek_web_attached_tab_handles[self.lane] = None
        deepseek_web_episode_count_in_chat[self.lane] = 0
        self.driver = None

    def maybe_sign_in(self) -> None:
        if not is_deepseek_sign_in_page(self.driver):
            return
        email = str(self.config["email"] or "")
        password = str(self.config["password"] or "")
        if not email or not password:
            env_suffix = "" if self.lane == 1 else f"_{self.lane}"
            raise HTTPException(
                status_code=503,
                detail=(
                    "딥시크 로그인이 필요합니다. 로그인된 크롬 프로필을 사용하거나 "
                    f"로컬 .env에 TRANSNOVEL_DEEPSEEK{env_suffix}_EMAIL / TRANSNOVEL_DEEPSEEK{env_suffix}_PASSWORD 를 설정해 주세요."
                ),
            )

        email_input = get_first_visible_deepseek_element(
            self.driver,
            ["input[type='text']", "input[type='email']"],
        )
        password_input = get_first_visible_deepseek_element(
            self.driver,
            ["input[type='password']"],
        )
        if email_input is None or password_input is None:
            raise HTTPException(status_code=502, detail="딥시크 로그인 입력창을 찾지 못했습니다.")

        email_input.click()
        email_input.clear()
        email_input.send_keys(email)
        password_input.click()
        password_input.clear()
        password_input.send_keys(password)

        if not click_visible_button_with_text(
            self.driver,
            ["Log in", "Login"],
            require=True,
            description="로그인 버튼",
        ):
            raise HTTPException(status_code=502, detail="딥시크 로그인 버튼을 누르지 못했습니다.")

        deadline = time.monotonic() + DEEPSEEK_WEB_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if not is_deepseek_sign_in_page(self.driver):
                return
            time.sleep(0.5)
        raise HTTPException(status_code=504, detail="딥시크 로그인 후 채팅 화면으로 전환되지 않았습니다.")

    def ensure_ready(self) -> None:
        self.maybe_sign_in()
        wait_for_deepseek_chat_input(self.driver)
        if bool(self.config["force_expert"]):
            click_deepseek_initial_model(self.driver, "expert")
        if bool(self.config["force_deepthink"]):
            click_visible_button_with_text(
                self.driver,
                DEEPSEEK_WEB_DEEPTHINK_LABELS,
                require=True,
                description="DeepThink 버튼",
            )
        wait_for_deepseek_chat_input(self.driver)

    def request_text(self, prompt: str) -> str:
        last_disconnect_error: Exception | None = None

        for attempt_index in range(int(self.config["session_retry_count"]) + 1):
            try:
                ensure_deepseek_chat_tab(self.driver, self.lane)
                self.ensure_ready()
                wait_for_deepseek_previous_response_complete(self.driver)
                previous_candidates = extract_deepseek_response_candidates(self.driver)
                focus_deepseek_chat_input(self.driver, timeout=5)
                clear_deepseek_chat_input(self.driver)
                wait_for_deepseek_empty_input(self.driver, timeout=5)
                set_deepseek_chat_input_value(self.driver, prompt)
                submit_deepseek_chat_input(self.driver)
                new_response = wait_for_deepseek_new_response_text(
                    self.driver,
                    previous_candidates=previous_candidates,
                )
                return wait_for_deepseek_response_complete(
                    self.driver,
                    current_candidate=new_response,
                )
            except WebDriverException as exc:
                if (
                    not is_deepseek_web_session_disconnect_error(exc)
                    or attempt_index >= int(self.config["session_retry_count"])
                ):
                    raise
                last_disconnect_error = exc
                self._reset_driver_after_disconnect()
                time.sleep(1.0)
                self._open_driver()

        if last_disconnect_error is not None:
            raise last_disconnect_error

        raise HTTPException(status_code=502, detail="딥시크 번역 요청을 다시 열지 못했습니다.")


def rawkuma_get(
    session: requests.Session,
    url: str,
    *,
    referer: str | None = None,
    ajax: bool = False,
    timeout: int | float = 20,
    stream: bool = False,
    accept: str | None = None,
) -> requests.Response:
    referer_candidates = dedupe_keep_order(
        [
            clean_text(referer or ""),
            clean_text(get_site_root_referer(url)),
        ]
    )
    last_response: requests.Response | None = None

    for attempt_index, candidate_referer in enumerate(referer_candidates):
        if attempt_index > 0:
            time.sleep(0.7)

        response = session.get(
            url,
            headers=build_rawkuma_headers(
                referer=candidate_referer or None,
                ajax=ajax,
                accept=accept,
            ),
            timeout=timeout,
            stream=stream,
        )
        if response.status_code != 403:
            return response

        last_response = response
        response.close()

    if last_response is not None:
        return last_response

    return session.get(
        url,
        headers=build_rawkuma_headers(referer=referer, ajax=ajax, accept=accept),
        timeout=timeout,
        stream=stream,
    )


def apply_korean_post_edit_rules(text: str | None, ncode: str | None = None) -> str | None:
    if text is None:
        return None

    applied_text = text
    normalized_ncode = normalize_ncode(ncode) if ncode else None
    for pattern, replacement in KO_POST_EDIT_RULES_BY_NCODE.get("GLOBAL", []):
        applied_text = re.sub(pattern, replacement, applied_text)
    if normalized_ncode:
        for pattern, replacement in KO_POST_EDIT_RULES_BY_NCODE.get(normalized_ncode, []):
            applied_text = re.sub(pattern, replacement, applied_text)
    return applied_text


def serialize_translation_job_state(job: dict | None) -> dict | None:
    if not job:
        return None

    return {
        "ncode": job["ncode"],
        "status": job["status"],
        "requested_episode_count": job.get("requested_episode_count"),
        "planned_episode_count": int(job.get("planned_episode_count") or 0),
        "translated_episode_count": int(job.get("translated_episode_count") or 0),
        "failed_episode_count": int(job.get("failed_episode_count") or 0),
        "current_episode_no": job.get("current_episode_no"),
        "last_completed_episode_no": job.get("last_completed_episode_no"),
        "last_error": job.get("last_error"),
        "stopped_reason": job.get("stopped_reason"),
        "started_at": job.get("started_at"),
        "updated_at": job.get("updated_at"),
        "finished_at": job.get("finished_at"),
    }


def serialize_translation_job_row(row: dict | None) -> dict | None:
    if not row:
        return None

    return {
        "ncode": row["ncode"],
        "status": row["status"],
        "requested_episode_count": row.get("requested_episode_count"),
        "planned_episode_count": int(row.get("planned_episode_count") or 0),
        "translated_episode_count": int(row.get("translated_episode_count") or 0),
        "failed_episode_count": int(row.get("failed_episode_count") or 0),
        "current_episode_no": row.get("current_episode_no"),
        "last_completed_episode_no": row.get("last_completed_episode_no"),
        "last_error": row.get("last_error"),
        "stopped_reason": row.get("stopped_reason"),
        "started_at": format_db_datetime(row.get("started_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
        "finished_at": format_db_datetime(row.get("finished_at")),
    }


def fetch_translation_job_row(ncode: str) -> dict | None:
    normalized_ncode = normalize_ncode(ncode)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        ncode,
                        status,
                        requested_episode_count,
                        planned_episode_count,
                        translated_episode_count,
                        failed_episode_count,
                        current_episode_no,
                        last_completed_episode_no,
                        last_error,
                        stopped_reason,
                        started_at,
                        updated_at,
                        finished_at
                    FROM translation_jobs
                    WHERE ncode = %s
                    LIMIT 1
                    """,
                    (normalized_ncode,),
                )
                return cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def upsert_translation_job_row(ncode: str, **fields) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    row = {
        "ncode": normalized_ncode,
        "status": fields.get("status") or "running",
        "requested_episode_count": fields.get("requested_episode_count"),
        "planned_episode_count": int(fields.get("planned_episode_count") or 0),
        "translated_episode_count": int(fields.get("translated_episode_count") or 0),
        "failed_episode_count": int(fields.get("failed_episode_count") or 0),
        "current_episode_no": fields.get("current_episode_no"),
        "last_completed_episode_no": fields.get("last_completed_episode_no"),
        "last_error": normalize_db_text(fields.get("last_error")),
        "stopped_reason": normalize_db_text(fields.get("stopped_reason")),
        "started_at": fields.get("started_at"),
        "finished_at": fields.get("finished_at"),
        "updated_at": fields.get("updated_at") or datetime.now(),
    }

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO translation_jobs (
                        ncode,
                        status,
                        requested_episode_count,
                        planned_episode_count,
                        translated_episode_count,
                        failed_episode_count,
                        current_episode_no,
                        last_completed_episode_no,
                        last_error,
                        stopped_reason,
                        started_at,
                        finished_at,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        status = VALUES(status),
                        requested_episode_count = VALUES(requested_episode_count),
                        planned_episode_count = VALUES(planned_episode_count),
                        translated_episode_count = VALUES(translated_episode_count),
                        failed_episode_count = VALUES(failed_episode_count),
                        current_episode_no = VALUES(current_episode_no),
                        last_completed_episode_no = VALUES(last_completed_episode_no),
                        last_error = VALUES(last_error),
                        stopped_reason = VALUES(stopped_reason),
                        started_at = VALUES(started_at),
                        finished_at = VALUES(finished_at),
                        updated_at = VALUES(updated_at)
                    """,
                    (
                        row["ncode"],
                        row["status"],
                        row["requested_episode_count"],
                        row["planned_episode_count"],
                        row["translated_episode_count"],
                        row["failed_episode_count"],
                        row["current_episode_no"],
                        row["last_completed_episode_no"],
                        row["last_error"],
                        row["stopped_reason"],
                        row["started_at"],
                        row["finished_at"],
                        row["updated_at"],
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    refreshed = fetch_translation_job_row(normalized_ncode)
    if not refreshed:
        raise HTTPException(status_code=500, detail="translation job save failed")
    return refreshed


def get_translation_job_state(ncode: str) -> dict | None:
    return serialize_translation_job_row(fetch_translation_job_row(ncode))


def update_translation_job_state(ncode: str, **updates) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    current_row = fetch_translation_job_row(normalized_ncode)
    if current_row is None:
        raise HTTPException(status_code=404, detail="translation job not found")

    persisted_row = upsert_translation_job_row(
        normalized_ncode,
        status=updates.get("status", current_row.get("status")),
        requested_episode_count=updates.get(
            "requested_episode_count", current_row.get("requested_episode_count")
        ),
        planned_episode_count=updates.get(
            "planned_episode_count", current_row.get("planned_episode_count")
        ),
        translated_episode_count=updates.get(
            "translated_episode_count", current_row.get("translated_episode_count")
        ),
        failed_episode_count=updates.get(
            "failed_episode_count", current_row.get("failed_episode_count")
        ),
        current_episode_no=updates.get("current_episode_no", current_row.get("current_episode_no")),
        last_completed_episode_no=updates.get(
            "last_completed_episode_no", current_row.get("last_completed_episode_no")
        ),
        last_error=updates.get("last_error", current_row.get("last_error")),
        stopped_reason=updates.get("stopped_reason", current_row.get("stopped_reason")),
        started_at=updates.get("started_at", current_row.get("started_at")),
        finished_at=updates.get("finished_at", current_row.get("finished_at")),
        updated_at=datetime.now(),
    )

    with translation_job_lock:
        job = translation_jobs.get(normalized_ncode)
        if job:
            job.update(updates)
            job["updated_at"] = format_refresh_timestamp()
    return serialize_translation_job_row(persisted_row) or {}


def find_active_translation_job_ncode(exclude_ncode: str | None = None) -> str | None:
    normalized_exclude = normalize_ncode(exclude_ncode) if exclude_ncode else None
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT ncode
                    FROM translation_jobs
                    WHERE status IN ('running', 'stopping')
                    ORDER BY updated_at DESC
                    """
                )
                rows = cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    for row in rows:
        current_ncode = row["ncode"]
        if current_ncode == normalized_exclude:
            continue
        return current_ncode
    return None


def reconcile_translation_jobs_on_startup():
    translation_jobs.clear()
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE translation_jobs
                    SET
                        status = 'interrupted',
                        stopped_reason = '서버 재시작으로 중단',
                        current_episode_no = NULL,
                        updated_at = NOW(),
                        finished_at = COALESCE(finished_at, NOW())
                    WHERE status IN ('running', 'stopping')
                    """
                )
    except pymysql.MySQLError as exc:
        raise RuntimeError(f"failed to reconcile translation jobs: {exc}") from exc


def normalize_manga_ocr_job_stage(stage: str | None) -> str:
    normalized_stage = clean_text(stage or "").lower()
    if normalized_stage not in MANGA_OCR_BATCH_JOB_STAGES:
        raise HTTPException(status_code=400, detail="OCR job stage는 prepare 또는 run 이어야 합니다.")
    return normalized_stage


def get_manga_ocr_job_stage_label(stage: str) -> str:
    normalized_stage = normalize_manga_ocr_job_stage(stage)
    return "준비" if normalized_stage == "prepare" else "판독"


def get_manga_ocr_job_key(manga_id: str, stage: str) -> str:
    return f"{manga_id}:{normalize_manga_ocr_job_stage(stage)}"


def serialize_manga_ocr_job_state(job: dict | None) -> dict | None:
    if not job:
        return None

    return {
        "job_key": get_manga_ocr_job_key(job["manga_id"], job["stage"]),
        "manga_id": job["manga_id"],
        "stage": job["stage"],
        "lane": int(job.get("lane") or 1),
        "status": job["status"],
        "planned_episode_count": int(job.get("planned_episode_count") or 0),
        "completed_episode_count": int(job.get("completed_episode_count") or 0),
        "failed_episode_count": int(job.get("failed_episode_count") or 0),
        "current_episode_no": job.get("current_episode_no"),
        "last_completed_episode_no": job.get("last_completed_episode_no"),
        "last_error": job.get("last_error"),
        "stopped_reason": job.get("stopped_reason"),
        "started_at": job.get("started_at"),
        "updated_at": job.get("updated_at"),
        "finished_at": job.get("finished_at"),
    }


def serialize_manga_ocr_job_row(row: dict | None) -> dict | None:
    if not row:
        return None

    return {
        "job_key": get_manga_ocr_job_key(row["manga_id"], row["stage"]),
        "manga_id": row["manga_id"],
        "stage": row["stage"],
        "lane": int(row.get("lane") or 1),
        "status": row["status"],
        "planned_episode_count": int(row.get("planned_episode_count") or 0),
        "completed_episode_count": int(row.get("completed_episode_count") or 0),
        "failed_episode_count": int(row.get("failed_episode_count") or 0),
        "current_episode_no": row.get("current_episode_no"),
        "last_completed_episode_no": row.get("last_completed_episode_no"),
        "last_error": row.get("last_error"),
        "stopped_reason": row.get("stopped_reason"),
        "started_at": format_db_datetime(row.get("started_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
        "finished_at": format_db_datetime(row.get("finished_at")),
    }


def fetch_manga_ocr_job_row(manga_id: str, stage: str) -> dict | None:
    normalized_stage = normalize_manga_ocr_job_stage(stage)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        manga_id,
                        stage,
                        lane,
                        status,
                        planned_episode_count,
                        completed_episode_count,
                        failed_episode_count,
                        current_episode_no,
                        last_completed_episode_no,
                        last_error,
                        stopped_reason,
                        started_at,
                        updated_at,
                        finished_at
                    FROM manga_ocr_jobs
                    WHERE manga_id = %s AND stage = %s
                    LIMIT 1
                    """,
                    (manga_id, normalized_stage),
                )
                return cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_active_manga_ocr_job_rows() -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        manga_id,
                        stage,
                        lane,
                        status,
                        planned_episode_count,
                        completed_episode_count,
                        failed_episode_count,
                        current_episode_no,
                        last_completed_episode_no,
                        last_error,
                        stopped_reason,
                        started_at,
                        updated_at,
                        finished_at
                    FROM manga_ocr_jobs
                    WHERE status IN ('running', 'stopping')
                    ORDER BY updated_at DESC
                    """
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def upsert_manga_ocr_job_row(manga_id: str, stage: str, **fields) -> dict:
    normalized_stage = normalize_manga_ocr_job_stage(stage)
    row = {
        "manga_id": manga_id,
        "stage": normalized_stage,
        "lane": normalize_manga_ocr_lane(fields.get("lane") or 1),
        "status": fields.get("status") or "running",
        "planned_episode_count": int(fields.get("planned_episode_count") or 0),
        "completed_episode_count": int(fields.get("completed_episode_count") or 0),
        "failed_episode_count": int(fields.get("failed_episode_count") or 0),
        "current_episode_no": fields.get("current_episode_no"),
        "last_completed_episode_no": fields.get("last_completed_episode_no"),
        "last_error": normalize_db_text(fields.get("last_error")),
        "stopped_reason": normalize_db_text(fields.get("stopped_reason")),
        "started_at": fields.get("started_at"),
        "finished_at": fields.get("finished_at"),
        "updated_at": fields.get("updated_at") or datetime.now(),
    }

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO manga_ocr_jobs (
                        manga_id,
                        stage,
                        lane,
                        status,
                        planned_episode_count,
                        completed_episode_count,
                        failed_episode_count,
                        current_episode_no,
                        last_completed_episode_no,
                        last_error,
                        stopped_reason,
                        started_at,
                        finished_at,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        lane = VALUES(lane),
                        status = VALUES(status),
                        planned_episode_count = VALUES(planned_episode_count),
                        completed_episode_count = VALUES(completed_episode_count),
                        failed_episode_count = VALUES(failed_episode_count),
                        current_episode_no = VALUES(current_episode_no),
                        last_completed_episode_no = VALUES(last_completed_episode_no),
                        last_error = VALUES(last_error),
                        stopped_reason = VALUES(stopped_reason),
                        started_at = VALUES(started_at),
                        finished_at = VALUES(finished_at),
                        updated_at = VALUES(updated_at)
                    """,
                    (
                        row["manga_id"],
                        row["stage"],
                        row["lane"],
                        row["status"],
                        row["planned_episode_count"],
                        row["completed_episode_count"],
                        row["failed_episode_count"],
                        row["current_episode_no"],
                        row["last_completed_episode_no"],
                        row["last_error"],
                        row["stopped_reason"],
                        row["started_at"],
                        row["finished_at"],
                        row["updated_at"],
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    refreshed = fetch_manga_ocr_job_row(manga_id, normalized_stage)
    if not refreshed:
        raise HTTPException(status_code=500, detail="manga OCR job save failed")
    return refreshed


def get_manga_ocr_job_state(manga_id: str, stage: str) -> dict | None:
    return serialize_manga_ocr_job_row(fetch_manga_ocr_job_row(manga_id, stage))


def list_active_manga_ocr_job_states() -> list[dict]:
    return [serialize_manga_ocr_job_row(row) or {} for row in fetch_active_manga_ocr_job_rows()]


def update_manga_ocr_job_state(manga_id: str, stage: str, **updates) -> dict:
    normalized_stage = normalize_manga_ocr_job_stage(stage)
    current_row = fetch_manga_ocr_job_row(manga_id, normalized_stage)
    if current_row is None:
        raise HTTPException(status_code=404, detail="manga OCR job not found")

    persisted_row = upsert_manga_ocr_job_row(
        manga_id,
        normalized_stage,
        lane=updates.get("lane", current_row.get("lane")),
        status=updates.get("status", current_row.get("status")),
        planned_episode_count=updates.get(
            "planned_episode_count",
            current_row.get("planned_episode_count"),
        ),
        completed_episode_count=updates.get(
            "completed_episode_count",
            current_row.get("completed_episode_count"),
        ),
        failed_episode_count=updates.get(
            "failed_episode_count",
            current_row.get("failed_episode_count"),
        ),
        current_episode_no=updates.get("current_episode_no", current_row.get("current_episode_no")),
        last_completed_episode_no=updates.get(
            "last_completed_episode_no",
            current_row.get("last_completed_episode_no"),
        ),
        last_error=updates.get("last_error", current_row.get("last_error")),
        stopped_reason=updates.get("stopped_reason", current_row.get("stopped_reason")),
        started_at=updates.get("started_at", current_row.get("started_at")),
        finished_at=updates.get("finished_at", current_row.get("finished_at")),
        updated_at=datetime.now(),
    )

    job_key = get_manga_ocr_job_key(manga_id, normalized_stage)
    with manga_ocr_job_lock:
        job = manga_ocr_jobs.get(job_key)
        if job:
            job.update(updates)
            job["updated_at"] = format_refresh_timestamp()

    return serialize_manga_ocr_job_row(persisted_row) or {}


def find_active_manga_ocr_job_for_lane(lane: int, exclude_job_key: str | None = None) -> dict | None:
    normalized_lane = normalize_manga_ocr_lane(lane)
    for row in fetch_active_manga_ocr_job_rows():
        serialized = serialize_manga_ocr_job_row(row)
        if not serialized:
            continue
        if serialized["lane"] != normalized_lane:
            continue
        if exclude_job_key and serialized["job_key"] == exclude_job_key:
            continue
        return serialized
    return None


def find_active_manga_ocr_job_for_manga(
    manga_id: str,
    exclude_job_key: str | None = None,
) -> dict | None:
    for row in fetch_active_manga_ocr_job_rows():
        serialized = serialize_manga_ocr_job_row(row)
        if not serialized:
            continue
        if serialized["manga_id"] != manga_id:
            continue
        if exclude_job_key and serialized["job_key"] == exclude_job_key:
            continue
        return serialized
    return None


def reconcile_manga_ocr_jobs_on_startup():
    manga_ocr_jobs.clear()
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE manga_ocr_jobs
                    SET
                        status = 'interrupted',
                        stopped_reason = '서버 재시작으로 중단',
                        current_episode_no = NULL,
                        updated_at = NOW(),
                        finished_at = COALESCE(finished_at, NOW())
                    WHERE status IN ('running', 'stopping')
                    """
                )
    except pymysql.MySQLError as exc:
        raise RuntimeError(f"failed to reconcile manga OCR jobs: {exc}") from exc


def select_target_episode_rows_for_manga_ocr_job(manga_id: str, stage: str) -> list[dict]:
    normalized_stage = normalize_manga_ocr_job_stage(stage)
    episode_rows = fetch_library_manga_episode_rows(manga_id)

    if normalized_stage == "prepare":
        return [
            row
            for row in episode_rows
            if (row.get("status") or "") == "downloaded"
            and (
                int(row.get("ocr_page_count") or 0) <= 0
                or (row.get("ocr_status") or "") == "error"
                or not has_matching_manga_episode_page_inventory(
                    int(row.get("image_count") or 0),
                    int(row.get("ocr_page_count") or 0),
                )
            )
        ]

    return [
        row
        for row in episode_rows
        if (row.get("status") or "") == "downloaded"
        and int(row.get("ocr_page_count") or 0) > 0
        and has_matching_manga_episode_page_inventory(
            int(row.get("image_count") or 0),
            int(row.get("ocr_page_count") or 0),
        )
        and (row.get("ocr_status") or "") != "recognized"
    ]


def start_manga_ocr_batch_job(manga_id: str, req: "MangaOcrBatchJobStartRequest") -> dict:
    normalized_stage = normalize_manga_ocr_job_stage(req.stage)
    normalized_lane = normalize_manga_ocr_lane(req.lane)
    fetch_library_manga_by_id(manga_id)

    target_rows = select_target_episode_rows_for_manga_ocr_job(manga_id, normalized_stage)
    if not target_rows:
        raise HTTPException(
            status_code=409,
            detail=(
                "OCR 준비가 필요한 다운로드 회차가 없습니다."
                if normalized_stage == "prepare"
                else "OCR 판독이 필요한 준비 완료 회차가 없습니다."
            ),
        )

    job_key = get_manga_ocr_job_key(manga_id, normalized_stage)
    stage_label = get_manga_ocr_job_stage_label(normalized_stage)

    with manga_ocr_job_lock:
        current_state = get_manga_ocr_job_state(manga_id, normalized_stage)
        if current_state and current_state.get("status") in MANGA_OCR_BATCH_ACTIVE_STATUSES:
            raise HTTPException(status_code=409, detail=f"이 만화의 OCR {stage_label} 작업이 이미 실행 중입니다.")

        active_manga_job = find_active_manga_ocr_job_for_manga(manga_id, exclude_job_key=job_key)
        if active_manga_job:
            active_stage_label = get_manga_ocr_job_stage_label(str(active_manga_job["stage"]))
            raise HTTPException(
                status_code=409,
                detail=f"이 만화의 OCR {active_stage_label} 작업이 이미 진행 중입니다.",
            )

        active_lane_job = find_active_manga_ocr_job_for_lane(normalized_lane)
        if active_lane_job:
            active_stage_label = get_manga_ocr_job_stage_label(str(active_lane_job["stage"]))
            raise HTTPException(
                status_code=409,
                detail=(
                    f"OCR {normalized_lane}번 lane이 이미 {active_stage_label} 작업 중입니다."
                ),
            )

        stop_event = Event()
        started_at = datetime.now()
        upsert_translation = upsert_manga_ocr_job_row(
            manga_id,
            normalized_stage,
            lane=normalized_lane,
            status="running",
            planned_episode_count=len(target_rows),
            completed_episode_count=0,
            failed_episode_count=0,
            current_episode_no=int(target_rows[0]["episode_no"]) if target_rows else None,
            last_completed_episode_no=None,
            last_error=None,
            stopped_reason=None,
            started_at=started_at,
            finished_at=None,
            updated_at=started_at,
        )

        manga_ocr_jobs[job_key] = {
            "job_key": job_key,
            "manga_id": manga_id,
            "stage": normalized_stage,
            "lane": normalized_lane,
            "status": "running",
            "planned_episode_count": len(target_rows),
            "completed_episode_count": 0,
            "failed_episode_count": 0,
            "current_episode_no": int(target_rows[0]["episode_no"]) if target_rows else None,
            "last_completed_episode_no": None,
            "last_error": None,
            "stopped_reason": None,
            "started_at": format_refresh_timestamp(started_at),
            "updated_at": format_refresh_timestamp(started_at),
            "finished_at": None,
            "stop_event": stop_event,
        }

    def run_manga_ocr_batch_job():
        failed_episode_numbers: list[int] = []

        try:
            for row in target_rows:
                if stop_event.is_set():
                    update_manga_ocr_job_state(
                        manga_id,
                        normalized_stage,
                        status="stopped",
                        current_episode_no=None,
                        stopped_reason="사용자 중지 요청",
                        finished_at=format_refresh_timestamp(),
                    )
                    return

                episode_id = int(row["id"])
                episode_no = int(row["episode_no"])
                update_manga_ocr_job_state(
                    manga_id,
                    normalized_stage,
                    status="running",
                    current_episode_no=episode_no,
                    stopped_reason=None,
                )

                try:
                    run_library_manga_episode_ocr_in_lane(
                        normalized_stage,
                        manga_id,
                        episode_id,
                        lane=normalized_lane,
                        cancel_event=stop_event,
                    )
                except HTTPException as exc:
                    if stop_event.is_set() and int(exc.status_code) == 499:
                        update_manga_ocr_job_state(
                            manga_id,
                            normalized_stage,
                            status="stopped",
                            current_episode_no=None,
                            last_error=None,
                            stopped_reason="사용자 중지 요청",
                            finished_at=format_refresh_timestamp(),
                        )
                        return

                    failed_episode_numbers.append(episode_no)
                    current_job = get_manga_ocr_job_state(manga_id, normalized_stage) or {}
                    update_manga_ocr_job_state(
                        manga_id,
                        normalized_stage,
                        failed_episode_count=int(current_job.get("failed_episode_count") or 0) + 1,
                        last_error=f"{episode_no}화: {exc.detail}",
                    )
                    continue
                except Exception as exc:
                    if stop_event.is_set():
                        update_manga_ocr_job_state(
                            manga_id,
                            normalized_stage,
                            status="stopped",
                            current_episode_no=None,
                            last_error=None,
                            stopped_reason="사용자 중지 요청",
                            finished_at=format_refresh_timestamp(),
                        )
                        return

                    failed_episode_numbers.append(episode_no)
                    current_job = get_manga_ocr_job_state(manga_id, normalized_stage) or {}
                    update_manga_ocr_job_state(
                        manga_id,
                        normalized_stage,
                        failed_episode_count=int(current_job.get("failed_episode_count") or 0) + 1,
                        last_error=f"{episode_no}화: {exc}",
                    )
                    continue

                current_job = get_manga_ocr_job_state(manga_id, normalized_stage) or {}
                update_manga_ocr_job_state(
                    manga_id,
                    normalized_stage,
                    completed_episode_count=int(current_job.get("completed_episode_count") or 0) + 1,
                    current_episode_no=episode_no,
                    last_completed_episode_no=episode_no,
                    last_error=None,
                )

            final_state = get_manga_ocr_job_state(manga_id, normalized_stage) or {}
            failed_count = int(final_state.get("failed_episode_count") or 0)
            update_manga_ocr_job_state(
                manga_id,
                normalized_stage,
                status="completed_with_failures" if failed_count > 0 else "completed",
                current_episode_no=None,
                stopped_reason=(
                    f"실패 회차 {failed_count}건: {', '.join(str(number) for number in failed_episode_numbers[:20])}"
                    if failed_count > 0
                    else None
                ),
                finished_at=format_refresh_timestamp(),
            )
        except Exception as exc:
            update_manga_ocr_job_state(
                manga_id,
                normalized_stage,
                status="failed",
                current_episode_no=None,
                last_error=str(exc),
                stopped_reason="OCR batch worker failed",
                finished_at=format_refresh_timestamp(),
            )
        finally:
            shutdown_manga_ocr_lane_executor(normalized_lane)

    thread = Thread(
        target=run_manga_ocr_batch_job,
        name=f"manga-ocr-{normalized_stage}-{normalized_lane}-{manga_id}",
        daemon=True,
    )
    thread.start()

    return serialize_manga_ocr_job_row(upsert_translation) or {}


def stop_manga_ocr_batch_job(manga_id: str, req: "MangaOcrBatchJobStopRequest") -> dict:
    normalized_stage = normalize_manga_ocr_job_stage(req.stage)
    current_state = get_manga_ocr_job_state(manga_id, normalized_stage)
    if current_state is None:
        raise HTTPException(status_code=404, detail="manga OCR job not found")
    if current_state.get("status") not in MANGA_OCR_BATCH_ACTIVE_STATUSES:
        raise HTTPException(status_code=409, detail="manga OCR job is not running")

    if req.lane is not None and int(current_state.get("lane") or 1) != normalize_manga_ocr_lane(req.lane):
        raise HTTPException(status_code=409, detail="요청한 OCR lane과 실행 중인 job lane이 다릅니다.")

    update_manga_ocr_job_state(
        manga_id,
        normalized_stage,
        status="stopping",
        stopped_reason="사용자 중지 요청",
    )

    job_key = get_manga_ocr_job_key(manga_id, normalized_stage)
    with manga_ocr_job_lock:
        job = manga_ocr_jobs.get(job_key)
        stop_event = job.get("stop_event") if job else None

    if stop_event is not None:
        stop_event.set()

    return get_manga_ocr_job_state(manga_id, normalized_stage) or {}


def serialize_cached_jp_title_translation_row(row: dict | None) -> dict | None:
    if not row:
        return None

    return {
        "title_jp": row["title_jp"],
        "title_ko": row.get("title_ko"),
        "status": row.get("status") or "pending",
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def fetch_cached_jp_title_translation_rows(titles: list[str]) -> list[dict]:
    cleaned_titles = dedupe_keep_order([clean_text(title) for title in titles if clean_text(title)])
    if not cleaned_titles:
        return []

    placeholders = ",".join(["%s"] * len(cleaned_titles))

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT title_jp, title_ko, status, last_error, created_at, updated_at
                    FROM jp_title_translation_cache
                    WHERE title_jp IN ({placeholders})
                    """,
                    cleaned_titles,
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_next_pending_cached_jp_title_translation_row() -> dict | None:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT title_jp, title_ko, status, last_error, created_at, updated_at
                    FROM jp_title_translation_cache
                    WHERE status = 'pending'
                    ORDER BY updated_at ASC, created_at ASC
                    LIMIT 1
                    """
                )
                return cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def upsert_cached_jp_title_translation_row(
    title_jp: str,
    title_ko: str | None = None,
    status: str = "pending",
    last_error: str | None = None,
) -> dict:
    normalized_title = clean_text(title_jp)
    if not normalized_title:
        raise HTTPException(status_code=400, detail="title_jp is required")

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO jp_title_translation_cache (
                        title_jp,
                        title_ko,
                        status,
                        last_error,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, NOW())
                    ON DUPLICATE KEY UPDATE
                        title_ko = VALUES(title_ko),
                        status = VALUES(status),
                        last_error = VALUES(last_error),
                        updated_at = NOW()
                    """,
                    (
                        normalized_title,
                        normalize_db_text(title_ko),
                        status,
                        normalize_db_text(last_error),
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    rows = fetch_cached_jp_title_translation_rows([normalized_title])
    if not rows:
        raise HTTPException(status_code=500, detail="title translation cache save failed")
    return rows[0]


def queue_cached_jp_title_translations(titles: list[str]) -> None:
    cleaned_titles = dedupe_keep_order([clean_text(title) for title in titles if clean_text(title)])
    if not cleaned_titles:
        return

    existing_rows = fetch_cached_jp_title_translation_rows(cleaned_titles)
    existing_by_title = {row["title_jp"]: row for row in existing_rows}

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                for title in cleaned_titles:
                    row = existing_by_title.get(title)
                    if row is None:
                        cursor.execute(
                            """
                            INSERT INTO jp_title_translation_cache (
                                title_jp,
                                title_ko,
                                status,
                                last_error
                            ) VALUES (%s, NULL, 'pending', NULL)
                            """,
                            (title,),
                        )
                        continue

                    if row.get("title_ko"):
                        continue

                    if row.get("status") in {"failed", "processing"}:
                        cursor.execute(
                            """
                            UPDATE jp_title_translation_cache
                            SET status = 'pending', last_error = NULL, updated_at = NOW()
                            WHERE title_jp = %s
                            """,
                            (title,),
                        )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb queue failed: {exc}") from exc


def maybe_start_cached_jp_title_translation_worker() -> bool:
    global title_translation_cache_worker_running

    if find_active_translation_job_ncode() is not None:
        return False

    pending_row = fetch_next_pending_cached_jp_title_translation_row()
    if not pending_row:
        return False

    with title_translation_cache_lock:
        if title_translation_cache_worker_running:
            return False
        title_translation_cache_worker_running = True

    def run_cached_title_translation_worker():
        global title_translation_cache_worker_running

        try:
            while True:
                if find_active_translation_job_ncode() is not None:
                    return

                row = fetch_next_pending_cached_jp_title_translation_row()
                if not row:
                    return

                title_jp = row["title_jp"]
                upsert_cached_jp_title_translation_row(
                    title_jp,
                    title_ko=row.get("title_ko"),
                    status="processing",
                    last_error=None,
                )

                try:
                    translation = translate_jp_titles_to_ko([title_jp])
                    items = translation.get("items", [])
                    first_item = items[0] if items else {}
                    title_ko = (
                        clean_text(str(first_item.get("title_ko", "")))
                        if isinstance(first_item, dict) and first_item.get("title_ko")
                        else None
                    )
                    if not title_ko:
                        raise HTTPException(
                            status_code=502,
                            detail="empty cached title translation result",
                        )

                    upsert_cached_jp_title_translation_row(
                        title_jp,
                        title_ko=title_ko,
                        status="completed",
                        last_error=None,
                    )
                except HTTPException as exc:
                    upsert_cached_jp_title_translation_row(
                        title_jp,
                        title_ko=None,
                        status="failed",
                        last_error=str(exc.detail),
                    )
        finally:
            with title_translation_cache_lock:
                title_translation_cache_worker_running = False

    Thread(
        target=run_cached_title_translation_worker,
        name="cached-jp-title-translation-worker",
        daemon=True,
    ).start()
    return True


def fetch_or_queue_cached_jp_title_translations(titles: list[str]) -> dict:
    cleaned_titles = dedupe_keep_order([clean_text(title) for title in titles if clean_text(title)])
    if not cleaned_titles:
        return {"items": []}

    queue_cached_jp_title_translations(cleaned_titles)
    rows = fetch_cached_jp_title_translation_rows(cleaned_titles)
    rows_by_title = {row["title_jp"]: row for row in rows}
    maybe_start_cached_jp_title_translation_worker()

    return {
        "items": [
            serialize_cached_jp_title_translation_row(rows_by_title.get(title))
            or {
                "title_jp": title,
                "title_ko": None,
                "status": "pending",
                "updated_at": None,
            }
            for title in cleaned_titles
        ]
    }


def serialize_library_novel(row: dict) -> dict:
    return {
        "ncode": row["ncode"],
        "title": row["title"],
        "translated_title_ko": row.get("translated_title_ko"),
        "writer": row.get("writer") or "",
        "writer_ko": row.get("writer_ko"),
        "story": row.get("story") or "",
        "story_ko": row.get("story_ko"),
        "keyword": row.get("keyword_text") or "",
        "genre": row.get("genre"),
        "biggenre": row.get("biggenre"),
        "general_firstup": format_db_datetime(row.get("general_firstup")),
        "general_lastup": format_db_datetime(row.get("general_lastup")),
        "total_episode_count": row.get("total_episode_count"),
        "global_point": row.get("global_point"),
        "fav_novel_cnt": row.get("fav_novel_cnt"),
        "source_title_input": row.get("source_title_input"),
        "corrected_query": row.get("corrected_query"),
        "selected_candidate": row.get("selected_candidate"),
        "selected_jp_candidate": row.get("selected_jp_candidate"),
        "selected_jp_candidate_kind": row.get("selected_jp_candidate_kind"),
        "raw_downloaded_episode_count": int(row.get("raw_downloaded_episode_count") or 0),
        "translated_episode_count": int(row.get("translated_episode_count") or 0),
        "downloaded_episode_count": int(row.get("downloaded_episode_count") or 0),
        "latest_downloaded_episode_no": row.get("latest_downloaded_episode_no"),
        "translation_job": get_translation_job_state(row["ncode"]),
        "added_at": format_db_datetime(row.get("created_at")),
        "created_at": format_db_datetime(row.get("created_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def fetch_library_novel_rows() -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        ni.ncode,
                        ni.title,
                        ni.translated_title_ko,
                        ni.writer,
                        ni.writer_ko,
                        ni.story,
                        ni.story_ko,
                        ni.keyword_text,
                        ni.genre,
                        ni.biggenre,
                        ni.general_firstup,
                        ni.general_lastup,
                        ni.total_episode_count,
                        ni.global_point,
                        ni.fav_novel_cnt,
                        ni.source_title_input,
                        ni.corrected_query,
                        ni.selected_candidate,
                        ni.selected_jp_candidate,
                        ni.selected_jp_candidate_kind,
                        ni.created_at,
                        ni.updated_at,
                        COUNT(CASE WHEN nc.body IS NOT NULL AND nc.body != '' THEN 1 END) AS raw_downloaded_episode_count,
                        COUNT(CASE WHEN nc.body_translated IS NOT NULL AND nc.body_translated != '' THEN 1 END) AS translated_episode_count,
                        COUNT(nc.id) AS downloaded_episode_count,
                        MAX(nc.episode_no) AS latest_downloaded_episode_no
                    FROM novel_info AS ni
                    LEFT JOIN novel_content AS nc
                        ON nc.ncode = ni.ncode
                    GROUP BY
                        ni.ncode,
                        ni.title,
                        ni.translated_title_ko,
                        ni.writer,
                        ni.writer_ko,
                        ni.story,
                        ni.story_ko,
                        ni.keyword_text,
                        ni.genre,
                        ni.biggenre,
                        ni.general_firstup,
                        ni.general_lastup,
                        ni.total_episode_count,
                        ni.global_point,
                        ni.fav_novel_cnt,
                        ni.source_title_input,
                        ni.corrected_query,
                        ni.selected_candidate,
                        ni.selected_jp_candidate,
                        ni.selected_jp_candidate_kind,
                        ni.created_at,
                        ni.updated_at
                    ORDER BY ni.created_at DESC, ni.ncode DESC
                    """
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_library_novel_by_ncode(ncode: str) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    rows = fetch_library_novel_rows()
    for row in rows:
        if row["ncode"] == normalized_ncode:
            return serialize_library_novel(row)

    raise HTTPException(status_code=404, detail="novel not found")


def fetch_library_novel_info_row_by_ncode(ncode: str) -> dict | None:
    normalized_ncode = normalize_ncode(ncode)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        ncode,
                        title,
                        translated_title_ko,
                        writer,
                        writer_ko,
                        story,
                        story_ko
                    FROM novel_info
                    WHERE ncode = %s
                    LIMIT 1
                    """,
                    (normalized_ncode,),
                )
                return cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_library_novel_detail_by_ncode(ncode: str) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    novel = fetch_library_novel_by_ncode(normalized_ncode)
    term_rows = fetch_translation_term_rows([normalized_ncode])
    return {
        **novel,
        "translation_terms": [serialize_translation_term(row) for row in term_rows],
    }


def serialize_translation_term(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "scope_ncode": row["scope_ncode"],
        "source_jp": row["source_jp"],
        "target_ko": row["target_ko"],
        "notes": row.get("notes"),
        "created_at": format_db_datetime(row.get("created_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def fetch_translation_term_rows(scope_ncodes: list[str]) -> list[dict]:
    if not scope_ncodes:
        return []

    placeholders = ", ".join(["%s"] * len(scope_ncodes))
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT
                        id,
                        scope_ncode,
                        source_jp,
                        target_ko,
                        notes,
                        created_at,
                        updated_at
                    FROM translation_terms
                    WHERE scope_ncode IN ({placeholders})
                    ORDER BY
                        CASE WHEN scope_ncode = 'GLOBAL' THEN 0 ELSE 1 END,
                        CHAR_LENGTH(source_jp) DESC,
                        id ASC
                    """,
                    tuple(scope_ncodes),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_translation_term_pairs(ncode: str) -> list[tuple[str, str]]:
    normalized_ncode = normalize_ncode(ncode)
    rows = fetch_translation_term_rows(["GLOBAL", normalized_ncode])

    resolved_terms: dict[str, str] = {}
    for row in rows:
        source_jp = clean_text(row.get("source_jp") or "")
        target_ko = clean_text(row.get("target_ko") or "")
        if not source_jp or not target_ko:
            continue
        resolved_terms[source_jp] = target_ko

    return sorted(
        resolved_terms.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    )


def apply_translation_term_overrides(
    text: str | None, term_pairs: list[tuple[str, str]]
) -> str | None:
    if text is None:
        return None

    applied_text = text
    for source_jp, target_ko in term_pairs:
        applied_text = applied_text.replace(source_jp, target_ko)

    return applied_text


def build_translation_terms_prompt(
    term_pairs: list[tuple[str, str]], language: str = "ko"
) -> str:
    if not term_pairs:
        return ""

    glossary_lines = "\n".join(
        f"- {source_jp} => {target_ko}" for source_jp, target_ko in term_pairs[:100]
    )
    if language == "en":
        return (
            "\nUse the glossary below first.\n"
            "If the Japanese expression appears in the source, translate it into the specified Korean expression.\n"
            f"{glossary_lines}\n"
        )

    return (
        "\n반드시 아래 용어집을 우선 적용하세요.\n"
        "원문에 아래 일본어 표현이 보이면 지정된 한국어로 번역하세요.\n"
        f"{glossary_lines}\n"
    )


def select_relevant_term_pairs(
    term_pairs: list[tuple[str, str]],
    source_text: str,
    max_terms: int = 20,
    max_prompt_chars: int = 600,
) -> list[tuple[str, str]]:
    if not term_pairs or not source_text:
        return []

    selected: list[tuple[str, str]] = []
    used_prompt_chars = 0

    for source_jp, target_ko in term_pairs:
        if source_jp not in source_text:
            continue

        pair_length = len(source_jp) + len(target_ko) + 8
        if selected and (len(selected) >= max_terms or used_prompt_chars + pair_length > max_prompt_chars):
            break

        selected.append((source_jp, target_ko))
        used_prompt_chars += pair_length

    return selected


def upsert_translation_term(ncode: str, req: TranslationTermUpsertRequest) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    source_jp = clean_text(req.source_jp)
    target_ko = clean_text(req.target_ko)
    if not source_jp:
        raise HTTPException(status_code=400, detail="source_jp is required")
    if not target_ko:
        raise HTTPException(status_code=400, detail="target_ko is required")

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO translation_terms (
                        scope_ncode,
                        source_jp,
                        target_ko,
                        notes
                    ) VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        target_ko = VALUES(target_ko),
                        notes = VALUES(notes)
                    """,
                    (
                        normalized_ncode,
                        source_jp,
                        target_ko,
                        normalize_db_text(req.notes),
                    ),
                )
                cursor.execute(
                    """
                    SELECT
                        id,
                        scope_ncode,
                        source_jp,
                        target_ko,
                        notes,
                        created_at,
                        updated_at
                    FROM translation_terms
                    WHERE scope_ncode = %s
                      AND source_jp = %s
                    LIMIT 1
                    """,
                    (normalized_ncode, source_jp),
                )
                row = cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    if row is None:
        raise HTTPException(status_code=500, detail="translation term save failed")

    return serialize_translation_term(row)


def serialize_library_episode(row: dict) -> dict:
    return {
        "ncode": row["ncode"],
        "episode_no": int(row["episode_no"]),
        "episode_title": row.get("episode_title") or "",
        "episode_title_ko": row.get("episode_title_ko"),
        "episode_url": row.get("episode_url"),
        "body": row.get("body") or "",
        "body_translated": row.get("body_translated"),
        "downloaded_at": format_db_datetime(row.get("downloaded_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def normalize_translate_batch_episode_count(raw_episode_count: int | None) -> int:
    if raw_episode_count is None:
        return 10

    try:
        episode_count = int(raw_episode_count)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="episode_count must be an integer") from exc

    if episode_count < 1:
        raise HTTPException(status_code=400, detail="episode_count must be at least 1")

    if episode_count > TRANSLATE_BATCH_MAX_EPISODES:
        raise HTTPException(
            status_code=400,
            detail=f"episode_count must be at most {TRANSLATE_BATCH_MAX_EPISODES}",
        )

    return episode_count


def normalize_translate_job_episode_count(raw_episode_count: int | None) -> int | None:
    if raw_episode_count is None:
        return None
    return normalize_translate_batch_episode_count(raw_episode_count)


def start_translation_job(ncode: str, req: TranslateJobStartRequest) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    requested_episode_count = normalize_translate_job_episode_count(req.episode_count)
    fetch_library_novel_by_ncode(normalized_ncode)

    active_job_ncode = find_active_translation_job_ncode(exclude_ncode=normalized_ncode)
    if active_job_ncode:
        raise HTTPException(
            status_code=409,
            detail=f"translation job is already running for {active_job_ncode}",
        )

    pending_rows = fetch_untranslated_episode_rows(
        normalized_ncode,
        requested_episode_count or 100000,
    )
    if not pending_rows:
        raise HTTPException(status_code=409, detail="all downloaded episodes are already translated")

    with translation_job_lock:
        existing_job = translation_jobs.get(normalized_ncode)
        if existing_job and existing_job.get("status") in TRANSLATION_JOB_ACTIVE_STATUSES:
            raise HTTPException(status_code=409, detail="translation job is already running")

    stop_event = Event()
    started_at = datetime.now()
    job = {
        "ncode": normalized_ncode,
        "status": "running",
        "requested_episode_count": requested_episode_count,
        "planned_episode_count": len(pending_rows),
        "translated_episode_count": 0,
        "failed_episode_count": 0,
        "current_episode_no": None,
        "last_completed_episode_no": None,
        "last_error": None,
        "stopped_reason": None,
        "started_at": format_refresh_timestamp(started_at),
        "updated_at": format_refresh_timestamp(started_at),
        "finished_at": None,
        "stop_event": stop_event,
    }

    upsert_translation_job_row(
        normalized_ncode,
        status="running",
        requested_episode_count=requested_episode_count,
        planned_episode_count=len(pending_rows),
        translated_episode_count=0,
        failed_episode_count=0,
        current_episode_no=int(pending_rows[0]["episode_no"]) if pending_rows else None,
        last_completed_episode_no=None,
        last_error=None,
        stopped_reason=None,
        started_at=started_at,
        finished_at=None,
        updated_at=started_at,
    )

    with translation_job_lock:
        translation_jobs[normalized_ncode] = job

    def run_translation_job():
        failed_episode_numbers: list[int] = []
        try:
            for row in pending_rows:
                if stop_event.is_set():
                    update_translation_job_state(
                        normalized_ncode,
                        status="stopped",
                        current_episode_no=None,
                        stopped_reason="사용자 중지 요청",
                        finished_at=format_refresh_timestamp(),
                    )
                    return

                episode_no = int(row["episode_no"])
                update_translation_job_state(
                    normalized_ncode,
                    status="running",
                    current_episode_no=episode_no,
                    stopped_reason=None,
                )

                try:
                    translated_episode = translate_saved_episode_row(row, normalized_ncode)
                except HTTPException as exc:
                    failed_episode_numbers.append(episode_no)
                    current_state = get_translation_job_state(normalized_ncode) or {}
                    update_translation_job_state(
                        normalized_ncode,
                        failed_episode_count=int(current_state.get("failed_episode_count") or 0) + 1,
                        last_error=f"{episode_no}편: {exc.detail}",
                    )
                    continue

                current_state = get_translation_job_state(normalized_ncode) or {}
                update_translation_job_state(
                    normalized_ncode,
                    translated_episode_count=int(current_state.get("translated_episode_count") or 0)
                    + 1,
                    current_episode_no=episode_no,
                    last_completed_episode_no=translated_episode["episode_no"],
                    last_error=None,
                )

            final_state = get_translation_job_state(normalized_ncode) or {}
            failed_count = int(final_state.get("failed_episode_count") or 0)
            update_translation_job_state(
                normalized_ncode,
                status="completed_with_failures" if failed_count > 0 else "completed",
                current_episode_no=None,
                stopped_reason=(
                    f"실패 회차 {failed_count}건: {', '.join(str(number) for number in failed_episode_numbers[:20])}"
                    if failed_count > 0
                    else None
                ),
                finished_at=format_refresh_timestamp(),
            )
        finally:
            maybe_start_cached_jp_title_translation_worker()

    thread = Thread(target=run_translation_job, name=f"translate-job-{normalized_ncode}", daemon=True)
    thread.start()

    return get_translation_job_state(normalized_ncode) or {}


def stop_translation_job(ncode: str) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    with translation_job_lock:
        job = translation_jobs.get(normalized_ncode)
        stop_event = job["stop_event"] if job else None

    current_state = get_translation_job_state(normalized_ncode)
    if current_state is None:
        raise HTTPException(status_code=404, detail="translation job not found")
    if current_state.get("status") not in TRANSLATION_JOB_ACTIVE_STATUSES:
        raise HTTPException(status_code=409, detail="translation job is not running")

    update_translation_job_state(
        normalized_ncode,
        status="stopping",
        stopped_reason="사용자 중지 요청",
    )

    if stop_event is not None:
        stop_event.set()
    return get_translation_job_state(normalized_ncode) or {}


def fetch_library_episode_rows(ncode: str) -> list[dict]:
    normalized_ncode = normalize_ncode(ncode)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        ncode,
                        episode_no,
                        episode_title,
                        episode_title_ko,
                        episode_url,
                        body,
                        body_translated,
                        downloaded_at,
                        updated_at
                    FROM novel_content
                    WHERE ncode = %s
                    ORDER BY episode_no ASC
                    """,
                    (normalized_ncode,),
                )
                rows = cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    term_pairs = fetch_translation_term_pairs(normalized_ncode)
    for row in rows:
        row["episode_title_ko"] = apply_korean_post_edit_rules(
            apply_translation_term_overrides(row.get("episode_title_ko"), term_pairs),
            normalized_ncode,
        )
        row["body_translated"] = apply_korean_post_edit_rules(
            apply_translation_term_overrides(row.get("body_translated"), term_pairs),
            normalized_ncode,
        )

    return rows


def fetch_untranslated_episode_rows(ncode: str, episode_count: int) -> list[dict]:
    normalized_ncode = normalize_ncode(ncode)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        ncode,
                        episode_no,
                        episode_title,
                        episode_title_ko,
                        episode_url,
                        body,
                        body_translated,
                        downloaded_at,
                        updated_at
                    FROM novel_content
                    WHERE ncode = %s
                      AND body IS NOT NULL
                      AND body != ''
                      AND (body_translated IS NULL OR body_translated = '')
                    ORDER BY episode_no ASC
                    LIMIT %s
                    """,
                    (normalized_ncode, episode_count),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def upsert_library_novel(req: LibraryNovelUpsertRequest) -> dict:
    title = clean_text(req.title)
    ncode = normalize_ncode(req.ncode)
    writer = clean_text(req.writer or "")
    story = req.story or ""
    if not title:
        raise HTTPException(status_code=400, detail="title is required")

    existing_row = fetch_library_novel_info_row_by_ncode(ncode)
    translated_title_ko, writer_ko, story_ko = resolve_library_novel_metadata_translations(
        title=title,
        writer=writer,
        story=story,
        existing_row=existing_row,
        requested_title_ko=req.translated_title_ko,
        requested_writer_ko=req.writer_ko,
        requested_story_ko=req.story_ko,
        selected_candidate=req.selected_candidate,
    )

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO novel_info (
                        ncode,
                        title,
                        translated_title_ko,
                        writer,
                        writer_ko,
                        story,
                        story_ko,
                        keyword_text,
                        genre,
                        biggenre,
                        total_episode_count,
                        general_firstup,
                        general_lastup,
                        global_point,
                        fav_novel_cnt,
                        source_title_input,
                        corrected_query,
                        selected_candidate,
                        selected_jp_candidate,
                        selected_jp_candidate_kind
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    ON DUPLICATE KEY UPDATE
                        title = VALUES(title),
                        translated_title_ko = VALUES(translated_title_ko),
                        writer = VALUES(writer),
                        writer_ko = VALUES(writer_ko),
                        story = VALUES(story),
                        story_ko = VALUES(story_ko),
                        keyword_text = VALUES(keyword_text),
                        genre = VALUES(genre),
                        biggenre = VALUES(biggenre),
                        total_episode_count = VALUES(total_episode_count),
                        general_firstup = VALUES(general_firstup),
                        general_lastup = VALUES(general_lastup),
                        global_point = VALUES(global_point),
                        fav_novel_cnt = VALUES(fav_novel_cnt),
                        source_title_input = VALUES(source_title_input),
                        corrected_query = VALUES(corrected_query),
                        selected_candidate = VALUES(selected_candidate),
                        selected_jp_candidate = VALUES(selected_jp_candidate),
                        selected_jp_candidate_kind = VALUES(selected_jp_candidate_kind)
                    """
                    ,
                    (
                        ncode,
                        title,
                        translated_title_ko,
                        writer,
                        writer_ko,
                        story,
                        story_ko,
                        clean_text(req.keyword or ""),
                        req.genre,
                        req.biggenre,
                        req.general_all_no,
                        normalize_db_text(req.general_firstup),
                        normalize_db_text(req.general_lastup),
                        req.global_point,
                        req.fav_novel_cnt,
                        normalize_db_text(req.source_title_input),
                        normalize_db_text(req.corrected_query),
                        normalize_db_text(req.selected_candidate),
                        normalize_db_text(req.selected_jp_candidate),
                        normalize_db_text(req.selected_jp_candidate_kind),
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    return fetch_library_novel_by_ncode(ncode)


def ask_jp_title_candidates(normalized_ko: str, raw_hits: list[RawHit] | None = None) -> dict:
    evidence_candidates = extract_japanese_title_candidates_from_raw_hits(raw_hits)
    evidence_keywords = extract_japanese_keywords_from_evidence(evidence_candidates)

    if evidence_candidates:
        romaji_candidates = romanize_japanese_candidates_to_romaji(
            evidence_candidates + evidence_keywords
        )
        return {
            "normalized_ko": normalized_ko,
            "candidates_jp": evidence_candidates[:3],
            "keyword_candidates_jp": evidence_keywords[:6],
            "romaji_candidates_jp": romaji_candidates[:12],
        }

    evidence_block = (
        "\n".join(f"- {candidate}" for candidate in evidence_candidates[:8])
        if evidence_candidates
        else "- 없음"
    )
    prompt = f"""
당신의 역할은 일본 웹소설 검색용 제목/키워드 후보 생성기입니다.

입력된 한국어 제목을 보고
실존할 가능성이 높은 일본어 웹소설 제목 후보와
소설가가 되자 검색에 바로 넣을 수 있는 일본어 핵심 키워드 후보를 생성하세요.

검색 근거로 웹검색에서 직접 발견된 일본어 문자열도 함께 주어집니다.
근거에 실존 작품명처럼 보이는 일본어 제목이 있으면 임의 번역보다 그 문자열을 우선하세요.

중요 규칙:
- 제목 후보는 최대 3개까지만 출력하세요.
- 키워드 후보는 최대 6개까지만 출력하세요.
- 제목 후보는 작품 제목처럼 보이는 문자열만 출력하세요.
- 입력이 작품 전체 제목이 아니라 짧은 설정어/핵심어처럼 보이면 title 배열은 비우고 keyword 배열만 채우세요.
- 잘 모르겠으면 긴 제목을 지어내지 말고 title 배열을 비워도 됩니다.
- 대신 검색 적중에 유효한 고유 표현, 복합어, 짧은 검색 구문은 최대한 뽑으세요.
- 키워드 후보는 소설가가 되자 API의 word 파라미터에 넣는 검색어라고 생각하세요.
- 키워드 후보는 공백으로 AND 검색될 수 있으므로, 한 항목 안에는 1~3개의 핵심 표현만 넣으세요.
- 키워드 후보는 설명문이 아니라 명사구 중심의 검색어만 출력하세요.
- 입력 제목에 없는 설정을 멋대로 추가하지 마세요.
- 특히 "転生", "転移", "異世界", "学園", "チート", "魔法" 같은 단어는 입력에서 강하게 시사되지 않으면 절대 추가하지 마세요.
- 전체 제목을 확신할 수 없으면 긴 문장형 제목을 만들지 말고, 고유 표현 위주의 키워드만 출력하세요.
- 한국어 제목의 핵심 명사구를 일본어 검색어로 최대한 직접 대응시키세요.
- 예를 들어 "상태 이상 스킬"은 "状態異常スキル"처럼, "폐급"은 "ハズレ枠" 또는 "ハズレ"처럼 검색될 가능성이 높은 표현을 우선 고려하세요.
- "異世界", "転生", "最強", "スキル" 같은 일반 단어 단독 출력 금지
- 검색 근거에 이미 일본어 제목이 있으면, 의미를 바꾸거나 멋대로 고쳐 쓰지 말고 정확히 복사하세요.
- 한국어 출력 금지
- 설명 금지
- 반드시 JSON만 출력하세요.

형식:
{{
  "normalized_ko": "정규화된 한국어 제목",
  "candidates_jp": ["제목후보1", "제목후보2", "제목후보3"],
  "keyword_candidates_jp": [
    "검색용 키워드1",
    "검색용 키워드2",
    "검색용 키워드3"
  ]
}}

입력:
{normalized_ko}

검색 근거에서 추출한 일본어 문자열:
{evidence_block}
""".strip()

    try:
        response_text = request_ollama_response_text(prompt, timeout=60)
        parsed = extract_json_payload(response_text)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="invalid ollama response payload") from exc

    candidates = parsed.get("candidates_jp", [])
    keyword_candidates = parsed.get("keyword_candidates_jp", [])
    if not isinstance(candidates, list):
        candidates = []
    if not isinstance(keyword_candidates, list):
        keyword_candidates = []

    normalized_keywords = []
    for item in keyword_candidates:
        cleaned = clean_text(str(item))
        if not cleaned:
            continue
        if cleaned in JP_GENERIC_KEYWORD_BLOCKLIST:
            continue
        normalized_keywords.append(cleaned)

    filtered_generated_candidates = filter_generated_title_candidates(
        normalized_ko,
        [clean_text(str(item)) for item in candidates],
        has_evidence_candidates=bool(evidence_candidates),
    )
    merged_candidates = dedupe_keep_order(evidence_candidates + filtered_generated_candidates)[:3]
    merged_keywords = dedupe_keep_order(normalized_keywords)[:6]
    romaji_candidates = romanize_japanese_candidates_to_romaji(
        merged_candidates + merged_keywords
    )

    return {
        "normalized_ko": normalized_ko,
        "candidates_jp": merged_candidates,
        "keyword_candidates_jp": merged_keywords,
        "romaji_candidates_jp": romaji_candidates[:12],
    }


def translate_jp_titles_to_ko(titles: list[str]) -> dict:
    cleaned_titles = dedupe_keep_order(titles)
    if not cleaned_titles:
        return {"items": []}

    prompt = f"""
당신의 역할은 일본 웹소설 제목을 한국어 제목으로 옮기는 번역기입니다.

규칙:
- 입력된 일본어 제목만 번역하세요.
- 설명, 주석, 해설 없이 번역 결과만 출력하세요.
- 제목 느낌을 유지한 자연스러운 한국어로 번역하세요.
- 고유명사와 인명은 불필요하게 바꾸지 마세요.
- 특수기호 【】, 「」, 『』가 제목 일부면 의미를 살려 유지해도 됩니다.
- 잘 모르겠으면 원문의 핵심 의미를 기준으로 직역에 가깝게 번역하세요.
- 반드시 JSON만 출력하세요.

형식:
{{
  "items": [
    {{
      "title_jp": "일본어 제목",
      "title_ko": "한국어 번역 제목"
    }}
  ]
}}

입력 제목 목록:
{json.dumps(cleaned_titles, ensure_ascii=False)}
""".strip()

    try:
        response_text = request_ollama_response_text(prompt, timeout=90)
        parsed = extract_json_payload(response_text)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="invalid ollama response payload") from exc

    raw_items = parsed.get("items", [])
    if not isinstance(raw_items, list):
        raw_items = []

    translated_by_title: dict[str, str | None] = {}
    for item in raw_items:
        if not isinstance(item, dict):
            continue

        title_jp = clean_text(str(item.get("title_jp", "")))
        if not title_jp:
            continue

        title_ko = clean_text(str(item.get("title_ko", ""))) if item.get("title_ko") else None
        translated_by_title[title_jp] = title_ko or None

    return {
        "items": [
            {
                "title_jp": title,
                "title_ko": translated_by_title.get(title),
            }
            for title in cleaned_titles
        ]
    }


def strip_llm_response_text(text: str) -> str:
    text = text.strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"^```(?:json|text)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def request_ollama_response_text(
    prompt: str,
    timeout: int = 90,
    options: dict | None = None,
    think: bool | None = None,
    raw: bool = False,
    response_format: dict | str | None = None,
) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
    }
    if options:
        payload["options"] = options
    if think is not None:
        payload["think"] = think
    if raw:
        payload["raw"] = True
    if response_format is not None:
        payload["format"] = response_format

    if OLLAMA_RELEASE_OCR_RESOURCES_BEFORE_REQUEST:
        release_manga_ocr_resources()
        release_idle_manga_ocr_lane_workers()

    request_timeout = (OLLAMA_CONNECT_TIMEOUT_SECONDS, timeout)

    try:
        response = requests.post(
            OLLAMA_GENERATE_URL,
            json=payload,
            timeout=request_timeout,
        )
        response.raise_for_status()
    except requests.ReadTimeout as exc:
        if OLLAMA_RELEASE_OCR_RESOURCES_BEFORE_REQUEST:
            release_manga_ocr_resources()
            release_idle_manga_ocr_lane_workers()

        retry_timeout = (
            OLLAMA_CONNECT_TIMEOUT_SECONDS,
            timeout + OLLAMA_TIMEOUT_RETRY_EXTRA_SECONDS,
        )
        try:
            response = requests.post(
                OLLAMA_GENERATE_URL,
                json=payload,
                timeout=retry_timeout,
            )
            response.raise_for_status()
        except requests.RequestException as retry_exc:
            raise HTTPException(
                status_code=502,
                detail=f"ollama request failed: {retry_exc}",
            ) from retry_exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"ollama request failed: {exc}") from exc

    try:
        result = response.json()
        response_text = str(result["response"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="invalid ollama response payload") from exc

    return strip_llm_response_text(response_text)


def request_openrouter_response_text(
    prompt: str,
    *,
    model: str | None = None,
    timeout: int = OPENROUTER_TRANSLATION_TIMEOUT_SECONDS,
    temperature: float = 0.05,
) -> str:
    if not OPENROUTER_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="OpenRouter API key is not configured.",
        )

    payload = {
        "model": (model or OPENROUTER_MODEL).strip() or OPENROUTER_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
        "temperature": temperature,
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": OPENROUTER_SITE_URL,
        "X-OpenRouter-Title": OPENROUTER_SITE_NAME,
    }
    request_timeout = (OPENROUTER_CONNECT_TIMEOUT_SECONDS, timeout)

    try:
        response = requests.post(
            OPENROUTER_CHAT_COMPLETIONS_URL,
            json=payload,
            headers=headers,
            timeout=request_timeout,
        )
        response.raise_for_status()
    except requests.HTTPError as exc:
        response = exc.response
        status_code = 502
        detail = f"openrouter request failed: {exc}"
        if response is not None:
            if response.status_code in {400, 401, 403, 404, 409, 429}:
                status_code = response.status_code
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if isinstance(payload, dict):
                error_payload = payload.get("error")
                if isinstance(error_payload, dict):
                    detail = str(error_payload.get("message") or detail)
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"openrouter request failed: {exc}") from exc

    try:
        result = response.json()
        choices = result.get("choices") or []
        message = choices[0].get("message") if choices else None
        response_text = message.get("content") if isinstance(message, dict) else None
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise HTTPException(status_code=502, detail="invalid OpenRouter response payload") from exc

    if not isinstance(response_text, str):
        raise HTTPException(status_code=502, detail="invalid OpenRouter response payload")

    return strip_llm_response_text(response_text)


def normalize_translated_title_output(text: str | None) -> str | None:
    if text is None:
        return None

    normalized = text.strip()
    normalized = normalized.replace("**", "")
    normalized = normalized.replace("__", "")
    normalized = re.sub(r"^#+\s*", "", normalized)
    normalized = re.sub(r"\s*[-=]{3,}\s*", " ", normalized)
    normalized = clean_text(normalized)
    if not normalized:
        return None

    repeated_token_run = re.search(r"([가-힣A-Za-z0-9]{2,})(?:\s+\1){3,}", normalized)
    if repeated_token_run:
        print(
            "warning: rejected suspicious translated title output "
            f"(repeated token run '{repeated_token_run.group(1)}'): {normalized}"
        )
        return None

    token_matches = re.findall(r"[가-힣A-Za-z0-9]{2,}", normalized)
    if len(token_matches) >= 8:
        token_counts = Counter(token_matches)
        repeated_token, repeated_count = max(
            token_counts.items(),
            key=lambda item: item[1],
            default=("", 0),
        )
        if repeated_token and repeated_count >= 5 and repeated_count / len(token_matches) >= 0.35:
            print(
                "warning: rejected suspicious translated title output "
                f"(repeated token '{repeated_token}'): {normalized}"
            )
            return None

    compact = re.sub(r"\s+", "", normalized)
    if len(compact) >= 20:
        for unit_length in range(2, min(18, len(compact) // 3 + 1)):
            repeated_chunk_pattern = re.compile(rf"(.{{{unit_length}}})(?:\1){{3,}}")
            if repeated_chunk_pattern.search(compact):
                print(
                    "warning: rejected suspicious translated title output "
                    f"(repeated chunk length={unit_length}): {normalized}"
                )
                return None

    return normalized


def normalize_translated_story_output(text: str | None) -> str | None:
    if text is None:
        return None

    normalized = text.strip()
    normalized = normalized.replace("**", "")
    normalized = normalized.replace("__", "")
    normalized = re.sub(r"^#+\s*", "", normalized, flags=re.MULTILINE)
    normalized = re.sub(r"(?m)^\s*번역\s*[:：]\s*", "", normalized)
    normalized = re.sub(r"(?m)^\s*Translation\s*:\s*", "", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    normalized = clean_text(normalized)
    return normalized or None


def normalize_translated_body_output(text: str) -> str:
    normalized = text.strip()
    normalized = normalized.replace("**", "")
    normalized = normalized.replace("__", "")
    normalized = re.sub(r"(?m)^\s*---+\s*$", "", normalized)
    normalized = re.sub(r"(?m)^\s*문서 내용:\s*$", "", normalized)
    normalized = re.sub(r"(?m)^\s*제\s*\d+\s*(?:장|회|화)\s*[:：].*$", "", normalized)
    normalized = re.sub(r"(?m)^\s*第\s*\d+\s*(?:章|話)\s*[:：].*$", "", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def finalize_translated_body_output(
    translated_text: str,
    term_pairs: list[tuple[str, str]] | None = None,
    ncode: str | None = None,
) -> str:
    normalized_text = normalize_translated_body_output(translated_text)
    return (
        apply_korean_post_edit_rules(
            apply_translation_term_overrides(normalized_text, term_pairs or []),
            ncode,
        )
        or ""
    )


def count_hangul_characters(text: str) -> int:
    return len(re.findall(r"[가-힣]", text))


def count_cjk_han_characters(text: str) -> int:
    return len(re.findall(r"[一-龥]", text))


def should_retry_korean_output_repair(text: str) -> bool:
    if not text:
        return False

    hangul_count = count_hangul_characters(text)
    cjk_han_count = count_cjk_han_characters(text)

    if cjk_han_count >= 24 and cjk_han_count > hangul_count:
        return True

    return looks_like_hallucinated_translation(text)


def looks_like_hallucinated_translation(text: str) -> bool:
    suspicious_patterns = [
        r"\*\*",
        r"(?m)^\s*문서 내용:\s*$",
        r"(?m)^\s*제\s*\d+\s*(?:장|회|화)\s*[:：]",
        r"(?m)^\s*第\s*\d+\s*(?:章|話)\s*[:：]",
        r"(?m)^\s*---+\s*$",
        r"(?im)^\s*(Title|Current Chunk|Main Text Translation)\s*:",
        r"이전의 내용을 바탕으로",
        r"다음 회 예고",
        r"필요하시면",
    ]
    for pattern in suspicious_patterns:
        if re.search(pattern, text):
            return True

    japanese_chars = re.findall(r"[ぁ-ゔァ-ヴ一-龥]", text)
    visible_letters = re.findall(r"[가-힣ぁ-ゔァ-ヴ一-龥A-Za-z]", text)
    japanese_ratio = len(japanese_chars) / max(len(visible_letters), 1)
    if len(japanese_chars) >= 48 and japanese_ratio >= 0.40:
        return True

    latin_letters = re.findall(r"[A-Za-z]", text)
    latin_ratio = len(latin_letters) / max(len(visible_letters), 1)
    if len(latin_letters) >= 80 and latin_ratio >= 0.50:
        return True

    return False


def build_episode_body_translation_prompt(
    body_chunk_jp: str,
    glossary_prompt: str,
    language: str = "ko",
) -> str:
    if language == "en":
        return f"""
You are a professional translator that translates a chunk of Japanese web novel prose into Korean.

Rules:
- The input is only one isolated chunk, not the full episode.
- Translate only the given chunk.
- Output Korean only.
- Do not output Chinese, Japanese, kana, hanja-heavy sentences, English labels, explanations, summaries, headings, numbering, or markdown.
- Do not continue the story, infer missing context, or add any text not present in the source.
- Preserve paragraph order and paragraph count as much as possible.
- Translate dialogue into natural Korean, but keep the meaning.
- Translate narration naturally, but do not summarize or rewrite.
- Transliterate names and proper nouns phonetically unless the glossary specifies otherwise.
- Do not leave Japanese source text untranslated.
- When uncertain, stay literal and conservative.
- Do not omit any lines from the source.
{glossary_prompt}

Japanese source:
{body_chunk_jp}
""".strip()

    return f"""
당신의 역할은 일본 웹소설 원문 일부를 한국어로 정확하게 번역하는 전문 번역기입니다.

규칙:
- 아래 입력은 전체 회차가 아니라 독립된 원문 일부입니다.
- 입력된 부분만 번역하세요.
- 앞뒤 내용을 추측하거나 이어서 쓰지 마세요.
- 다음 부분, 이전 부분, 1/3, 2/3, 회차 제목, 다음 회 예고 같은 표현을 쓰지 마세요.
- 원문에 없는 문장, 설정, 해설, 요약, 소제목, 장 제목, 문서 제목, 번호, 마크다운을 절대 추가하지 마세요.
- 번역문만 출력하세요.
- 출력은 반드시 한국어만 사용하세요.
- 영어 제목, 영어 레이블, 영어 해설, 영어 문장 금지
- 문단 순서와 문단 개수를 최대한 유지하세요.
- 대사는 자연스러운 한국어로 옮기되 의미를 바꾸지 마세요.
- 서술문은 자연스럽게 옮기되 요약하거나 재구성하지 마세요.
- 고유명사와 인명은 음역 위주로 처리하세요.
- 일본어 원문을 그대로 남기지 마세요.
- 애매하면 보수적으로 직역하세요.
- 원문을 생략하지 마세요.
{glossary_prompt}

원문:
{body_chunk_jp}
""".strip()


def request_episode_body_translation_text(
    body_chunk_jp: str,
    term_pairs: list[tuple[str, str]] | None = None,
    prompt_language: str = "ko",
) -> str:
    relevant_term_pairs = select_relevant_term_pairs(term_pairs or [], body_chunk_jp)
    glossary_prompt = build_translation_terms_prompt(
        relevant_term_pairs,
        language=prompt_language,
    )
    prompt = build_episode_body_translation_prompt(
        body_chunk_jp,
        glossary_prompt,
        language=prompt_language,
    )
    return request_ollama_response_text(
        prompt,
        timeout=300,
        think=False,
        options={
            "temperature": 0,
            "top_p": 0.3,
            "num_predict": 2048,
        },
    )


def repair_translated_body_output_to_korean(
    translated_text: str,
    term_pairs: list[tuple[str, str]] | None = None,
    ncode: str | None = None,
) -> str:
    relevant_term_pairs = select_relevant_term_pairs(term_pairs or [], translated_text)
    glossary_prompt = build_translation_terms_prompt(relevant_term_pairs, language="en")
    prompt = f"""
You are a Korean text repair assistant.

Rules:
- The input is supposed to be Korean translation text, but it may contain Chinese, Japanese, hanja, broken characters, or corrupted mixed-script phrases.
- Rewrite the whole input into natural Korean only without changing the meaning.
- Output Korean only.
- Do not leave Chinese, Japanese, kana, or hanja-heavy source fragments in the result.
- No explanations, no summaries, no headings, no markdown, no numbering.
- Preserve paragraph order and paragraph count as much as possible.
- Do not add any information that is not already present.
- Output only the repaired Korean text.

Example 1
Input: 她沿着来时的路返回去了。
Output: 그녀는 왔던 길을 따라 돌아갔다.

Example 2
Input: 高冈姐妹的身影已经看不见了。
Output: 타카오 자매의 모습은 이미 보이지 않았다.

Example 3
Input: 키리하라集团的人。
Output: 키리하라 그룹 사람들.

{glossary_prompt}

Input:
{translated_text}
""".strip()

    repaired_text = request_ollama_response_text(
        prompt,
        timeout=180,
        think=False,
        options={
            "temperature": 0,
            "top_p": 0.3,
            "num_predict": 2048,
        },
    )
    normalized_repaired_text = normalize_translated_body_output(repaired_text)
    return (
        apply_korean_post_edit_rules(
            apply_translation_term_overrides(normalized_repaired_text, relevant_term_pairs),
            ncode,
        )
        or ""
    )


def translate_episode_body_chunk_via_subchunks(
    episode_title_jp: str,
    body_chunk_jp: str,
    chunk_index: int,
    total_chunks: int,
    term_pairs: list[tuple[str, str]] | None = None,
    ncode: str | None = None,
) -> str:
    subchunk_max_chars = max(700, min(1200, len(body_chunk_jp) // 2))
    subchunks = split_text_into_translation_chunks(body_chunk_jp, subchunk_max_chars)
    if len(subchunks) <= 1:
        raise HTTPException(status_code=502, detail="suspicious translated output")

    translated_subchunks = [
        translate_episode_body_chunk_to_ko(
            episode_title_jp=episode_title_jp,
            body_chunk_jp=subchunk,
            chunk_index=subchunk_index,
            total_chunks=len(subchunks),
            term_pairs=term_pairs,
            ncode=ncode,
            allow_subchunk_fallback=False,
        )
        for subchunk_index, subchunk in enumerate(subchunks)
    ]

    merged_text = "\n\n".join(part.strip() for part in translated_subchunks if part.strip()).strip()
    if not merged_text:
        raise HTTPException(status_code=502, detail="empty episode translation result")
    if looks_like_hallucinated_translation(merged_text):
        raise HTTPException(status_code=502, detail="suspicious translated output")
    return merged_text


def split_large_text_piece(text: str, max_chars: int) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    sentences = re.split(r"(?<=[。！？!?])\s*", text)
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        candidate = f"{current}{sentence}" if current else sentence
        if current and len(candidate) > max_chars:
            chunks.append(current)
            current = sentence
            continue

        if not current and len(sentence) > max_chars:
            for idx in range(0, len(sentence), max_chars):
                chunks.append(sentence[idx : idx + max_chars])
            current = ""
            continue

        current = candidate

    if current:
        chunks.append(current)

    return chunks


def split_text_into_translation_chunks(text: str, max_chars: int) -> list[str]:
    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    if not paragraphs:
        return []

    chunks: list[str] = []
    current_parts: list[str] = []
    current_length = 0

    def flush_current():
        nonlocal current_parts, current_length
        if current_parts:
            chunks.append("\n\n".join(current_parts).strip())
            current_parts = []
            current_length = 0

    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            flush_current()
            chunks.extend(split_large_text_piece(paragraph, max_chars))
            continue

        additional_length = len(paragraph) + (2 if current_parts else 0)
        if current_parts and current_length + additional_length > max_chars:
            flush_current()

        current_parts.append(paragraph)
        current_length += len(paragraph) + (2 if len(current_parts) > 1 else 0)

    flush_current()
    return chunks


def translate_episode_title_to_ko(
    episode_title_jp: str,
    term_pairs: list[tuple[str, str]] | None = None,
    ncode: str | None = None,
) -> str | None:
    relevant_term_pairs = select_relevant_term_pairs(term_pairs or [], episode_title_jp)
    glossary_prompt = build_translation_terms_prompt(relevant_term_pairs)
    prompt = f"""
당신의 역할은 일본 웹소설 회차 제목을 한국어로 정확하게 번역하는 번역기입니다.

규칙:
- 입력된 회차 제목만 번역하세요.
- 설명, 해설, 주석 금지
- 제목 한 줄만 출력하세요.
- 출력은 반드시 한국어만 사용하세요.
- 영어 금지
- 없는 단어를 추가하지 마세요.
- 마크다운, 굵게, 기호 장식, 번호, 소제목 금지
- 고유명사와 인명은 과하게 의역하지 마세요.
- 자연스럽게 옮기되 의미를 먼저 보존하세요.
{glossary_prompt}

입력:
{episode_title_jp}
""".strip()

    translated_title = request_ollama_response_text(
        prompt,
        timeout=120,
        think=False,
        options={
            "temperature": 0.15,
            "top_p": 0.9,
            "num_predict": 128,
        },
    )
    return apply_korean_post_edit_rules(
        apply_translation_term_overrides(
            normalize_translated_title_output(translated_title),
            relevant_term_pairs,
        ),
        ncode,
    )


def translate_novel_writer_to_ko(writer_jp: str) -> str | None:
    writer_jp = clean_text(writer_jp)
    if not writer_jp:
        return None

    prompt = f"""
You are a translator that converts a Japanese author name into Korean.

Rules:
- Output only the Korean author name.
- Prefer phonetic transliteration for Japanese names.
- Do not add labels, explanations, parentheses, or markdown.
- Keep pen names concise.

Japanese author name:
{writer_jp}
""".strip()

    translated_writer = request_ollama_response_text(
        prompt,
        timeout=90,
        think=False,
        options={
            "temperature": 0.1,
            "top_p": 0.8,
            "num_predict": 64,
        },
    )
    return normalize_translated_title_output(translated_writer)


def translate_novel_story_to_ko(story_jp: str, title_jp: str | None = None) -> str | None:
    story_jp = (story_jp or "").strip()
    if not story_jp:
        return None

    title_context = f"\nTitle: {title_jp}" if title_jp else ""
    prompt = f"""
You are a professional translator that translates a Japanese web novel synopsis into Korean.

Rules:
- Translate only the synopsis into Korean.
- Output Korean only.
- Do not output Chinese, Japanese, explanations, headings, summaries about the summary, or markdown.
- Keep paragraph structure when possible.
- Preserve meaning first.
- Do not invent details that are not in the source.

{title_context}

Japanese synopsis:
{story_jp}
""".strip()

    translated_story = request_ollama_response_text(
        prompt,
        timeout=180,
        think=False,
        options={
            "temperature": 0.15,
            "top_p": 0.8,
            "num_predict": 1200,
        },
    )
    return normalize_translated_story_output(translated_story)


def resolve_library_novel_metadata_translations(
    *,
    title: str,
    writer: str,
    story: str,
    existing_row: dict | None = None,
    requested_title_ko: str | None = None,
    requested_writer_ko: str | None = None,
    requested_story_ko: str | None = None,
    selected_candidate: str | None = None,
) -> tuple[str | None, str | None, str | None]:
    existing_row = existing_row or {}
    title_ko = normalize_db_text(requested_title_ko) or normalize_db_text(selected_candidate)
    writer_ko = normalize_db_text(requested_writer_ko)
    story_ko = normalize_db_text(requested_story_ko)

    existing_title = clean_text(existing_row.get("title") or "")
    existing_writer = clean_text(existing_row.get("writer") or "")
    existing_story = (existing_row.get("story") or "").strip()

    if not title_ko:
        if existing_title == title and existing_row.get("translated_title_ko"):
            title_ko = normalize_db_text(existing_row.get("translated_title_ko"))
        else:
            title_translation = translate_jp_titles_to_ko([title]).get("items", [])
            first_item = title_translation[0] if title_translation else None
            title_ko = normalize_db_text(first_item.get("title_ko")) if first_item else None

    if writer:
        if not writer_ko:
            if existing_writer == writer and existing_row.get("writer_ko"):
                writer_ko = normalize_db_text(existing_row.get("writer_ko"))
            else:
                writer_ko = normalize_db_text(translate_novel_writer_to_ko(writer))

    if story:
        if not story_ko:
            if existing_story == story and existing_row.get("story_ko"):
                story_ko = normalize_db_text(existing_row.get("story_ko"))
            else:
                story_ko = normalize_db_text(translate_novel_story_to_ko(story, title_jp=title))

    return title_ko, writer_ko, story_ko


def translate_manga_summary_to_ko(
    summary_text: str,
    *,
    title: str | None = None,
    title_ko: str | None = None,
) -> str | None:
    summary_text = (summary_text or "").strip()
    if not summary_text:
        return None

    if contains_korean_text(summary_text) and not contains_japanese_text(summary_text):
        return normalize_translated_story_output(summary_text)

    context_lines = []
    if title:
        context_lines.append(f"Original title: {title}")
    if title_ko:
        context_lines.append(f"Korean title: {title_ko}")
    title_context = "\n".join(context_lines)

    prompt = f"""
You are a professional translator that translates a manga synopsis or summary into Korean.

Rules:
- The source may be Japanese or English.
- Translate only the synopsis into Korean.
- Output Korean only.
- Do not output Chinese, Japanese, explanations, headings, labels, or markdown.
- Preserve meaning first.
- Keep proper nouns and work-specific terminology consistent.
- Do not invent details that are not present in the source.

{title_context}

Source synopsis:
{summary_text}
""".strip()

    translated_summary = request_ollama_response_text(
        prompt,
        timeout=180,
        think=False,
        options={
            "temperature": 0.15,
            "top_p": 0.8,
            "num_predict": 1200,
        },
    )
    return normalize_translated_story_output(translated_summary)


def chunk_manga_ocr_block_rows(
    block_rows: list[dict],
    *,
    max_items: int = 40,
    max_chars: int = 2200,
) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    current_chunk: list[dict] = []
    current_chars = 0

    for row in block_rows:
        source_text = normalize_db_text(row.get("text_original"))
        if not source_text:
            continue

        item_char_count = len(source_text)
        if current_chunk and (
            len(current_chunk) >= max_items or current_chars + item_char_count > max_chars
        ):
            chunks.append(current_chunk)
            current_chunk = []
            current_chars = 0

        current_chunk.append(row)
        current_chars += item_char_count

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def should_passthrough_manga_ocr_text(source_text: str) -> bool:
    compact_text = re.sub(r"\s+", "", source_text)
    normalized_compact_text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", source_text))

    if contains_korean_text(source_text) and not contains_japanese_text(source_text):
        return True

    if re.fullmatch(
        r"[\s\.\.．・…‥ー〜～\-―—_=+~!?！？、,，。·:：;；/\\'\"“”‘’"
        r"（）()\[\]{}<>「」『』【】0-9０-９]+",
        source_text,
    ):
        return True

    if (
        normalized_compact_text
        and len(normalized_compact_text) <= 4
        and not contains_japanese_text(normalized_compact_text)
        and not contains_korean_text(normalized_compact_text)
        and all(unicodedata.category(character).startswith(("P", "S")) for character in normalized_compact_text)
    ):
        return True

    if compact_text and re.fullmatch(r"[0-9０-９]+(?:[./:,-][0-9０-９]+)*", compact_text):
        return True

    if compact_text and len(compact_text) <= 2 and re.fullmatch(r"[ぁ-ゖァ-ヺー〜～っッ]+", compact_text):
        return True

    if compact_text and len(compact_text) <= 2 and re.fullmatch(r"[A-Za-z]+", compact_text):
        return True

    normalized_ascii_compact = normalized_compact_text
    if (
        normalized_ascii_compact
        and not contains_japanese_text(normalized_ascii_compact)
        and not contains_korean_text(normalized_ascii_compact)
        and re.fullmatch(
            r"[A-Za-z0-9:/?#[\]@!$&'()*+,;=._%~\-]+",
            normalized_ascii_compact,
        )
        and re.search(
            r"(https?|www|mailto|ftp|\.com\b|\.net\b|\.org\b|\.jp\b|:/|//)",
            normalized_ascii_compact,
            re.IGNORECASE,
        )
    ):
        return True

    return False


def is_manga_ocr_translation_skip_text(text: str | None) -> bool:
    return normalize_db_text(text) == MANGA_OCR_TRANSLATION_SKIP_SENTINEL


def normalize_visible_manga_ocr_translation_text(text: str | None) -> str | None:
    normalized = normalize_db_text(text)
    if normalized == MANGA_OCR_TRANSLATION_SKIP_SENTINEL:
        return None
    return normalized


def is_effectively_translated_manga_ocr_block(
    source_text: str | None,
    translated_text: str | None,
) -> bool:
    normalized_source = normalize_db_text(source_text)
    if not normalized_source:
        return False

    if is_manga_ocr_translation_skip_text(translated_text):
        return True

    normalized_translated = normalize_db_text(translated_text)
    if normalized_translated:
        return True

    return should_passthrough_manga_ocr_text(normalized_source)


def parse_manga_ocr_translation_output(
    raw_text: str,
    *,
    allowed_block_ids: set[int],
) -> dict[int, str | None]:
    cleaned_text = strip_llm_response_text(raw_text)
    translated_by_id: dict[int, str | None] = {}

    line_matches = list(re.finditer(r"(\d+)\s*[|\t:]\s*", cleaned_text))
    for index, match in enumerate(line_matches):
        block_id = int(match.group(1))
        if block_id not in allowed_block_ids:
            continue

        text_start = match.end()
        text_end = line_matches[index + 1].start() if index + 1 < len(line_matches) else len(cleaned_text)
        text_ko_raw = cleaned_text[text_start:text_end].strip()
        if text_ko_raw.lower() in {"", "null", "none", "(null)", "[null]", "<null>"}:
            translated_by_id[block_id] = MANGA_OCR_TRANSLATION_SKIP_SENTINEL
            continue

        if len(text_ko_raw) >= 2 and text_ko_raw[0] == text_ko_raw[-1] and text_ko_raw[0] in {'"', "'"}:
            text_ko_raw = text_ko_raw[1:-1]

        text_ko_raw = text_ko_raw.replace("\\n", "\n").replace("\\t", "\t").replace('\\"', '"')
        translated_by_id[block_id] = normalize_translated_story_output(text_ko_raw)

    if translated_by_id:
        return translated_by_id

    try:
        parsed_json = extract_json_payload(cleaned_text)
    except ValueError:
        return {}

    raw_items = parsed_json.get("items", []) if isinstance(parsed_json, dict) else []
    if not isinstance(raw_items, list):
        return {}

    for item in raw_items:
        if not isinstance(item, dict):
            continue

        try:
            block_id = int(item.get("block_id"))
        except (TypeError, ValueError):
            continue

        if block_id not in allowed_block_ids:
            continue

        if "text_ko" not in item:
            continue

        raw_text_ko = item.get("text_ko")
        text_ko = normalize_db_text(str(raw_text_ko)) if raw_text_ko is not None else None
        if text_ko is None or text_ko.lower() in {"null", "none", "(null)", "[null]", "<null>"}:
            translated_by_id[block_id] = MANGA_OCR_TRANSLATION_SKIP_SENTINEL
            continue

        translated_by_id[block_id] = normalize_translated_story_output(text_ko)

    return translated_by_id


def should_render_manga_translation_text(text: str | None) -> bool:
    normalized = normalize_visible_manga_ocr_translation_text(text)
    if not normalized:
        return False

    if re.fullmatch(
        r"[\s\.\.．・…‥ー〜～\-―—_=+~!?！？、,，。·:：;；/\\'\"“”‘’"
        r"（）()\[\]{}<>「」『』【】0-9０-９]+",
        normalized,
    ):
        return False

    return True


def wrap_manga_render_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font,
    max_width: int,
) -> list[str]:
    normalized_text = normalize_db_text(text) or ""
    if not normalized_text:
        return []

    paragraphs = normalized_text.split("\n")
    lines: list[str] = []

    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")
            continue

        current = ""
        for character in paragraph:
            candidate = f"{current}{character}"
            candidate_box = draw.textbbox((0, 0), candidate, font=font)
            candidate_width = max(candidate_box[2] - candidate_box[0], 1)
            if current and candidate_width > max_width:
                lines.append(current)
                current = character
            else:
                current = candidate

        if current:
            lines.append(current)

    return lines or [normalized_text]


def measure_manga_render_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font,
    line_spacing: int,
) -> tuple[int, int]:
    max_line_width = 0
    total_height = 0

    for index, line in enumerate(lines):
        sample = line if line else "가"
        bbox = draw.textbbox((0, 0), sample, font=font)
        line_width = max(bbox[2] - bbox[0], 1)
        line_height = max(bbox[3] - bbox[1], 1)
        max_line_width = max(max_line_width, line_width if line else 0)
        total_height += line_height
        if index < len(lines) - 1:
            total_height += line_spacing

    return max_line_width, total_height


def fit_manga_render_text_to_box(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_height: int,
    *,
    preferred_max_font_size: int,
    min_font_size: int = 12,
) -> tuple[list[str], object, int]:
    safe_width = max(max_width, 24)
    safe_height = max(max_height, 24)

    for font_size in range(preferred_max_font_size, min_font_size - 1, -1):
        font = load_manga_render_font(font_size)
        line_spacing = max(3, int(font_size * 0.18))
        lines = wrap_manga_render_text(draw, text, font, safe_width)
        measured_width, measured_height = measure_manga_render_lines(
            draw,
            lines,
            font,
            line_spacing,
        )
        if measured_width <= safe_width and measured_height <= safe_height:
            return lines, font, line_spacing

    font = load_manga_render_font(min_font_size)
    line_spacing = max(2, int(min_font_size * 0.16))
    lines = wrap_manga_render_text(draw, text, font, safe_width)
    return lines, font, line_spacing


def draw_manga_render_text_block(
    draw: ImageDraw.ImageDraw,
    block_row: dict,
    text: str,
) -> bool:
    block_x = max(int(block_row.get("bbox_x") or 0), 0)
    block_y = max(int(block_row.get("bbox_y") or 0), 0)
    block_width = max(int(block_row.get("bbox_width") or 0), 1)
    block_height = max(int(block_row.get("bbox_height") or 0), 1)
    pad_x = max(8, int(block_width * 0.08))
    pad_y = max(8, int(block_height * 0.12))
    preferred_font_size = min(42, max(16, int(min(block_width, block_height) * 0.32)))
    text_box_width = max(block_width - pad_x * 2, 24)
    text_box_height = max(block_height - pad_y * 2, 24)

    lines, font, line_spacing = fit_manga_render_text_to_box(
        draw,
        text,
        text_box_width,
        text_box_height,
        preferred_max_font_size=preferred_font_size,
    )
    measured_width, measured_height = measure_manga_render_lines(
        draw,
        lines,
        font,
        line_spacing,
    )

    radius = max(8, min(block_width, block_height) // 8)
    draw.rounded_rectangle(
        (
            block_x,
            block_y,
            block_x + block_width,
            block_y + block_height,
        ),
        radius=radius,
        fill=(255, 255, 255),
        outline=(216, 216, 216),
        width=2,
    )

    current_y = block_y + max((block_height - measured_height) // 2, 4)
    for line in lines:
        sample = line if line else "가"
        bbox = draw.textbbox((0, 0), sample, font=font)
        line_width = max(bbox[2] - bbox[0], 1)
        line_height = max(bbox[3] - bbox[1], 1)
        draw.text(
            (
                block_x + max((block_width - line_width) // 2, 4),
                current_y,
            ),
            line,
            font=font,
            fill=(18, 18, 18),
        )
        current_y += line_height + line_spacing

    return True


def draw_manga_caption_anchor(
    draw: ImageDraw.ImageDraw,
    *,
    image_offset_x: int,
    label: str,
    block_x: int,
    block_y: int,
    block_width: int,
    block_height: int,
    font,
) -> None:
    label_bbox = draw.textbbox((0, 0), label, font=font)
    label_width = max(label_bbox[2] - label_bbox[0], 1)
    label_height = max(label_bbox[3] - label_bbox[1], 1)
    badge_width = label_width + 18
    badge_height = label_height + 10

    anchor_x = image_offset_x + block_x + 8
    anchor_y = block_y + 8
    if block_width >= badge_width + 16:
        anchor_x = image_offset_x + block_x + block_width - badge_width - 8
    if block_height < badge_height + 18:
        anchor_y = max(block_y, block_y + block_height - badge_height - 4)

    draw.rounded_rectangle(
        (
            anchor_x,
            anchor_y,
            anchor_x + badge_width,
            anchor_y + badge_height,
        ),
        radius=12,
        fill=(20, 20, 20),
        outline=(255, 255, 255),
        width=2,
    )
    draw.text(
        (anchor_x + 9, anchor_y + 4),
        label,
        font=font,
        fill=(255, 255, 255),
    )


def render_manga_side_caption_panel(
    base_image,
    caption_entries: list[dict[str, object]],
    *,
    side: str = "right",
):
    if Image is None or ImageDraw is None:
        raise HTTPException(status_code=503, detail="Pillow rendering support is unavailable.")

    filtered_entries = [
        {
            "block_no": int(entry.get("block_no") or 0),
            "text": normalize_db_text(str(entry.get("text") or "")),
            "bbox_x": int(entry.get("bbox_x") or 0),
            "bbox_y": int(entry.get("bbox_y") or 0),
            "bbox_width": int(entry.get("bbox_width") or 0),
            "bbox_height": int(entry.get("bbox_height") or 0),
        }
        for entry in caption_entries
        if should_render_manga_translation_text(entry.get("text"))
    ]
    filtered_entries = [entry for entry in filtered_entries if entry.get("text")]
    if not filtered_entries:
        return base_image, {"caption_block_count": 0, "caption_column_count": 0}

    panel_gap = max(18, base_image.width // 60)
    column_gap = max(18, base_image.width // 70)
    column_width = min(460, max(320, base_image.width // 3))
    panel_padding_x = max(18, column_width // 16)
    panel_padding_y = max(18, base_image.height // 60)
    header_gap = 12
    entry_gap = 14
    tag_gap = 8
    available_height = max(base_image.height - panel_padding_y * 2, 240)

    draw_probe = ImageDraw.Draw(base_image.copy())
    tag_font = load_manga_render_font(17)
    text_font = load_manga_render_font(min(26, max(18, base_image.width // 46)))
    text_line_spacing = max(4, int(getattr(text_font, "size", 18) * 0.22))
    wrap_width = column_width - panel_padding_x * 2

    prepared_entries: list[dict[str, object]] = []
    for entry in filtered_entries:
        block_no = int(entry["block_no"])
        text = normalize_db_text(entry["text"]) or ""
        label = f"{block_no:02d}"
        lines = wrap_manga_render_text(draw_probe, text, text_font, wrap_width)
        _, text_height = measure_manga_render_lines(draw_probe, lines, text_font, text_line_spacing)
        label_bbox = draw_probe.textbbox((0, 0), label, font=tag_font)
        label_height = max(label_bbox[3] - label_bbox[1], 1)
        entry_height = label_height + tag_gap + text_height + 16
        prepared_entries.append(
            {
                "block_no": block_no,
                "label": label,
                "lines": lines,
                "entry_height": entry_height,
                "bbox_x": int(entry["bbox_x"]),
                "bbox_y": int(entry["bbox_y"]),
                "bbox_width": int(entry["bbox_width"]),
                "bbox_height": int(entry["bbox_height"]),
            }
        )

    columns: list[list[dict[str, object]]] = []
    current_column: list[dict[str, object]] = []
    current_height = 0
    for entry in prepared_entries:
        entry_height = int(entry["entry_height"])
        projected_height = current_height + entry_height
        if current_column:
            projected_height += entry_gap
        if current_column and projected_height > available_height:
            columns.append(current_column)
            current_column = [entry]
            current_height = entry_height
        else:
            current_column.append(entry)
            current_height = projected_height

    if current_column:
        columns.append(current_column)

    panel_width = column_width * len(columns) + column_gap * max(len(columns) - 1, 0)
    canvas_width = base_image.width + panel_gap + panel_width
    canvas_height = base_image.height
    canvas = Image.new("RGB", (canvas_width, canvas_height), (255, 255, 255))

    image_x = 0
    panel_x = base_image.width + panel_gap
    if side == "left":
        panel_x = 0
        image_x = panel_width + panel_gap

    canvas.paste(base_image, (image_x, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle(
        (panel_x, 0, panel_x + panel_width, canvas_height),
        fill=(252, 251, 247),
    )
    draw.line(
        (panel_x - panel_gap // 2, 0, panel_x - panel_gap // 2, canvas_height),
        fill=(219, 211, 200),
        width=2,
    )

    for entry in prepared_entries:
        draw_manga_caption_anchor(
            draw,
            image_offset_x=image_x,
            label=str(entry["label"]),
            block_x=int(entry["bbox_x"]),
            block_y=int(entry["bbox_y"]),
            block_width=int(entry["bbox_width"]),
            block_height=int(entry["bbox_height"]),
            font=tag_font,
        )

    for column_index, entries in enumerate(columns):
        column_x = panel_x + column_index * (column_width + column_gap)
        current_y = panel_padding_y

        draw.rounded_rectangle(
            (
                column_x,
                0,
                column_x + column_width,
                canvas_height,
            ),
            radius=18,
            fill=(252, 251, 247),
        )

        if column_index == 0:
            title_font = load_manga_render_font(16)
            draw.text(
                (column_x + panel_padding_x, panel_padding_y - 2),
                "CAPTION",
                font=title_font,
                fill=(114, 96, 76),
            )
            current_y += header_gap + 18

        for entry in entries:
            label = str(entry["label"])
            lines = list(entry["lines"])

            label_bbox = draw.textbbox((0, 0), label, font=tag_font)
            label_width = max(label_bbox[2] - label_bbox[0], 1)
            label_height = max(label_bbox[3] - label_bbox[1], 1)
            draw.rounded_rectangle(
                (
                    column_x + panel_padding_x,
                    current_y,
                    column_x + panel_padding_x + label_width + 18,
                    current_y + label_height + 10,
                ),
                radius=12,
                fill=(32, 32, 32),
            )
            draw.text(
                (column_x + panel_padding_x + 9, current_y + 4),
                label,
                font=tag_font,
                fill=(255, 255, 255),
            )
            current_y += label_height + tag_gap + 10

            for line in lines:
                sample = line if line else "가"
                bbox = draw.textbbox((0, 0), sample, font=text_font)
                line_height = max(bbox[3] - bbox[1], 1)
                draw.text(
                    (column_x + panel_padding_x, current_y),
                    line,
                    font=text_font,
                    fill=(24, 24, 24),
                )
                current_y += line_height + text_line_spacing

            current_y += entry_gap

    return canvas, {
        "caption_block_count": len(filtered_entries),
        "caption_column_count": len(columns),
    }


def render_translated_manga_page_image(
    image_path: str,
    block_rows: list[dict],
) -> tuple[object, dict[str, int]]:
    if Image is None or ImageDraw is None:
        raise HTTPException(status_code=503, detail="Pillow rendering support is unavailable.")

    resolved_path = resolve_local_path(image_path)
    if not resolved_path or not os.path.isfile(resolved_path):
        raise HTTPException(status_code=404, detail="합성할 이미지 파일을 찾지 못했습니다.")

    try:
        with Image.open(resolved_path) as source_image:
            composed_image = source_image.convert("RGB")
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"합성 대상 이미지 열기 실패: {exc}") from exc

    overlay_block_count = 0
    footer_block_count = 0
    skipped_block_count = 0
    caption_entries: list[dict[str, object]] = []

    for block_row in block_rows:
        source_text = normalize_db_text(block_row.get("text_original"))
        translated_text = normalize_visible_manga_ocr_translation_text(block_row.get("text_translated"))
        if not should_render_manga_translation_text(translated_text):
            skipped_block_count += 1
            continue

        if (
            source_text
            and translated_text == source_text
            and should_passthrough_manga_ocr_text(source_text)
        ):
            skipped_block_count += 1
            continue

        caption_entries.append(
            {
                "block_no": int(block_row.get("block_no") or 0),
                "text": translated_text or "",
                "bbox_x": int(block_row.get("bbox_x") or 0),
                "bbox_y": int(block_row.get("bbox_y") or 0),
                "bbox_width": int(block_row.get("bbox_width") or 0),
                "bbox_height": int(block_row.get("bbox_height") or 0),
            }
        )

    composed_with_captions, caption_counts = render_manga_side_caption_panel(
        composed_image,
        caption_entries,
        side="right",
    )
    footer_block_count = int(caption_counts.get("caption_block_count") or 0)
    return composed_with_captions, {
        "overlay_block_count": overlay_block_count,
        "footer_block_count": footer_block_count,
        "skipped_block_count": skipped_block_count,
    }


def translate_manga_ocr_block_chunk_to_ko(
    block_rows: list[dict],
    *,
    title: str | None = None,
    title_ko: str | None = None,
    retry_depth: int = 0,
    progress_reporter=None,
    request_text_func=None,
) -> dict[int, str | None]:
    prepared_items: list[dict[str, str | int]] = []
    passthrough_translations: dict[int, str | None] = {}

    for row in block_rows:
        block_id = int(row["id"])
        source_text = normalize_db_text(row.get("text_original"))
        if not source_text:
            continue

        if should_passthrough_manga_ocr_text(source_text):
            passthrough_translations[block_id] = source_text
            continue

        prepared_items.append(
            {
                "block_id": block_id,
                "text_jp": source_text,
            }
        )

    if not prepared_items:
        return passthrough_translations

    allowed_block_ids = [int(item["block_id"]) for item in prepared_items]
    allowed_block_id_set = set(allowed_block_ids)
    context_lines = []
    if title:
        context_lines.append(f"Original title: {title}")
    if title_ko:
        context_lines.append(f"Korean title: {title_ko}")
    title_context = "\n".join(context_lines)

    prompt = f"""
You are a professional translator that translates OCR text blocks from Japanese manga into Korean.

Rules:
- Translate each block independently.
- Output exactly one line per block in the format `block_id|text_ko`.
- Keep the same block ids that were provided.
- Each block must stay on a single line.
- Do not use the `|` character inside translations.
- Do not merge items, split items, add explanations, add numbering, code fences, JSON, or markdown.
- Keep names, skills, places, and repeated terms consistent.
- Dialogue should sound natural in Korean.
- Sound effects should be rendered as short, natural Korean effects when possible.
- If a block is unreadable or contains only meaningless symbols, output `block_id|` with nothing after the pipe.
- Output plain text only.

Format:
355|그래도,
356|그렇다네.
357|

{title_context}

Blocks:
{json.dumps(prepared_items, ensure_ascii=False)}
""".strip()

    if request_text_func is None:
        translated_text = request_ollama_response_text(
            prompt,
            timeout=240,
            think=False,
            options={
                "temperature": 0.1,
                "top_p": 0.8,
                "num_predict": 2048,
            },
        )
    else:
        translated_text = request_text_func(prompt)
    translated_by_id = dict(passthrough_translations)
    parsed_translations = parse_manga_ocr_translation_output(
        translated_text,
        allowed_block_ids=allowed_block_id_set,
    )
    missing_block_ids = [
        block_id
        for block_id in allowed_block_ids
        if block_id not in parsed_translations
    ]

    if missing_block_ids and retry_depth < 2 and len(prepared_items) > 1:
        midpoint = len(prepared_items) // 2
        left_ids = {int(item["block_id"]) for item in prepared_items[:midpoint]}
        right_ids = {int(item["block_id"]) for item in prepared_items[midpoint:]}
        left_rows = [
            row for row in block_rows if int(row["id"]) in left_ids
        ]
        right_rows = [
            row for row in block_rows if int(row["id"]) in right_ids
        ]
        if progress_reporter is not None:
            progress_reporter(
                retry_depth=retry_depth,
                chunk_size=len(prepared_items),
                left_size=len(left_ids),
                right_size=len(right_ids),
            )
        translated_by_id.update(
            translate_manga_ocr_block_chunk_to_ko(
                left_rows,
                title=title,
                title_ko=title_ko,
                retry_depth=retry_depth + 1,
                progress_reporter=progress_reporter,
                request_text_func=request_text_func,
            )
        )
        translated_by_id.update(
            translate_manga_ocr_block_chunk_to_ko(
                right_rows,
                title=title,
                title_ko=title_ko,
                retry_depth=retry_depth + 1,
                progress_reporter=progress_reporter,
                request_text_func=request_text_func,
            )
        )
        return translated_by_id

    if missing_block_ids:
        raise HTTPException(
            status_code=502,
            detail=(
                "invalid manga OCR translation payload"
                f" (missing block ids: {', '.join(str(block_id) for block_id in missing_block_ids[:12])})"
            ),
        )

    for block_id, text_ko in parsed_translations.items():
        translated_by_id[block_id] = text_ko

    return translated_by_id


def translate_episode_body_chunk_to_ko(
    episode_title_jp: str,
    body_chunk_jp: str,
    chunk_index: int,
    total_chunks: int,
    term_pairs: list[tuple[str, str]] | None = None,
    ncode: str | None = None,
    allow_subchunk_fallback: bool = True,
) -> str:
    relevant_term_pairs = select_relevant_term_pairs(term_pairs or [], body_chunk_jp)
    translated_text = request_episode_body_translation_text(
        body_chunk_jp,
        term_pairs=relevant_term_pairs,
        prompt_language="ko",
    )
    finalized_text = finalize_translated_body_output(
        translated_text,
        term_pairs=relevant_term_pairs,
        ncode=ncode,
    )
    if not finalized_text:
        raise HTTPException(status_code=502, detail="empty episode translation result")

    if looks_like_hallucinated_translation(finalized_text):
        english_translated_text = request_episode_body_translation_text(
            body_chunk_jp,
            term_pairs=relevant_term_pairs,
            prompt_language="en",
        )
        english_finalized_text = finalize_translated_body_output(
            english_translated_text,
            term_pairs=relevant_term_pairs,
            ncode=ncode,
        )
        if english_finalized_text:
            finalized_text = english_finalized_text

    if should_retry_korean_output_repair(finalized_text):
        repaired_text = repair_translated_body_output_to_korean(
            finalized_text,
            term_pairs=relevant_term_pairs,
            ncode=ncode,
        )
        if repaired_text:
            finalized_text = repaired_text
    if looks_like_hallucinated_translation(finalized_text):
        if allow_subchunk_fallback and len(body_chunk_jp) >= 1200:
            return translate_episode_body_chunk_via_subchunks(
                episode_title_jp=episode_title_jp,
                body_chunk_jp=body_chunk_jp,
                chunk_index=chunk_index,
                total_chunks=total_chunks,
                term_pairs=term_pairs,
                ncode=ncode,
            )
        raise HTTPException(status_code=502, detail="suspicious translated output")
    return finalized_text or ""


def translate_episode_body_chunk_with_retries(
    episode_title_jp: str,
    body_chunk_jp: str,
    chunk_index: int,
    total_chunks: int,
    term_pairs: list[tuple[str, str]] | None = None,
    ncode: str | None = None,
) -> str:
    return translate_episode_body_chunk_to_ko(
        episode_title_jp=episode_title_jp,
        body_chunk_jp=body_chunk_jp,
        chunk_index=chunk_index,
        total_chunks=total_chunks,
        term_pairs=term_pairs,
        ncode=ncode,
    )


def translate_episode_to_ko(
    episode_title_jp: str, body_jp: str, ncode: str | None = None
) -> dict:
    term_pairs = fetch_translation_term_pairs(ncode) if ncode else []
    chunked_body = split_text_into_translation_chunks(
        body_jp, OLLAMA_EPISODE_TRANSLATION_MAX_CHARS
    )
    if not chunked_body:
        raise HTTPException(status_code=400, detail="body_jp is required")

    translated_chunks = [
        translate_episode_body_chunk_with_retries(
            episode_title_jp=episode_title_jp,
            body_chunk_jp=body_chunk,
            chunk_index=index + 1,
            total_chunks=len(chunked_body),
            term_pairs=term_pairs,
            ncode=ncode,
        )
        for index, body_chunk in enumerate(chunked_body)
    ]

    return {
        "episode_title_jp": episode_title_jp,
        "episode_title_ko": apply_korean_post_edit_rules(
            translate_episode_title_to_ko(episode_title_jp, term_pairs, ncode),
            ncode,
        ),
        "body_jp": body_jp,
        "body_ko": apply_korean_post_edit_rules(
            apply_translation_term_overrides(
                "\n\n".join(translated_chunks).strip(), term_pairs
            ),
            ncode,
        )
        or "",
        "chunk_count": len(chunked_body),
    }


def make_narou_url(ncode: str, episode_no: int | None = None) -> str:
    base_url = NAROU_NOVEL_URL.format(ncode=ncode.lower())
    if episode_no is None:
        return base_url
    return f"{base_url}{episode_no}/"


def fetch_narou_html(url: str) -> str:
    try:
        response = requests.get(url, headers=NAVER_HEADERS, timeout=20)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"narou request failed: {exc}") from exc

    return response.text


def fetch_narou_novel_info_by_ncode(ncode: str) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    url = "https://api.syosetu.com/novelapi/api/"
    params = {
        "out": "json",
        "of": "t-n-w-s-k-g-bg-gf-gl-ga-gp-f",
        "lim": "1",
        "ncode": normalized_ncode,
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers={"User-Agent": "transNovel/1.0"},
            timeout=20,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"narou api request failed: {exc}") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="invalid narou api payload") from exc

    if not isinstance(payload, list) or len(payload) < 2:
        raise HTTPException(status_code=404, detail="narou novel not found")

    item = payload[1]
    if not isinstance(item, dict):
        raise HTTPException(status_code=404, detail="narou novel not found")

    return {
        "title": clean_text(str(item.get("title", ""))),
        "ncode": normalize_ncode(str(item.get("ncode", normalized_ncode))),
        "writer": clean_text(str(item.get("writer", ""))),
        "story": str(item.get("story", "") or ""),
        "keyword": clean_text(str(item.get("keyword", ""))),
        "genre": int(item["genre"]) if isinstance(item.get("genre"), int) else None,
        "biggenre": int(item["biggenre"]) if isinstance(item.get("biggenre"), int) else None,
        "general_firstup": normalize_db_text(str(item.get("general_firstup", ""))) if item.get("general_firstup") else None,
        "general_lastup": normalize_db_text(str(item.get("general_lastup", ""))) if item.get("general_lastup") else None,
        "general_all_no": int(item["general_all_no"]) if isinstance(item.get("general_all_no"), int) else None,
        "global_point": int(item["global_point"]) if isinstance(item.get("global_point"), int) else None,
        "fav_novel_cnt": int(item["fav_novel_cnt"]) if isinstance(item.get("fav_novel_cnt"), int) else None,
    }


def normalize_latest_ranking_period(period: str) -> str:
    normalized_period = clean_text(period).lower()
    if normalized_period not in {"monthly", "yearly"}:
        raise HTTPException(status_code=400, detail="period must be monthly or yearly")
    return normalized_period


def normalize_latest_ranking_genre(genre: int) -> int:
    normalized_genre = int(genre)
    if normalized_genre not in LATEST_RANKING_GENRES:
        raise HTTPException(status_code=400, detail="genre must be 201 or 202")
    return normalized_genre


def normalize_latest_ranking_month(month: str | None) -> str:
    if month is None:
        return datetime.now().strftime("%Y-%m")

    normalized_month = clean_text(month)
    match = re.fullmatch(r"(\d{4})-(\d{2})", normalized_month)
    if not match:
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")

    year = int(match.group(1))
    month_value = int(match.group(2))
    if month_value < 1 or month_value > 12:
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")

    target = datetime(year, month_value, 1)
    current_month = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if target > current_month:
        raise HTTPException(status_code=400, detail="future month is not supported")

    return target.strftime("%Y-%m")


def chunk_list(items: list[str], chunk_size: int) -> list[list[str]]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")
    return [items[index : index + chunk_size] for index in range(0, len(items), chunk_size)]


def serialize_narou_novel_info(item: dict) -> dict:
    return {
        "title": clean_text(str(item.get("title", ""))),
        "ncode": normalize_ncode(str(item.get("ncode", ""))),
        "writer": clean_text(str(item.get("writer", ""))),
        "story": str(item.get("story", "") or ""),
        "keyword": clean_text(str(item.get("keyword", ""))),
        "genre": int(item["genre"]) if isinstance(item.get("genre"), int) else None,
        "biggenre": int(item["biggenre"]) if isinstance(item.get("biggenre"), int) else None,
        "general_firstup": normalize_db_text(str(item.get("general_firstup", ""))) if item.get("general_firstup") else None,
        "general_lastup": normalize_db_text(str(item.get("general_lastup", ""))) if item.get("general_lastup") else None,
        "general_all_no": int(item["general_all_no"]) if isinstance(item.get("general_all_no"), int) else None,
        "global_point": int(item["global_point"]) if isinstance(item.get("global_point"), int) else None,
        "fav_novel_cnt": int(item["fav_novel_cnt"]) if isinstance(item.get("fav_novel_cnt"), int) else None,
    }


def fetch_narou_novel_info_map_by_ncodes(ncodes: list[str]) -> dict[str, dict]:
    normalized_ncodes = dedupe_keep_order([normalize_ncode(ncode) for ncode in ncodes])
    if not normalized_ncodes:
        return {}

    info_by_ncode: dict[str, dict] = {}
    url = "https://api.syosetu.com/novelapi/api/"

    for ncode_chunk in chunk_list(normalized_ncodes, 40):
        params = {
            "out": "json",
            "of": "t-n-w-s-k-g-bg-gf-gl-ga-gp-f",
            "lim": str(len(ncode_chunk)),
            "ncode": "-".join(ncode_chunk),
        }

        try:
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": "transNovel/1.0"},
                timeout=20,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise HTTPException(status_code=502, detail=f"narou api request failed: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(status_code=502, detail="invalid narou api payload") from exc

        if not isinstance(payload, list):
            raise HTTPException(status_code=502, detail="invalid narou api payload")

        for item in payload[1:]:
            if not isinstance(item, dict):
                continue
            raw_ncode = str(item.get("ncode", "")).strip()
            if not raw_ncode or not NCODE_RE.fullmatch(raw_ncode.upper()):
                continue
            serialized = serialize_narou_novel_info(item)
            info_by_ncode[serialized["ncode"]] = serialized

    return info_by_ncode


def fetch_narou_monthly_rank_entries(month: str) -> list[dict]:
    normalized_month = normalize_latest_ranking_month(month)
    url = "https://api.syosetu.com/rank/rankget/"
    params = {
        "out": "json",
        "rtype": normalized_month.replace("-", "") + "01-m",
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers={"User-Agent": "transNovel/1.0"},
            timeout=20,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"narou ranking api request failed: {exc}") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="invalid narou ranking payload") from exc

    if not isinstance(payload, list):
        raise HTTPException(status_code=502, detail="invalid narou ranking payload")

    entries: list[dict] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        raw_ncode = str(item.get("ncode", "")).strip().upper()
        if not NCODE_RE.fullmatch(raw_ncode):
            continue
        rank = item.get("rank")
        pt = item.get("pt")
        if not isinstance(rank, int):
            continue
        entries.append(
            {
                "ncode": raw_ncode,
                "rank": rank,
                "ranking_point": int(pt) if isinstance(pt, int) else None,
            }
        )

    return entries


def fetch_latest_ranked_novels(period: str, genre: int, month: str | None = None) -> dict:
    normalized_period = normalize_latest_ranking_period(period)
    normalized_genre = normalize_latest_ranking_genre(genre)
    normalized_month = normalize_latest_ranking_month(month) if normalized_period == "monthly" else None

    items: list[dict] = []

    if normalized_period == "monthly":
        rank_entries = fetch_narou_monthly_rank_entries(normalized_month or normalize_latest_ranking_month(None))
        info_by_ncode = fetch_narou_novel_info_map_by_ncodes([entry["ncode"] for entry in rank_entries])

        for entry in rank_entries:
            info = info_by_ncode.get(entry["ncode"])
            if not info or info.get("genre") != normalized_genre:
                continue
            items.append(
                {
                    "rank": entry["rank"],
                    "ranking_point": entry["ranking_point"],
                    "ncode": info["ncode"],
                    "title": info["title"],
                    "writer": info["writer"],
                    "story": info["story"],
                    "keyword": info["keyword"],
                    "genre": info["genre"],
                    "biggenre": info["biggenre"],
                    "general_firstup": info["general_firstup"],
                    "general_lastup": info["general_lastup"],
                    "total_episode_count": info["general_all_no"],
                    "global_point": info["global_point"],
                    "fav_novel_cnt": info["fav_novel_cnt"],
                    "narou_url": make_narou_url(info["ncode"]),
                }
            )
            if len(items) >= LATEST_RANKING_LIMIT:
                break
    else:
        url = "https://api.syosetu.com/novelapi/api/"
        params = {
            "out": "json",
            "of": "t-n-w-s-k-g-bg-gf-gl-ga-gp-f",
            "lim": str(LATEST_RANKING_LIMIT),
            "genre": str(normalized_genre),
            "order": "yearlypoint",
        }

        try:
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": "transNovel/1.0"},
                timeout=20,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise HTTPException(status_code=502, detail=f"narou api request failed: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(status_code=502, detail="invalid narou api payload") from exc

        if not isinstance(payload, list):
            raise HTTPException(status_code=502, detail="invalid narou api payload")

        for index, item in enumerate(payload[1:], start=1):
            if not isinstance(item, dict):
                continue
            info = serialize_narou_novel_info(item)
            if info.get("genre") != normalized_genre:
                continue
            items.append(
                {
                    "rank": index,
                    "ranking_point": None,
                    "ncode": info["ncode"],
                    "title": info["title"],
                    "writer": info["writer"],
                    "story": info["story"],
                    "keyword": info["keyword"],
                    "genre": info["genre"],
                    "biggenre": info["biggenre"],
                    "general_firstup": info["general_firstup"],
                    "general_lastup": info["general_lastup"],
                    "total_episode_count": info["general_all_no"],
                    "global_point": info["global_point"],
                    "fav_novel_cnt": info["fav_novel_cnt"],
                    "narou_url": make_narou_url(info["ncode"]),
                }
            )

    return {
        "period": normalized_period,
        "genre": normalized_genre,
        "genre_label": LATEST_RANKING_GENRES[normalized_genre],
        "month": normalized_month,
        "item_count": len(items),
        "items": items,
        "fetched_at": format_refresh_timestamp(),
    }


def refresh_library_novel_info_from_narou(ncode: str) -> dict:
    current = fetch_library_novel_by_ncode(ncode)
    narou_info = fetch_narou_novel_info_by_ncode(ncode)

    updated = upsert_library_novel(
        LibraryNovelUpsertRequest(
            title=narou_info["title"] or current["title"],
            translated_title_ko=current.get("translated_title_ko"),
            ncode=narou_info["ncode"],
            writer=narou_info["writer"] or current.get("writer", ""),
            writer_ko=current.get("writer_ko"),
            story=narou_info["story"] or current.get("story", ""),
            story_ko=current.get("story_ko"),
            keyword=narou_info["keyword"] or current.get("keyword", ""),
            genre=narou_info["genre"] if narou_info["genre"] is not None else current.get("genre"),
            biggenre=narou_info["biggenre"] if narou_info["biggenre"] is not None else current.get("biggenre"),
            general_firstup=narou_info["general_firstup"] or current.get("general_firstup"),
            general_lastup=narou_info["general_lastup"] or current.get("general_lastup"),
            general_all_no=narou_info["general_all_no"] if narou_info["general_all_no"] is not None else current.get("total_episode_count"),
            global_point=narou_info["global_point"] if narou_info["global_point"] is not None else current.get("global_point"),
            fav_novel_cnt=narou_info["fav_novel_cnt"] if narou_info["fav_novel_cnt"] is not None else current.get("fav_novel_cnt"),
            source_title_input=current.get("source_title_input"),
            corrected_query=current.get("corrected_query"),
            selected_candidate=current.get("selected_candidate"),
            selected_jp_candidate=current.get("selected_jp_candidate"),
            selected_jp_candidate_kind=current.get("selected_jp_candidate_kind"),
        )
    )

    return {
        "novel": updated,
        "refreshed_at": format_refresh_timestamp(),
    }


def extract_text_without_ruby(tag: Tag) -> str:
    fragment = BeautifulSoup(str(tag), "html.parser")
    for ruby_tag in fragment.select("rt, rp"):
        ruby_tag.decompose()

    text = fragment.get_text("", strip=False)
    text = text.replace("\r\n", "\n").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def make_narou_catalog_url(ncode: str, page_no: int = 1) -> str:
    base_url = make_narou_url(ncode)
    if page_no <= 1:
        return base_url
    return f"{base_url}?p={page_no}"


def parse_narou_episode_catalog_page(ncode: str, page_no: int) -> tuple[list[dict], int]:
    index_html = fetch_narou_html(make_narou_catalog_url(ncode, page_no))
    soup = BeautifulSoup(index_html, "html.parser")

    episode_entries: list[dict] = []
    for anchor in soup.select(".p-eplist__sublist a.p-eplist__subtitle[href]"):
        href = anchor.get("href", "").strip()
        match = re.search(rf"/{ncode.lower()}/(\d+)/?$", href)
        if not match:
            continue

        episode_no = int(match.group(1))
        episode_entries.append(
            {
                "episode_no": episode_no,
                "episode_title": clean_text(anchor.get_text(" ", strip=True)),
                "episode_url": f"https://ncode.syosetu.com{href}",
            }
        )

    page_numbers = {1}
    for anchor in soup.select("a[href]"):
        href = anchor.get("href", "").strip()
        match = re.search(rf"/{ncode.lower()}/\?p=(\d+)$", href)
        if not match:
            continue
        page_numbers.add(int(match.group(1)))

    if episode_entries:
        return sorted(episode_entries, key=lambda item: item["episode_no"]), max(page_numbers)

    if page_no == 1:
        body_node = soup.select_one(".p-novel__body")
        title_node = soup.select_one(".p-novel__title")
        if body_node is not None and title_node is not None:
            return (
                [
                    {
                        "episode_no": 1,
                        "episode_title": clean_text(title_node.get_text(" ", strip=True)),
                        "episode_url": make_narou_url(ncode),
                    }
                ],
                1,
            )

    raise HTTPException(status_code=404, detail="narou episode catalog not found")


def fetch_narou_episode_catalog(ncode: str) -> list[dict]:
    first_page_entries, last_page_no = parse_narou_episode_catalog_page(ncode, 1)
    all_entries = {item["episode_no"]: item for item in first_page_entries}

    for page_no in range(2, last_page_no + 1):
        page_entries, _ = parse_narou_episode_catalog_page(ncode, page_no)
        for item in page_entries:
            all_entries[item["episode_no"]] = item

    return sorted(all_entries.values(), key=lambda item: item["episode_no"])


def fetch_downloaded_episode_numbers(ncode: str) -> set[int]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT episode_no FROM novel_content WHERE ncode = %s",
                    (normalize_ncode(ncode),),
                )
                return {int(row["episode_no"]) for row in cursor.fetchall()}
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def find_next_episode_to_download(ncode: str) -> dict:
    return find_episodes_to_download(ncode, 1)[0]


def find_episodes_to_download(ncode: str, episode_count: int) -> list[dict]:
    episode_catalog = fetch_narou_episode_catalog(ncode)
    downloaded_episode_numbers = fetch_downloaded_episode_numbers(ncode)
    episodes_to_download = [
        episode
        for episode in episode_catalog
        if episode["episode_no"] not in downloaded_episode_numbers
    ]

    if episodes_to_download:
        return episodes_to_download[:episode_count]

    raise HTTPException(status_code=409, detail="all episodes are already downloaded")


def fetch_narou_episode_body(episode_url: str) -> tuple[str, str]:
    episode_html = fetch_narou_html(episode_url)
    soup = BeautifulSoup(episode_html, "html.parser")

    title_node = soup.select_one(".p-novel__title")
    body_node = soup.select_one(".p-novel__body .js-novel-text") or soup.select_one(".p-novel__body")
    if title_node is None or body_node is None:
        raise HTTPException(status_code=404, detail="narou episode body not found")

    episode_title = clean_text(title_node.get_text(" ", strip=True))
    paragraphs: list[str] = []
    for paragraph in body_node.select("p"):
        text = extract_text_without_ruby(paragraph)
        if text:
            paragraphs.append(text)

    body_text = "\n\n".join(paragraphs).strip()
    if not body_text:
        raise HTTPException(status_code=404, detail="narou episode body is empty")

    return episode_title, body_text


def save_downloaded_episode(
    ncode: str,
    episode_no: int,
    episode_title: str,
    episode_title_ko: str | None,
    episode_url: str,
    body_original: str,
    body_translated: str | None,
):
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO novel_content (
                        ncode,
                        episode_no,
                        episode_title,
                        episode_title_ko,
                        episode_url,
                        body,
                        body_translated
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        episode_title = VALUES(episode_title),
                        episode_title_ko = VALUES(episode_title_ko),
                        episode_url = VALUES(episode_url),
                        body = VALUES(body),
                        body_translated = VALUES(body_translated)
                    """,
                    (
                        ncode.upper(),
                        episode_no,
                        normalize_db_text(episode_title) or "",
                        normalize_db_text(episode_title_ko),
                        normalize_db_text(episode_url),
                        body_original,
                        body_translated,
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc


def download_next_narou_episode(ncode: str) -> dict:
    normalized_ncode = normalize_ncode(ncode)

    fetch_library_novel_by_ncode(normalized_ncode)
    next_episode = find_next_episode_to_download(normalized_ncode)
    episode_title, body_original = fetch_narou_episode_body(next_episode["episode_url"])
    translation = translate_episode_to_ko(episode_title, body_original, normalized_ncode)

    save_downloaded_episode(
        ncode=normalized_ncode,
        episode_no=next_episode["episode_no"],
        episode_title=episode_title,
        episode_title_ko=translation["episode_title_ko"],
        episode_url=next_episode["episode_url"],
        body_original=body_original,
        body_translated=translation["body_ko"],
    )

    return {
        "novel": fetch_library_novel_by_ncode(normalized_ncode),
        "episode": {
            "ncode": normalized_ncode,
            "episode_no": next_episode["episode_no"],
            "episode_title": episode_title,
            "episode_title_ko": translation["episode_title_ko"],
            "episode_url": next_episode["episode_url"],
            "chunk_count": translation["chunk_count"],
        },
    }


def translate_saved_episode_row(row: dict, ncode: str) -> dict:
    episode_title = clean_text(row.get("episode_title") or "")
    body_original = row.get("body") or ""
    episode_url = normalize_db_text(row.get("episode_url"))
    episode_no = int(row["episode_no"])

    if not episode_title:
        raise HTTPException(status_code=400, detail=f"episode {episode_no} title is empty")
    if not body_original:
        raise HTTPException(status_code=400, detail=f"episode {episode_no} body is empty")

    translation = translate_episode_to_ko(episode_title, body_original, ncode)

    save_downloaded_episode(
        ncode=ncode,
        episode_no=episode_no,
        episode_title=episode_title,
        episode_title_ko=translation["episode_title_ko"],
        episode_url=episode_url or "",
        body_original=body_original,
        body_translated=translation["body_ko"],
    )

    return {
        "ncode": ncode,
        "episode_no": episode_no,
        "episode_title": episode_title,
        "episode_title_ko": translation["episode_title_ko"],
        "episode_url": episode_url or "",
        "chunk_count": translation["chunk_count"],
    }


def translate_next_saved_episode(ncode: str) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    fetch_library_novel_by_ncode(normalized_ncode)
    untranslated_rows = fetch_untranslated_episode_rows(normalized_ncode, 1)
    if not untranslated_rows:
        raise HTTPException(status_code=409, detail="all downloaded episodes are already translated")

    translated_episode = translate_saved_episode_row(untranslated_rows[0], normalized_ncode)
    return {
        "novel": fetch_library_novel_by_ncode(normalized_ncode),
        "episode": translated_episode,
    }


def translate_saved_episode_batch(ncode: str, req: TranslateBatchRequest) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    requested_episode_count = normalize_translate_batch_episode_count(req.episode_count)
    fetch_library_novel_by_ncode(normalized_ncode)
    untranslated_rows = fetch_untranslated_episode_rows(normalized_ncode, requested_episode_count)
    if not untranslated_rows:
        raise HTTPException(status_code=409, detail="all downloaded episodes are already translated")

    translated_episodes: list[dict] = []
    stopped_reason: str | None = None

    for row in untranslated_rows:
        try:
            translated_episode = translate_saved_episode_row(row, normalized_ncode)
        except HTTPException as exc:
            stopped_reason = str(exc.detail)
            break

        translated_episodes.append(translated_episode)

    if not translated_episodes and stopped_reason:
        raise HTTPException(status_code=502, detail=stopped_reason)

    return {
        "novel": fetch_library_novel_by_ncode(normalized_ncode),
        "episodes": translated_episodes,
        "requested_episode_count": requested_episode_count,
        "translated_episode_count": len(translated_episodes),
        "stopped_reason": stopped_reason,
    }


def normalize_raw_batch_episode_count(episode_count: int) -> int:
    normalized_count = int(episode_count)
    if normalized_count < 1:
        raise HTTPException(status_code=400, detail="episode_count must be at least 1")
    if normalized_count > NAROU_RAW_BATCH_MAX_EPISODES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"episode_count must be at most {NAROU_RAW_BATCH_MAX_EPISODES}"
            ),
        )
    return normalized_count


def download_narou_raw_episode_batch(ncode: str, req: RawBatchDownloadRequest) -> dict:
    normalized_ncode = normalize_ncode(ncode)
    requested_episode_count = normalize_raw_batch_episode_count(req.episode_count)

    fetch_library_novel_by_ncode(normalized_ncode)
    episodes_to_download = find_episodes_to_download(normalized_ncode, requested_episode_count)

    downloaded_episodes: list[dict] = []
    stopped_reason: str | None = None

    for index, episode in enumerate(episodes_to_download):
        try:
            episode_title, body_original = fetch_narou_episode_body(episode["episode_url"])
            save_downloaded_episode(
                ncode=normalized_ncode,
                episode_no=episode["episode_no"],
                episode_title=episode_title,
                episode_title_ko=None,
                episode_url=episode["episode_url"],
                body_original=body_original,
                body_translated=None,
            )
        except HTTPException as exc:
            stopped_reason = str(exc.detail)
            break

        downloaded_episodes.append(
            {
                "ncode": normalized_ncode,
                "episode_no": episode["episode_no"],
                "episode_title": episode_title,
                "episode_title_ko": None,
                "episode_url": episode["episode_url"],
                "chunk_count": 0,
            }
        )

        has_more_episode = index < len(episodes_to_download) - 1
        if has_more_episode and NAROU_RAW_BATCH_DELAY_SECONDS > 0:
            time.sleep(NAROU_RAW_BATCH_DELAY_SECONDS)

    if not downloaded_episodes and stopped_reason:
        raise HTTPException(status_code=502, detail=stopped_reason)

    return {
        "novel": fetch_library_novel_by_ncode(normalized_ncode),
        "episodes": downloaded_episodes,
        "requested_episode_count": requested_episode_count,
        "downloaded_episode_count": len(downloaded_episodes),
        "throttle_seconds": NAROU_RAW_BATCH_DELAY_SECONDS,
        "stopped_reason": stopped_reason,
    }


def squash_text(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣ぁ-ゔァ-ヴー一-龥]+", "", clean_text(text)).lower()


def char_bigrams(text: str) -> set[str]:
    text = squash_text(text)
    if len(text) < 2:
        return {text} if text else set()
    return {text[idx : idx + 2] for idx in range(len(text) - 1)}


def query_overlap_ratio(candidate: str, query: str) -> float:
    query_norm = squash_text(query)
    candidate_norm = squash_text(candidate)

    if not query_norm or not candidate_norm:
        return 0.0
    if query_norm in candidate_norm:
        return 1.0

    query_bigrams = char_bigrams(query_norm)
    if not query_bigrams:
        return 0.0

    candidate_bigrams = char_bigrams(candidate_norm)
    return len(query_bigrams & candidate_bigrams) / len(query_bigrams)


def title_key(text: str) -> str:
    return re.sub(r"[【】\[\]()<>{}<>\-_/:'\"'`.,!?·•・\s]+", "", clean_text(text)).lower()


def get_domain(url: str) -> str:
    return urlparse(url).netloc.lower()


def is_absolute_http_url(url: str) -> bool:
    return url.startswith("http://") or url.startswith("https://")


def node_has_class_token(node: Tag, token: str) -> bool:
    nodes = [node, *node.find_all(True)]
    for item in nodes:
        for class_name in item.get("class", []):
            if token in class_name:
                return True
    return False


def extract_corrected_query(soup: BeautifulSoup, original_query: str) -> str | None:
    for block in soup.select(".api_subject_bx")[:5]:
        text = clean_text(block.get_text(" ", strip=True))
        match = re.search(r"(?:제안\s*)?(?:도움말\s*)?(.+?)\s*으로 검색한 결과입니다\.", text)
        if not match:
            continue

        candidate = clean_text(match.group(1))
        candidate = re.sub(r"^(제안|도움말)\s*", "", candidate)
        if candidate and candidate != clean_text(original_query):
            return candidate

    return None


def pick_title_anchor(block: Tag) -> Tag | None:
    best_anchor = None
    best_score = -10**9

    for anchor in block.find_all("a", href=True):
        href = anchor.get("href", "").strip()
        text = clean_text(anchor.get_text(" ", strip=True))

        if not text or not is_absolute_http_url(href):
            continue
        if NOISE_TEXT_RE.search(text):
            continue
        if get_domain(href) == "keep.naver.com":
            continue

        score = 0
        if node_has_class_token(anchor, "text-type-headline"):
            score += 100
        if node_has_class_token(anchor, "text-type-body1"):
            score -= 8
        if node_has_class_token(anchor, "text-type-body2"):
            score -= 16
        if "›" in text:
            score -= 18
        if re.search(r"(https?://|www\.)", text):
            score -= 20
        if len(text) < 4:
            score -= 20
        if len(text) > 120:
            score -= 12
        if 6 <= len(text) <= 90:
            score += 4

        if score > best_score:
            best_anchor = anchor
            best_score = score

    if best_score < 20:
        return None

    return best_anchor


def extract_snippet(block: Tag, title: str) -> str:
    candidates: list[tuple[int, int, str]] = []

    for node in block.find_all(["span", "div", "a", "p"]):
        text = clean_text(node.get_text(" ", strip=True))
        if not text or text == title:
            continue
        if NOISE_TEXT_RE.search(text):
            continue
        if "›" in text and len(text) < 90:
            continue

        score = 0
        if node_has_class_token(node, "text-type-body1"):
            score += 8
        if node_has_class_token(node, "text-ellipsis-3") or node_has_class_token(node, "text-ellipsis-2"):
            score += 2
        if len(text) >= 20:
            score += 2
        if len(text) > 350:
            score -= 4
        if title and title in text:
            score += 2
        if "웹소설" in text or "라이트 노벨" in text or "소설가가 되자" in text:
            score += 2

        if score <= 0:
            continue

        candidates.append((score, len(text), text))

    if not candidates:
        return ""

    candidates.sort(reverse=True)
    return candidates[0][2]


def parse_result_block(block: Tag, query: str) -> dict | None:
    title_anchor = pick_title_anchor(block)
    if title_anchor is None:
        return None

    title = clean_text(title_anchor.get_text(" ", strip=True))
    url = title_anchor.get("href", "").strip()

    if not title or not is_absolute_http_url(url):
        return None

    snippet = extract_snippet(block, title)

    return {
        "query_used": query,
        "title": title,
        "snippet": snippet,
        "url": url,
    }


def search_naver_web_raw(query: str) -> tuple[str | None, list[dict]]:
    url = NAVER_SEARCH_URL.format(query=quote(query))

    try:
        resp = requests.get(url, headers=NAVER_HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"search request failed: {exc}") from exc

    soup = BeautifulSoup(resp.text, "html.parser")
    corrected_query = extract_corrected_query(soup, query)

    raw_hits = []
    for block in soup.select(".api_subject_bx"):
        hit = parse_result_block(block, query)
        if hit is not None:
            raw_hits.append(hit)

    return corrected_query, raw_hits[:12]


def looks_like_story_title(text: str) -> bool:
    text = clean_text(text)
    if len(text) < 4 or len(text) > 120:
        return False
    if not re.search(r"[가-힣ぁ-ゔァ-ヴー一-龥A-Za-z]", text):
        return False
    if NOISE_TEXT_RE.search(text):
        return False
    if TITLE_NOISE_RE.search(text):
        return False
    if re.fullmatch(r"[A-Za-z0-9\s]+", text):
        return False
    if text.endswith(("블로그", "카페", "검색", "바로가기")):
        return False
    return True


def strip_title_suffixes(text: str) -> str:
    text = clean_text(text)
    text = LEADING_LABEL_RE.sub("", text)
    text = re.sub(r"\s+\|\s*[^|]*(교보문고|예스24|알라딘|리디북스)\s*$", "", text)
    text = re.sub(r"\s+라프텔\s*-\s*애니.*$", "", text)
    text = re.sub(r"\s+\|\s*.*블로그\s*$", "", text)
    text = re.sub(r"\s+(다시보기|미리보기)\s*$", "", text)
    previous = None
    while text != previous:
        previous = text
        text = REVIEW_SUFFIX_RE.sub("", text)
        for pattern in TITLE_SUFFIX_PATTERNS:
            text = pattern.sub("", text)
        text = clean_text(text)
    return text


def extract_title_variants(hit_title: str) -> list[str]:
    variants = []
    title = clean_text(hit_title)
    if not title:
        return variants

    for match in re.findall(r"[<〈《「『]\s*([^<>〈《「『」』》〉]{4,120}?)\s*[>〉》」』]", title):
        variants.append(clean_text(match))

    stripped = strip_title_suffixes(title)
    if stripped:
        variants.append(stripped)
    if stripped == title:
        variants.append(title)

    return [item for item in dedupe_keep_order(variants) if looks_like_story_title(item)]


def source_weight(url: str) -> float:
    domain = get_domain(url)
    for source_domain, weight in SOURCE_WEIGHTS.items():
        if domain.endswith(source_domain):
            return weight
    return 1.0


def score_title_candidate(candidate: str, hit: dict, title_input: str, corrected_query: str | None) -> float:
    title_text = clean_text(hit["title"])
    snippet_text = clean_text(hit["snippet"])
    candidate_norm = squash_text(candidate)
    input_norm = squash_text(corrected_query or title_input)
    title_norm = squash_text(title_text)
    overlap = query_overlap_ratio(candidate, corrected_query or title_input)

    score = source_weight(hit["url"])

    if candidate == title_text:
        score += 2.5
    if candidate_norm and candidate_norm in title_norm:
        score += 1.5
    if input_norm and input_norm in candidate_norm:
        score += 2.0
    if "웹소설" in title_text or "웹소설" in snippet_text:
        score += 1.5
    if "라이트 노벨" in snippet_text or "소설가가 되자" in snippet_text:
        score += 2.0
    if "[단행본]" in title_text:
        score += 0.5
    if re.search(r"(리뷰|후기|감상|정리|정보)", title_text):
        score -= 1.0
    if re.search(r"(애니|애니메이션|만화)", title_text):
        score -= 0.5
    if len(candidate) >= 10:
        score += 0.5
    score += overlap * 3.0

    return score


def estimate_title_candidates(
    hits: list[dict], title_input: str, corrected_query: str | None
) -> list[str]:
    total_scores: dict[str, float] = defaultdict(float)
    evidence_counts: dict[str, int] = defaultdict(int)
    best_display: dict[str, str] = {}
    best_display_score: dict[str, float] = defaultdict(float)

    for hit in hits:
        for candidate in extract_title_variants(hit["title"]):
            if query_overlap_ratio(candidate, corrected_query or title_input) < 0.45:
                continue

            key = title_key(candidate)
            if not key:
                continue

            score = score_title_candidate(candidate, hit, title_input, corrected_query)
            total_scores[key] += score
            evidence_counts[key] += 1

            if score > best_display_score[key] or (
                score == best_display_score[key] and len(candidate) > len(best_display.get(key, ""))
            ):
                best_display[key] = candidate
                best_display_score[key] = score

    ranked_keys = sorted(
        total_scores,
        key=lambda key: (total_scores[key], evidence_counts[key], len(best_display[key])),
        reverse=True,
    )

    if not ranked_keys:
        return []

    best_score = total_scores[ranked_keys[0]]
    score_cutoff = max(3.5, best_score * 0.55)

    return [
        best_display[key]
        for key in ranked_keys
        if total_scores[key] >= score_cutoff
    ][:5]


@app.post("/api/search/ko-raw", response_model=SearchResponse)
def search_ko_raw(req: SearchRequest):
    title_input = req.title_input.strip()
    if not title_input:
        raise HTTPException(status_code=400, detail="title_input is required")

    try:
        corrected_query, first_hits = search_naver_web_raw(title_input)
    except HTTPException:
        raise

    seed_query = corrected_query or title_input
    queries = dedupe_keep_order(
        [
            title_input,
            seed_query,
            f"{seed_query} 소설",
            f"{seed_query} 웹소설",
        ]
    )

    seen = set()
    merged = []
    initial_map = {title_input: first_hits}

    for query in queries:
        try:
            hits = initial_map.get(query)
            if hits is None:
                page_corrected_query, hits = search_naver_web_raw(query)
                if corrected_query is None and page_corrected_query:
                    corrected_query = page_corrected_query
        except HTTPException:
            continue

        for hit in hits:
            key = (hit["title"], hit["url"])
            if key in seen:
                continue
            seen.add(key)
            merged.append(hit)

    title_candidates = estimate_title_candidates(merged, title_input, corrected_query)
    estimated_title = title_candidates[0] if title_candidates else None

    return {
        "title_input": title_input,
        "corrected_query": corrected_query if corrected_query != title_input else None,
        "estimated_title": estimated_title,
        "title_candidates": title_candidates,
        "raw_hits": merged[:15],
    }


@app.post("/api/search/jp-candidates", response_model=JpCandidateResponse)
def search_jp_candidates(req: JpCandidateRequest):
    normalized_ko = req.normalized_ko.strip()
    if not normalized_ko:
        raise HTTPException(status_code=400, detail="normalized_ko is required")

    return ask_jp_title_candidates(normalized_ko, req.raw_hits)


@app.post("/api/translate/jp-titles", response_model=JpTitleTranslationResponse)
def translate_jp_titles(req: JpTitleTranslationRequest):
    titles = [clean_text(title) for title in req.titles]
    titles = [title for title in titles if title]
    if not titles:
        raise HTTPException(status_code=400, detail="titles is required")

    return translate_jp_titles_to_ko(titles)


@app.post("/api/translate/jp-titles/cache", response_model=CachedJpTitleTranslationResponse)
def fetch_cached_jp_title_translations(req: JpTitleTranslationRequest):
    titles = [clean_text(title) for title in req.titles]
    titles = [title for title in titles if title]
    if not titles:
        raise HTTPException(status_code=400, detail="titles is required")

    return fetch_or_queue_cached_jp_title_translations(titles)


@app.post("/api/translate/novel-episode", response_model=EpisodeTranslationResponse)
def translate_novel_episode(req: EpisodeTranslationRequest):
    episode_title_jp = clean_text(req.episode_title_jp)
    body_jp = req.body_jp.strip()
    if not episode_title_jp:
        raise HTTPException(status_code=400, detail="episode_title_jp is required")
    if not body_jp:
        raise HTTPException(status_code=400, detail="body_jp is required")

    return translate_episode_to_ko(episode_title_jp, body_jp, req.ncode)


@app.get("/api/library/novels", response_model=LibraryNovelListResponse)
def list_library_novels():
    rows = fetch_library_novel_rows()
    return {"items": [serialize_library_novel(row) for row in rows]}


@app.get("/api/library/novels/{ncode}", response_model=LibraryNovelDetailResponse)
def get_library_novel(ncode: str):
    return fetch_library_novel_detail_by_ncode(ncode)


@app.get("/api/library/latest-ranking", response_model=LatestRankingResponse)
def get_library_latest_ranking(
    period: str = "monthly",
    genre: int = 201,
    month: str | None = None,
):
    return fetch_latest_ranked_novels(period, genre, month)


@app.get("/api/library/novels/{ncode}/episodes", response_model=LibraryEpisodeListResponse)
def list_library_novel_episodes(ncode: str):
    rows = fetch_library_episode_rows(ncode)
    return {"items": [serialize_library_episode(row) for row in rows]}


@app.get(
    "/api/library/novels/{ncode}/translation-terms",
    response_model=TranslationTermListResponse,
)
def list_library_translation_terms(ncode: str):
    normalized_ncode = normalize_ncode(ncode)
    rows = fetch_translation_term_rows([normalized_ncode])
    return {"items": [serialize_translation_term(row) for row in rows]}


@app.post(
    "/api/library/novels/{ncode}/translation-terms",
    response_model=TranslationTermResponse,
)
def create_or_update_library_translation_term(ncode: str, req: TranslationTermUpsertRequest):
    return upsert_translation_term(ncode, req)


@app.post("/api/library/novels", response_model=LibraryNovelResponse)
def create_or_update_library_novel(req: LibraryNovelUpsertRequest):
    return upsert_library_novel(req)


@app.post("/api/library/novels/{ncode}/download-next", response_model=DownloadNextEpisodeResponse)
def download_library_novel_next_episode(ncode: str):
    return download_next_narou_episode(ncode)


@app.post(
    "/api/library/novels/{ncode}/translate-next",
    response_model=TranslateNextEpisodeResponse,
)
def translate_library_novel_next_episode(ncode: str):
    return translate_next_saved_episode(ncode)


@app.post(
    "/api/library/novels/{ncode}/download-batch-raw",
    response_model=RawBatchDownloadResponse,
)
def download_library_novel_raw_batch(ncode: str, req: RawBatchDownloadRequest):
    return download_narou_raw_episode_batch(ncode, req)


@app.post(
    "/api/library/novels/{ncode}/translate-batch",
    response_model=TranslateBatchResponse,
)
def translate_library_novel_batch(ncode: str, req: TranslateBatchRequest):
    return translate_saved_episode_batch(ncode, req)


@app.get(
    "/api/library/novels/{ncode}/translate-job",
    response_model=TranslationJobStatusResponse,
)
def get_library_novel_translation_job(ncode: str):
    job = get_translation_job_state(ncode)
    if job is None:
        raise HTTPException(status_code=404, detail="translation job not found")
    return job


@app.post(
    "/api/library/novels/{ncode}/translate-job/start",
    response_model=TranslationJobStatusResponse,
)
def start_library_novel_translation_job(ncode: str, req: TranslateJobStartRequest):
    return start_translation_job(ncode, req)


@app.post(
    "/api/library/novels/{ncode}/translate-job/stop",
    response_model=TranslationJobStatusResponse,
)
def stop_library_novel_translation_job(ncode: str):
    return stop_translation_job(ncode)


@app.post(
    "/api/library/novels/{ncode}/refresh-info",
    response_model=LibraryNovelRefreshResponse,
)
def refresh_library_novel_info(ncode: str):
    return refresh_library_novel_info_from_narou(ncode)


@app.get("/api/manga/search", response_model=MangaSearchResponse)
def search_manga(query: str):
    url = f"https://rawkuma.net/?s={quote(query)}"
    try:
        resp = requests.get(url, headers=NAVER_HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"rawkuma request failed: {exc}") from exc

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []
    
    # Rawkuma 검색 결과 파싱 (bsx 클래스 기반)
    for item in soup.select(".bsx"):
        a_tag = item.select_one("a")
        if not a_tag:
            continue
            
        manga_url = a_tag.get("href", "")
        title = a_tag.get("title", "")
        img_tag = item.select_one("img")
        thumbnail = img_tag.get("src", "") if img_tag else ""
        
        if not title:
            tt = item.select_one(".tt")
            if tt:
                title = tt.get_text(strip=True)
                
        if title and manga_url:
            results.append(MangaSearchItem(
                title=clean_text(title),
                url=manga_url,
                thumbnail=thumbnail
            ))
            
    return {"items": results}


class MangaLibraryUpsertRequest(BaseModel):
    title: str
    title_ko: str | None = None
    url: str
    thumbnail: str | None = None
    provider: str = "rawkuma"
    summary: str | None = None
    summary_ko: str | None = None
    alternative_title: str | None = None
    author: str | None = None
    artist: str | None = None
    genres: str | None = None
    status: str | None = None
    serialization: str | None = None
    source_title_input: str | None = None
    corrected_query: str | None = None
    selected_candidate: str | None = None
    selected_jp_candidate: str | None = None
    selected_jp_candidate_kind: str | None = None


class MangaLibraryTitleUpdateRequest(BaseModel):
    title: str
    title_ko: str | None = None


class MangaLibraryResponse(BaseModel):
    manga_id: str
    title: str
    title_ko: str | None = None
    url: str
    thumbnail: str | None
    provider: str
    summary: str | None = None
    summary_ko: str | None = None
    alternative_title: str | None = None
    author: str | None = None
    artist: str | None = None
    genres: str | None = None
    status: str | None = None
    serialization: str | None = None
    source_title_input: str | None = None
    corrected_query: str | None = None
    selected_candidate: str | None = None
    selected_jp_candidate: str | None = None
    selected_jp_candidate_kind: str | None = None
    total_episodes: int = 0
    downloaded_episodes: int = 0
    pending_episodes: int = 0
    skipped_episodes: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class MangaLibraryListResponse(BaseModel):
    items: List[MangaLibraryResponse]


class MangaLibraryEpisodeResponse(BaseModel):
    id: int
    manga_id: str
    episode_no: int
    episode_title: str
    episode_url: str
    status: str
    image_count: int = 0
    ocr_page_count: int = 0
    ocr_block_count: int = 0
    recognized_block_count: int = 0
    translated_block_count: int = 0
    rendered_page_count: int = 0
    ocr_status: str = "not_started"
    ocr_detection_source: str | None = None
    translation_status: str = "not_started"
    render_status: str = "not_started"
    created_at: str | None = None
    updated_at: str | None = None


class MangaLibraryEpisodeListResponse(BaseModel):
    items: List[MangaLibraryEpisodeResponse]


class MangaOcrBlockResponse(BaseModel):
    id: int
    page_id: int
    block_no: int
    bbox_x: int
    bbox_y: int
    bbox_width: int
    bbox_height: int
    text_original: str | None = None
    text_translated: str | None = None
    confidence: float | None = None
    detection_source: str = "heuristic"
    created_at: str | None = None
    updated_at: str | None = None


class MangaOcrPageResponse(BaseModel):
    id: int
    episode_id: int
    manga_id: str
    page_no: int
    image_url: str | None = None
    image_path: str
    width: int | None = None
    height: int | None = None
    status: str
    last_error: str | None = None
    block_count: int = 0
    blocks: List[MangaOcrBlockResponse] = []
    created_at: str | None = None
    updated_at: str | None = None


class MangaEpisodeOcrResponse(BaseModel):
    manga_id: str
    episode: MangaLibraryEpisodeResponse
    page_count: int = 0
    block_count: int = 0
    items: List[MangaOcrPageResponse]


class MangaEpisodeOcrPrepareResponse(BaseModel):
    manga_id: str
    episode: MangaLibraryEpisodeResponse
    page_count: int
    block_count: int
    lane: int | None = None


class MangaEpisodeOcrRunResponse(BaseModel):
    manga_id: str
    episode: MangaLibraryEpisodeResponse
    page_count: int
    block_count: int
    recognized_block_count: int
    lane: int | None = None


class MangaEpisodeOcrTranslateResponse(BaseModel):
    manga_id: str
    episode: MangaLibraryEpisodeResponse
    recognized_block_count: int
    translated_block_count: int


class MangaEpisodeOcrTranslateStatusResponse(BaseModel):
    manga_id: str
    episode_id: int
    episode_no: int | None = None
    state: str = "idle"
    total_blocks: int = 0
    completed_blocks: int = 0
    passthrough_block_count: int = 0
    current_chunk_index: int = 0
    total_chunks: int = 0
    current_chunk_block_count: int = 0
    retry_count: int = 0
    last_retry_message: str | None = None
    last_error: str | None = None
    updated_at: str | None = None


class MangaOcrBatchJobStartRequest(BaseModel):
    stage: str
    lane: int = 1


class MangaOcrBatchJobStopRequest(BaseModel):
    stage: str
    lane: int | None = None


class MangaOcrBatchJobStatusResponse(BaseModel):
    job_key: str
    manga_id: str
    stage: str
    lane: int
    status: str
    planned_episode_count: int = 0
    completed_episode_count: int = 0
    failed_episode_count: int = 0
    current_episode_no: int | None = None
    last_completed_episode_no: int | None = None
    last_error: str | None = None
    stopped_reason: str | None = None
    started_at: str | None = None
    updated_at: str | None = None
    finished_at: str | None = None


class MangaOcrBatchJobListResponse(BaseModel):
    items: List[MangaOcrBatchJobStatusResponse]


class MangaEpisodeRenderResponse(BaseModel):
    manga_id: str
    episode: MangaLibraryEpisodeResponse
    rendered_page_count: int
    output_dir: str
    sample_paths: List[str] = []
    overlay_block_count: int = 0
    footer_block_count: int = 0
    skipped_block_count: int = 0


class MangaEpisodeViewerPageResponse(BaseModel):
    page_no: int
    image_src: str
    mode: str


class MangaEpisodeViewerResponse(BaseModel):
    manga_id: str
    episode: MangaLibraryEpisodeResponse
    manga_title: str
    manga_title_ko: str | None = None
    view_mode: str
    available_modes: List[str] = []
    page_count: int
    items: List[MangaEpisodeViewerPageResponse]


class MangaEpisodeDownloadInfo(BaseModel):
    episode_id: int
    episode_no: int
    episode_title: str
    image_count: int


class MangaEpisodeDownloadResponse(BaseModel):
    manga: MangaLibraryResponse
    episode: MangaEpisodeDownloadInfo


class MangaEpisodeSkipResponse(BaseModel):
    manga: MangaLibraryResponse
    episode: MangaLibraryEpisodeResponse
    skipped: bool


class MangaBatchDownloadRequest(BaseModel):
    episode_count: int | None = None


class MangaBatchDownloadResponse(BaseModel):
    manga: MangaLibraryResponse
    episodes: List[MangaEpisodeDownloadInfo]
    requested_episode_count: int | None = None
    downloaded_episode_count: int
    stopped_reason: str | None = None


class MangaLibraryRefreshResponse(BaseModel):
    manga: MangaLibraryResponse
    fetched_count: int


class MangaLibraryStorageSyncResponse(BaseModel):
    manga: MangaLibraryResponse
    synced_episode_count: int
    image_upsert_count: int
    updated_ocr_page_count: int
    missing_storage_episode_count: int


class MangaLibraryMacMiniSyncResponse(BaseModel):
    manga: MangaLibraryResponse
    manga_id: str
    db_synced: bool
    storage_synced: bool
    db_exit_code: int
    storage_exit_code: int
    db_summary: str | None = None
    storage_summary: str | None = None


class MangaLibraryDeleteResponse(BaseModel):
    manga_id: str
    deleted: bool
    removed_source_dir: bool
    removed_rendered_dir: bool
    source_dir: str
    rendered_dir: str


class MangaLibraryCheckEpisodeItem(BaseModel):
    episode_id: int
    episode_no: int
    episode_title: str
    expected_count: int = 0
    actual_count: int = 0


class MangaLibraryHealthCheckResponse(BaseModel):
    manga_id: str
    source_ok_count: int
    source_missing_count: int
    source_missing_episodes: List[MangaLibraryCheckEpisodeItem] = []
    translation_complete_count: int
    translation_incomplete_count: int
    translation_incomplete_episodes: List[MangaLibraryCheckEpisodeItem] = []
    render_complete_count: int
    render_missing_count: int
    render_missing_episodes: List[MangaLibraryCheckEpisodeItem] = []


class AnimeLibraryAddRequest(BaseModel):
    url: str
    episode_no: int | None = None
    prefer_sd_m3u8: bool = False
    dry_run: bool = False


class AnimeLibraryEpisodeResponse(BaseModel):
    id: int
    anime_id: int
    episode_no: int
    episode_title: str
    episode_url: str
    m3u8_url: str
    subtitle_url: str | None = None
    thumbnail: str | None = None
    is_watched: bool = False
    reg_date: str | None = None
    updated_at: str | None = None


class AnimeLibraryResponse(BaseModel):
    id: int
    title: str
    m3u8_url: str
    subtitle_url: str | None = None
    original_url: str
    thumbnail: str | None = None
    is_watched: bool = False
    episode_count: int = 0
    latest_episode_no: int | None = None
    latest_episode_title: str | None = None
    latest_episode_url: str | None = None
    reg_date: str | None = None
    updated_at: str | None = None
    episodes: List[AnimeLibraryEpisodeResponse] = Field(default_factory=list)


class AnimeLibraryAddResponse(AnimeLibraryResponse):
    message: str


class AnimeLibraryListResponse(BaseModel):
    items: List[AnimeLibraryResponse]


class AnimeLibraryDeleteResponse(BaseModel):
    id: int
    deleted: bool


class AnimeLibraryMacMiniSyncResponse(BaseModel):
    anime: AnimeLibraryResponse
    anime_id: int
    db_synced: bool
    db_exit_code: int
    db_summary: str | None = None
    progress: dict | None = None


def generate_manga_id(url: str) -> str:
    return hashlib.md5(url.encode('utf-8')).hexdigest()[:16]


def has_matching_manga_episode_page_inventory(image_count: int, ocr_page_count: int) -> bool:
    if image_count <= 0:
        return ocr_page_count <= 0
    return ocr_page_count == image_count


def build_manga_episode_page_inventory_error_detail(image_count: int, ocr_page_count: int) -> str:
    return (
        f"OCR 준비 페이지 수({ocr_page_count})가 원본 이미지 수({image_count})와 다릅니다. "
        "OCR 다시 준비 후 다시 시도해주세요."
    )


def serialize_library_manga(row: dict) -> dict:
    total_episodes = int(row.get("total_episodes") or 0)
    downloaded_episodes = int(row.get("downloaded_episodes") or 0)
    pending_episodes = int(row.get("pending_episodes") or 0)
    skipped_episodes = int(row.get("skipped_episodes") or 0)

    return {
        "manga_id": row["manga_id"],
        "title": row.get("title") or "",
        "title_ko": row.get("title_ko"),
        "url": row.get("url") or "",
        "thumbnail": row.get("thumbnail"),
        "provider": row.get("provider") or "rawkuma",
        "summary": row.get("summary"),
        "summary_ko": row.get("summary_ko"),
        "alternative_title": row.get("alternative_title"),
        "author": row.get("author"),
        "artist": row.get("artist"),
        "genres": row.get("genres"),
        "status": row.get("status"),
        "serialization": row.get("serialization"),
        "source_title_input": row.get("source_title_input"),
        "corrected_query": row.get("corrected_query"),
        "selected_candidate": row.get("selected_candidate"),
        "selected_jp_candidate": row.get("selected_jp_candidate"),
        "selected_jp_candidate_kind": row.get("selected_jp_candidate_kind"),
        "total_episodes": total_episodes,
        "downloaded_episodes": downloaded_episodes,
        "pending_episodes": pending_episodes,
        "skipped_episodes": skipped_episodes,
        "created_at": format_db_datetime(row.get("created_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def fetch_library_manga_rows() -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        m.manga_id,
                        m.title,
                        m.title_ko,
                        m.url,
                        m.thumbnail,
                        m.provider,
                        m.summary,
                        m.summary_ko,
                        m.alternative_title,
                        m.author,
                        m.artist,
                        m.genres,
                        m.status,
                        m.serialization,
                        m.source_title_input,
                        m.corrected_query,
                        m.selected_candidate,
                        m.selected_jp_candidate,
                        m.selected_jp_candidate_kind,
                        m.created_at,
                        m.updated_at,
                        COUNT(e.id) AS total_episodes,
                        COUNT(CASE WHEN e.status = 'downloaded' THEN 1 END) AS downloaded_episodes,
                        COUNT(CASE WHEN e.status = 'pending' THEN 1 END) AS pending_episodes,
                        COUNT(CASE WHEN e.status = 'skipped' THEN 1 END) AS skipped_episodes
                    FROM manga_info AS m
                    LEFT JOIN manga_episode AS e
                        ON e.manga_id = m.manga_id
                    GROUP BY
                        m.manga_id,
                        m.title,
                        m.title_ko,
                        m.url,
                        m.thumbnail,
                        m.provider,
                        m.summary,
                        m.summary_ko,
                        m.alternative_title,
                        m.author,
                        m.artist,
                        m.genres,
                        m.status,
                        m.serialization,
                        m.source_title_input,
                        m.corrected_query,
                        m.selected_candidate,
                        m.selected_jp_candidate,
                        m.selected_jp_candidate_kind,
                        m.created_at,
                        m.updated_at
                    ORDER BY m.created_at DESC, m.manga_id DESC
                    """,
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_library_manga_by_id(manga_id: str) -> dict:
    rows = fetch_library_manga_rows()
    for row in rows:
        if row["manga_id"] == manga_id:
            return serialize_library_manga(row)

    raise HTTPException(status_code=404, detail="manga not found")


def fetch_library_manga_info_row(manga_id: str) -> dict | None:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT *
                    FROM manga_info
                    WHERE manga_id = %s
                    LIMIT 1
                    """,
                    (manga_id,),
                )
                return cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def serialize_anime_library_row(row: dict, episodes: list[dict] | None = None) -> dict:
    serialized_episodes = [
        serialize_anime_library_episode_row(episode_row)
        for episode_row in (episodes or [])
    ]
    episode_count = int(row.get("episode_count") or len(serialized_episodes) or 0)
    latest_episode_no = row.get("latest_episode_no")
    latest_episode_title = row.get("latest_episode_title")
    latest_episode_url = row.get("latest_episode_url")
    subtitle_url = normalize_anime_library_url(row.get("subtitle_url"))
    is_watched = bool(int(row.get("is_watched") or 0))

    if serialized_episodes:
        episode_count = len(serialized_episodes)
        latest_episode = serialized_episodes[-1]
        latest_episode_no = latest_episode["episode_no"]
        latest_episode_title = latest_episode["episode_title"]
        latest_episode_url = latest_episode["m3u8_url"]
        subtitle_url = subtitle_url or latest_episode.get("subtitle_url")
        is_watched = all(episode["is_watched"] for episode in serialized_episodes)

    return {
        "id": int(row["id"]),
        "title": row.get("title") or "",
        "m3u8_url": row.get("m3u8_url") or latest_episode_url or "",
        "subtitle_url": subtitle_url,
        "original_url": row.get("original_url") or "",
        "thumbnail": (
            get_anime_thumbnail_public_url(int(row["id"]))
            if normalize_anime_library_url(row.get("thumbnail"))
            else None
        ),
        "is_watched": is_watched,
        "episode_count": episode_count,
        "latest_episode_no": int(latest_episode_no) if latest_episode_no is not None else None,
        "latest_episode_title": latest_episode_title or None,
        "latest_episode_url": latest_episode_url or None,
        "reg_date": format_db_datetime(row.get("reg_date")),
        "updated_at": format_db_datetime(row.get("updated_at")),
        "episodes": serialized_episodes,
    }


def build_anime_library_episode_snapshot(episode: dict) -> dict[str, object]:
    episode_no = int(episode.get("episode_no") or 0)
    episode_title = clean_text(episode.get("episode_title") or "")
    if not episode_title and episode_no > 0:
        episode_title = f"{episode_no}화"

    return {
        "episode_no": episode_no,
        "episode_title": episode_title,
        "episode_url": normalize_anime_library_url(episode.get("episode_url")) or "",
        "m3u8_url": normalize_anime_library_url(episode.get("m3u8_url")) or "",
        "subtitle_url": normalize_anime_library_url(episode.get("subtitle_url")),
        "thumbnail": normalize_anime_library_url(episode.get("thumbnail")),
        "is_watched": bool(episode.get("is_watched")),
    }


def build_anime_library_entry_snapshot(
    *,
    title: str,
    m3u8_url: str | None,
    subtitle_url: str | None,
    original_url: str | None,
    thumbnail: str | None,
    is_watched: bool,
    episodes: list[dict],
) -> dict[str, object]:
    normalized_episodes = [
        build_anime_library_episode_snapshot(episode)
        for episode in episodes
    ]
    episode_count = len(normalized_episodes)
    latest_episode = normalized_episodes[-1] if normalized_episodes else None
    computed_is_watched = is_watched
    if normalized_episodes:
        computed_is_watched = all(bool(episode.get("is_watched")) for episode in normalized_episodes)

    return {
        "title": clean_text(title) or "",
        "m3u8_url": normalize_anime_library_url(m3u8_url) or "",
        "subtitle_url": normalize_anime_library_url(subtitle_url),
        "original_url": normalize_anime_library_url(original_url) or "",
        "thumbnail": normalize_anime_library_url(thumbnail),
        "is_watched": bool(computed_is_watched),
        "episode_count": episode_count,
        "latest_episode_no": latest_episode["episode_no"] if latest_episode else None,
        "latest_episode_title": latest_episode["episode_title"] if latest_episode else None,
        "latest_episode_url": latest_episode["m3u8_url"] if latest_episode else None,
        "episodes": normalized_episodes,
    }


def build_anime_library_entry_snapshot_from_row(
    row: dict,
    episodes: list[dict] | None = None,
) -> dict[str, object]:
    serialized_episodes = [
        build_anime_library_episode_snapshot(episode_row)
        for episode_row in (episodes or [])
    ]
    episode_count = int(row.get("episode_count") or len(serialized_episodes) or 0)
    latest_episode_no = row.get("latest_episode_no")
    latest_episode_title = row.get("latest_episode_title")
    latest_episode_url = normalize_anime_library_url(row.get("latest_episode_url"))
    is_watched = bool(int(row.get("is_watched") or 0))

    if serialized_episodes:
        episode_count = len(serialized_episodes)
        latest_episode = serialized_episodes[-1]
        latest_episode_no = latest_episode["episode_no"]
        latest_episode_title = latest_episode["episode_title"]
        latest_episode_url = latest_episode["m3u8_url"]
        is_watched = all(bool(episode.get("is_watched")) for episode in serialized_episodes)

    return {
        "title": clean_text(row.get("title") or ""),
        "m3u8_url": normalize_anime_library_url(row.get("m3u8_url")) or "",
        "subtitle_url": normalize_anime_library_url(row.get("subtitle_url")),
        "original_url": normalize_anime_library_url(row.get("original_url")) or "",
        "thumbnail": normalize_anime_library_url(row.get("thumbnail")),
        "is_watched": bool(is_watched),
        "episode_count": episode_count,
        "latest_episode_no": int(latest_episode_no) if latest_episode_no is not None else None,
        "latest_episode_title": latest_episode_title or None,
        "latest_episode_url": latest_episode_url or None,
        "episodes": serialized_episodes,
    }


def build_anime_library_preview_response(
    metadata: dict,
    *,
    message: str,
) -> dict:
    raw_episodes: list[dict] = []
    for index, episode in enumerate(list(metadata.get("episodes") or []), start=1):
        episode_no = int(episode.get("episode_no") or index)
        episode_title = clean_text(episode.get("episode_title") or "") or (
            f"{episode_no}화" if episode_no > 0 else ""
        )
        raw_episodes.append(
            {
                "id": index,
                "anime_id": 0,
                "episode_no": episode_no,
                "episode_title": episode_title,
                "episode_url": normalize_anime_library_url(episode.get("episode_url")) or "",
                "m3u8_url": normalize_anime_library_url(episode.get("m3u8_url")) or "",
                "subtitle_url": normalize_anime_library_url(episode.get("subtitle_url")),
                "thumbnail": normalize_anime_library_url(episode.get("thumbnail")),
                "is_watched": bool(episode.get("is_watched")),
                "reg_date": None,
                "updated_at": None,
            }
        )

    episode_count = len(raw_episodes)
    latest_episode = raw_episodes[-1] if raw_episodes else None
    row = {
        "id": 0,
        "title": clean_text(metadata.get("title") or "") or "",
        "m3u8_url": normalize_anime_library_url(metadata.get("m3u8_url")) or "",
        "subtitle_url": normalize_anime_library_url(metadata.get("subtitle_url")),
        "original_url": normalize_anime_library_url(metadata.get("original_url")) or "",
        "thumbnail": normalize_anime_library_url(metadata.get("thumbnail")),
        "is_watched": bool(metadata.get("is_watched")),
        "episode_count": episode_count,
        "latest_episode_no": latest_episode["episode_no"] if latest_episode else None,
        "latest_episode_title": latest_episode["episode_title"] if latest_episode else None,
        "latest_episode_url": latest_episode["m3u8_url"] if latest_episode else None,
        "reg_date": None,
        "updated_at": None,
    }
    preview = serialize_anime_library_row(row, episodes=raw_episodes)
    preview["id"] = 0
    preview["message"] = message
    return preview


def fetch_anime_library_rows() -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        a.id,
                        a.title,
                        a.m3u8_url,
                        a.subtitle_url,
                        a.original_url,
                        a.thumbnail,
                        COALESCE(summary.all_watched, a.is_watched) AS is_watched,
                        a.reg_date,
                        a.updated_at,
                        COALESCE(summary.episode_count, 0) AS episode_count,
                        summary.latest_episode_no,
                        latest.episode_title AS latest_episode_title,
                        latest.m3u8_url AS latest_episode_url
                    FROM anime_library AS a
                    LEFT JOIN (
                        SELECT
                            anime_id,
                            COUNT(*) AS episode_count,
                            MAX(episode_no) AS latest_episode_no,
                            CASE
                                WHEN SUM(CASE WHEN is_watched = 0 THEN 1 ELSE 0 END) = 0
                                THEN 1
                                ELSE 0
                            END AS all_watched
                        FROM anime_library_episode
                        GROUP BY anime_id
                    ) AS summary
                        ON summary.anime_id = a.id
                    LEFT JOIN anime_library_episode AS latest
                        ON latest.anime_id = a.id
                       AND latest.episode_no = summary.latest_episode_no
                    ORDER BY a.reg_date DESC, a.id DESC
                    """
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_anime_library_row_by_id(anime_id: int) -> dict:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        a.id,
                        a.title,
                        a.m3u8_url,
                        a.subtitle_url,
                        a.original_url,
                        a.thumbnail,
                        COALESCE(summary.all_watched, a.is_watched) AS is_watched,
                        a.reg_date,
                        a.updated_at,
                        COALESCE(summary.episode_count, 0) AS episode_count,
                        summary.latest_episode_no,
                        latest.episode_title AS latest_episode_title,
                        latest.m3u8_url AS latest_episode_url
                    FROM anime_library AS a
                    LEFT JOIN (
                        SELECT
                            anime_id,
                            COUNT(*) AS episode_count,
                            MAX(episode_no) AS latest_episode_no,
                            CASE
                                WHEN SUM(CASE WHEN is_watched = 0 THEN 1 ELSE 0 END) = 0
                                THEN 1
                                ELSE 0
                            END AS all_watched
                        FROM anime_library_episode
                        GROUP BY anime_id
                    ) AS summary
                        ON summary.anime_id = a.id
                    LEFT JOIN anime_library_episode AS latest
                        ON latest.anime_id = a.id
                       AND latest.episode_no = summary.latest_episode_no
                    WHERE a.id = %s
                    LIMIT 1
                    """,
                    (anime_id,),
                )
                row = cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    if not row:
        raise HTTPException(status_code=404, detail="anime not found")

    return row


def fetch_anime_library_row_by_original_url(original_url: str) -> dict:
    normalized_url = normalize_anime_library_url(original_url)
    if not normalized_url:
        raise HTTPException(status_code=404, detail="anime not found")

    if is_anime_library_series_url(normalized_url):
        normalized_url = build_anime_library_series_root_url(normalized_url) or normalized_url

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        id,
                        title,
                        m3u8_url,
                        subtitle_url,
                        original_url,
                        thumbnail,
                        is_watched,
                        reg_date,
                        updated_at
                    FROM anime_library
                    WHERE original_url = %s
                    LIMIT 1
                    """,
                    (normalized_url,),
                )
                row = cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    if not row:
        raise HTTPException(status_code=404, detail="anime not found")

    return row


def fetch_anime_library_row_by_m3u8_url(m3u8_url: str) -> dict:
    normalized_url = normalize_anime_library_url(m3u8_url)
    if not normalized_url:
        raise HTTPException(status_code=404, detail="anime not found")

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        id,
                        title,
                        m3u8_url,
                        subtitle_url,
                        original_url,
                        thumbnail,
                        is_watched,
                        reg_date,
                        updated_at
                    FROM anime_library
                    WHERE m3u8_url = %s
                    LIMIT 1
                    """,
                    (normalized_url,),
                )
                row = cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    if not row:
        raise HTTPException(status_code=404, detail="anime not found")

    return row


def normalize_anime_library_url(value: str | None) -> str | None:
    normalized = normalize_db_text(value)
    if not normalized:
        return None

    if normalized.startswith(("http://", "https://")):
        normalized = normalized.rstrip("/")

    return normalized or None


def is_anime_library_series_url(source_url: str) -> bool:
    normalized_url = normalize_anime_library_url(source_url)
    if not normalized_url:
        return False

    parsed = urlparse(normalized_url)
    return bool(re.search(r"(?i)/k\d+$", parsed.path or ""))


def build_anime_library_series_root_url(source_url: str) -> str | None:
    normalized_url = normalize_anime_library_url(source_url)
    if not normalized_url:
        return None

    parsed = urlparse(normalized_url)
    if not re.search(r"(?i)/k\d+$", parsed.path or ""):
        return normalized_url

    root_path = re.sub(r"(?i)/k\d+$", "/k1", parsed.path or "", count=1)
    return parsed._replace(path=root_path).geturl()


def build_anime_library_episode_url(source_url: str, episode_no: int) -> str | None:
    if episode_no <= 0:
        return None

    normalized_url = normalize_anime_library_url(source_url)
    if not normalized_url:
        return None

    parsed = urlparse(normalized_url)
    if re.search(r"(?i)/k\d+$", parsed.path or ""):
        episode_path = re.sub(
            r"(?i)/k\d+$",
            f"/k{episode_no}",
            parsed.path or "",
            count=1,
        )
        return parsed._replace(path=episode_path).geturl()

    if parsed.path.lower().endswith(".m3u8"):
        return normalized_url if episode_no == 1 else None

    return normalized_url if episode_no == 1 else None


def extract_anime_library_thumbnail_from_html(page_html: str, source_url: str) -> str | None:
    soup = BeautifulSoup(page_html, "html.parser")
    selectors = [
        'meta[property="og:image"]',
        'meta[property="og:image:secure_url"]',
        'meta[name="twitter:image"]',
        'meta[name="twitter:image:src"]',
        'meta[property="twitter:image"]',
    ]
    for selector in selectors:
        node = soup.select_one(selector)
        if node is None:
            continue

        candidate = normalize_db_text(node.get("content"))
        if not candidate:
            continue

        if not is_absolute_http_url(candidate):
            candidate = urljoin(source_url, candidate)
        return candidate

    normalized_html = unescape(page_html).replace("\\/", "/")
    for pattern in (
        r'"vod_pic"\s*:\s*"([^"]+)"',
        r'"vod_poster"\s*:\s*"([^"]+)"',
        r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']',
    ):
        match = re.search(pattern, normalized_html, flags=re.IGNORECASE | re.DOTALL)
        if not match:
            continue

        candidate = clean_text(unescape(match.group(1)).replace("\\/", "/"))
        if not candidate:
            continue

        if not is_absolute_http_url(candidate):
            candidate = urljoin(source_url, candidate)
        return candidate

    return None


def build_anime_library_vtt_variants(candidate_url: str) -> list[str]:
    normalized_url = clean_text(candidate_url)
    if not normalized_url:
        return []

    return dedupe_keep_order([normalized_url])


def select_anime_library_vtt_url(candidate_urls: list[str]) -> str | None:
    normalized_candidates: list[str] = []
    for candidate_url in candidate_urls:
        normalized_url = normalize_db_text(candidate_url)
        if not normalized_url or ".vtt" not in normalized_url.lower():
            continue
        normalized_candidates.extend(build_anime_library_vtt_variants(normalized_url))

    for candidate_url in dedupe_keep_order(normalized_candidates):
        if ".vtt" in candidate_url.lower():
            return candidate_url

    return None


def score_anime_library_vtt_candidate(candidate: dict) -> tuple[int, int]:
    candidate_url = clean_text(candidate.get("url") or "")
    parsed = urlparse(candidate_url)
    path = (parsed.path or "").lower()
    host = (parsed.netloc or "").lower()
    frame_url = clean_text(candidate.get("frame_url") or "").lower()
    kind = clean_text(candidate.get("kind") or "").lower()
    status = candidate.get("status")
    sequence = int(candidate.get("sequence") or 0)

    score = 0
    if path.endswith(".vtt"):
        score += 1000
    elif ".vtt" in path:
        score += 700

    if "sub" in host:
        score += 80
    if "/s/" in path:
        score += 50
    if "playhd2.php" in frame_url:
        score += 40
    if kind == "response":
        score += 40
    if status == 200:
        score += 60
    elif isinstance(status, int) and status >= 400:
        score -= 200

    score += min(sequence, 100)
    return score, sequence


def pick_best_anime_library_vtt_candidate(candidates: list[dict]) -> dict | None:
    best_candidate: dict | None = None
    best_score: tuple[int, int] | None = None
    for candidate in candidates:
        candidate_url = clean_text(candidate.get("url") or "")
        if not candidate_url or ".vtt" not in candidate_url.lower():
            continue

        score = score_anime_library_vtt_candidate(candidate)
        if best_candidate is None or score > best_score:
            best_candidate = candidate
            best_score = score

    return best_candidate


def extract_anime_library_vtt_url(
    page_html: str,
    source_url: str,
    *,
    depth: int = 0,
    seen_urls: set[str] | None = None,
) -> str | None:
    normalized_source_url = clean_text(source_url)
    normalized_html = unescape(page_html).replace("\\/", "/")
    candidate_values = collect_anime_library_candidate_values(normalized_html)
    seen_urls = set(seen_urls or set())
    seen_urls.add(normalized_source_url)
    nested_page_urls: list[str] = []

    for tag_name, candidate_value in candidate_values:
        candidate_url = normalize_anime_library_candidate_url(candidate_value, source_url)
        if not candidate_url:
            continue

        if ".vtt" in candidate_url.lower():
            for variant_url in build_anime_library_vtt_variants(candidate_url):
                if ".vtt" in variant_url.lower():
                    return variant_url

        if depth < 2 and candidate_url not in seen_urls and should_follow_anime_library_nested_page(
            candidate_value,
            candidate_url,
            tag_name,
        ):
            nested_page_urls.append(candidate_url)

    for pattern in ANIME_LIBRARY_VTT_PATTERNS:
        for match in re.finditer(pattern, normalized_html, flags=re.IGNORECASE):
            candidate_url = urljoin(source_url, match.group(0))
            for variant_url in build_anime_library_vtt_variants(candidate_url):
                if ".vtt" in variant_url.lower():
                    return variant_url

    if depth < 2:
        for nested_page_url in dedupe_keep_order(nested_page_urls):
            if nested_page_url in seen_urls:
                continue
            try:
                nested_html = fetch_anime_library_source_html(nested_page_url)
            except HTTPException:
                continue

            nested_seen_urls = set(seen_urls)
            nested_seen_urls.add(nested_page_url)
            nested_candidate = extract_anime_library_vtt_url(
                nested_html,
                nested_page_url,
                depth=depth + 1,
                seen_urls=nested_seen_urls,
            )
            if nested_candidate:
                return nested_candidate

    return None


def serialize_anime_library_episode_row(row: dict) -> dict:
    episode_no = int(row.get("episode_no") or 0)
    episode_title = clean_text(row.get("episode_title") or "")
    if not episode_title:
      episode_title = f"{episode_no}화" if episode_no > 0 else ""

    return {
        "id": int(row["id"]),
        "anime_id": int(row["anime_id"]),
        "episode_no": episode_no,
        "episode_title": episode_title,
        "episode_url": row.get("episode_url") or "",
        "m3u8_url": row.get("m3u8_url") or "",
        "subtitle_url": normalize_anime_library_url(row.get("subtitle_url")),
        "thumbnail": normalize_anime_library_url(row.get("thumbnail")),
        "is_watched": bool(int(row.get("is_watched") or 0)),
        "reg_date": format_db_datetime(row.get("reg_date")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def anime_library_index_exists(cursor, index_name: str) -> bool:
    cursor.execute(
        """
        SHOW INDEX FROM anime_library
        WHERE Key_name = %s
        """,
        (index_name,),
    )
    return cursor.fetchone() is not None


def dedupe_anime_library_rows(cursor) -> None:
    cursor.execute(
        """
        SELECT
            id,
            original_url,
            m3u8_url
        FROM anime_library
        ORDER BY reg_date DESC, id DESC
        """
    )
    rows = cursor.fetchall() or []
    seen_original_urls: set[str] = set()
    seen_m3u8_urls: set[str] = set()
    duplicate_ids: list[int] = []

    for row in rows:
        row_id = int(row.get("id") or 0)
        original_url = normalize_anime_library_url(row.get("original_url"))
        m3u8_url = normalize_anime_library_url(row.get("m3u8_url"))
        if row_id <= 0:
            continue

        if (
            (original_url and original_url in seen_original_urls)
            or (m3u8_url and m3u8_url in seen_m3u8_urls)
        ):
            duplicate_ids.append(row_id)
            continue

        if original_url:
            seen_original_urls.add(original_url)
        if m3u8_url:
            seen_m3u8_urls.add(m3u8_url)

    if not duplicate_ids:
        return

    cursor.execute(
        f"""
        DELETE FROM anime_library
        WHERE id IN ({",".join(["%s"] * len(duplicate_ids))})
        """,
        tuple(duplicate_ids),
    )


def anime_library_episode_index_exists(cursor, index_name: str) -> bool:
    cursor.execute(
        """
        SHOW INDEX FROM anime_library_episode
        WHERE Key_name = %s
        """,
        (index_name,),
    )
    return cursor.fetchone() is not None


def fetch_anime_library_episode_rows(anime_id: int) -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        id,
                        anime_id,
                        episode_no,
                        episode_title,
                        episode_url,
                        m3u8_url,
                        subtitle_url,
                        thumbnail,
                        is_watched,
                        reg_date,
                        updated_at
                    FROM anime_library_episode
                    WHERE anime_id = %s
                    ORDER BY episode_no ASC, id ASC
                    """,
                    (anime_id,),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def migrate_legacy_anime_library_episodes(cursor) -> None:
    cursor.execute(
        """
        SELECT
            id,
            title,
            m3u8_url,
            subtitle_url,
            original_url,
            thumbnail,
            is_watched,
            reg_date
        FROM anime_library
        ORDER BY reg_date ASC, id ASC
        """
    )
    legacy_rows = cursor.fetchall() or []
    for row in legacy_rows:
        anime_id = int(row.get("id") or 0)
        if anime_id <= 0:
            continue

        cursor.execute(
            """
            SELECT id
            FROM anime_library_episode
            WHERE anime_id = %s
              AND episode_no = 1
            LIMIT 1
            """,
            (anime_id,),
        )
        if cursor.fetchone():
            continue

        cursor.execute(
            """
            INSERT INTO anime_library_episode (
                anime_id,
                episode_no,
                episode_title,
                episode_url,
                m3u8_url,
                subtitle_url,
                thumbnail,
                is_watched
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                anime_id,
                1,
                clean_text(row.get("title") or "") or "1화",
                normalize_anime_library_url(row.get("original_url")) or normalize_db_text(row.get("original_url")) or "",
                normalize_anime_library_url(row.get("m3u8_url")) or normalize_db_text(row.get("m3u8_url")) or "",
                normalize_anime_library_url(row.get("subtitle_url")),
                normalize_anime_library_url(row.get("thumbnail")),
                1 if bool(int(row.get("is_watched") or 0)) else 0,
            ),
        )


def ensure_anime_library_schema(cursor) -> None:
    cursor.execute(
        """
        ALTER TABLE anime_library
        ADD COLUMN IF NOT EXISTS thumbnail VARCHAR(512) NULL AFTER original_url
        """
    )
    cursor.execute(
        """
        ALTER TABLE anime_library
        ADD COLUMN IF NOT EXISTS subtitle_url VARCHAR(1024) NULL AFTER m3u8_url
        """
    )
    cursor.execute(
        """
        ALTER TABLE anime_library
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS anime_library_episode (
            id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            anime_id BIGINT NOT NULL,
            episode_no INT NOT NULL,
            episode_title VARCHAR(255) NOT NULL DEFAULT '',
            episode_url VARCHAR(1024) NOT NULL,
            m3u8_url VARCHAR(1024) NOT NULL,
            subtitle_url VARCHAR(1024) NULL,
            thumbnail VARCHAR(512) NULL,
            is_watched TINYINT(1) NOT NULL DEFAULT 0,
            reg_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_anime_library_episode_anime_episode (anime_id, episode_no),
            UNIQUE KEY uq_anime_library_episode_episode_url (episode_url),
            UNIQUE KEY uq_anime_library_episode_m3u8_url (m3u8_url),
            CONSTRAINT fk_anime_library_episode_anime_id
                FOREIGN KEY (anime_id) REFERENCES anime_library(id)
                ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    cursor.execute(
        """
        ALTER TABLE anime_library_episode
        ADD COLUMN IF NOT EXISTS subtitle_url VARCHAR(1024) NULL AFTER m3u8_url
        """
    )
    dedupe_anime_library_rows(cursor)
    migrate_legacy_anime_library_episodes(cursor)
    if not anime_library_index_exists(cursor, "uq_anime_library_original_url"):
        cursor.execute(
            """
            ALTER TABLE anime_library
            ADD UNIQUE KEY uq_anime_library_original_url (original_url)
            """
        )
    if not anime_library_index_exists(cursor, "uq_anime_library_m3u8_url"):
        cursor.execute(
            """
            ALTER TABLE anime_library
            ADD UNIQUE KEY uq_anime_library_m3u8_url (m3u8_url)
            """
        )


def infer_anime_library_title_from_url(source_url: str) -> str:
    parsed = urlparse(source_url)
    base_name = os.path.basename(parsed.path.rstrip("/"))
    base_name = os.path.splitext(base_name)[0]
    base_name = clean_text(base_name.replace("-", " ").replace("_", " "))
    if base_name.lower() in {"", "index", "master", "playlist", "stream", "video"}:
        base_name = ""

    if base_name:
        return base_name

    host = clean_text((parsed.netloc or "").replace("www.", ""))
    return host or "애니메이션"


def extract_anime_library_title_from_html(page_html: str, source_url: str) -> str:
    soup = BeautifulSoup(page_html, "html.parser")
    selectors = [
        'meta[property="og:title"]',
        'meta[name="twitter:title"]',
        'meta[property="twitter:title"]',
        "title",
        "h1",
    ]
    for selector in selectors:
        node = soup.select_one(selector)
        if node is None:
            continue

        if node.name == "meta":
            candidate = normalize_db_text(node.get("content"))
        else:
            candidate = clean_text(node.get_text(" ", strip=True))

        if candidate:
            return candidate

    return infer_anime_library_title_from_url(source_url)


ANIME_LIBRARY_URL_HINT_ATTRS = (
    "src",
    "href",
    "data-src",
    "data-url",
    "data-file",
    "data-source",
    "data-player",
    "data-m3u8",
    "data-hls",
    "file",
    "content",
)
ANIME_LIBRARY_M3U8_PATTERNS = (
    r"https?://[^\s\"'<>]+?\.m3u8(?:\?[^\s\"'<>]*)?",
    r"//[^\s\"'<>]+?\.m3u8(?:\?[^\s\"'<>]*)?",
    r"/[^\s\"'<>]+?\.m3u8(?:\?[^\s\"'<>]*)?",
)
ANIME_LIBRARY_VTT_PATTERNS = (
    r"https?://[^\s\"'<>]+?\.vtt(?:\?[^\s\"'<>]*)?",
    r"//[^\s\"'<>]+?\.vtt(?:\?[^\s\"'<>]*)?",
    r"/[^\s\"'<>]+?\.vtt(?:\?[^\s\"'<>]*)?",
)


def collect_anime_library_candidate_values(
    page_html: str,
) -> list[tuple[str, str]]:
    normalized_html = unescape(page_html).replace("\\/", "/")
    soup = BeautifulSoup(normalized_html, "html.parser")
    candidate_values: list[tuple[str, str]] = []
    seen_values: set[str] = set()

    for tag in soup.select("iframe, video, video source, source, track, script, meta, a"):
        tag_name = (tag.name or "").lower()
        for attr_name in ANIME_LIBRARY_URL_HINT_ATTRS:
            value = clean_text(unescape(str(tag.get(attr_name) or "")).replace("\\/", "/"))
            if value and value not in seen_values:
                candidate_values.append((tag_name, value))
                seen_values.add(value)

        if tag_name == "script":
            script_text = clean_text(tag.get_text(" ", strip=True))
            if script_text and script_text not in seen_values:
                candidate_values.append((tag_name, script_text))
                seen_values.add(script_text)

    return candidate_values


def normalize_anime_library_candidate_url(candidate_value: str, source_url: str) -> str | None:
    normalized_value = clean_text(unescape(candidate_value).replace("\\/", "/"))
    if not normalized_value:
        return None

    lowered = normalized_value.lower()
    if lowered.startswith(("blob:", "data:", "javascript:", "about:")):
        return None

    if lowered.startswith(("http://", "https://", "//", "/")):
        return urljoin(source_url, normalized_value)

    if " " not in normalized_value and any(separator in normalized_value for separator in ("/", "?", ".")):
        return urljoin(source_url, normalized_value)

    return None


def build_anime_library_m3u8_variants(
    candidate_url: str,
    *,
    prefer_sd_m3u8: bool = False,
) -> list[str]:
    normalized_url = clean_text(candidate_url)
    if not normalized_url:
        return []

    variants = [normalized_url]
    parsed = urlparse(normalized_url)
    path = parsed.path or ""
    lowered_path = path.lower()
    if prefer_sd_m3u8 and lowered_path.endswith("/index.m3u8") and "/sd/" not in lowered_path:
        sd_path = f"{path.rsplit('/', 1)[0]}/sd/index.m3u8"
        variants.insert(0, parsed._replace(path=sd_path).geturl())

    return dedupe_keep_order(variants)


def should_follow_anime_library_nested_page(
    candidate_value: str,
    candidate_url: str,
    tag_name: str,
) -> bool:
    lowered_value = candidate_value.lower()
    lowered_url = candidate_url.lower()
    if tag_name == "iframe":
        return True

    if any(keyword in lowered_value for keyword in ("iframe", "embed", "player")):
        return True

    return any(keyword in lowered_url for keyword in ("iframe", "embed", "player"))


def extract_anime_library_m3u8_url(
    page_html: str,
    source_url: str,
    *,
    depth: int = 0,
    seen_urls: set[str] | None = None,
    prefer_sd_m3u8: bool = False,
) -> str | None:
    normalized_source_url = clean_text(source_url)
    normalized_html = unescape(page_html).replace("\\/", "/")
    candidate_values = collect_anime_library_candidate_values(normalized_html)
    seen_urls = set(seen_urls or set())
    seen_urls.add(normalized_source_url)
    nested_page_urls: list[str] = []

    for tag_name, candidate_value in candidate_values:
        candidate_url = normalize_anime_library_candidate_url(candidate_value, source_url)
        if not candidate_url:
            continue

        if ".m3u8" in candidate_url.lower():
            for variant_url in build_anime_library_m3u8_variants(
                candidate_url,
                prefer_sd_m3u8=prefer_sd_m3u8,
            ):
                if ".m3u8" in variant_url.lower():
                    return variant_url

        if depth < 2 and candidate_url not in seen_urls and should_follow_anime_library_nested_page(
            candidate_value,
            candidate_url,
            tag_name,
        ):
            nested_page_urls.append(candidate_url)

    for pattern in ANIME_LIBRARY_M3U8_PATTERNS:
        for match in re.finditer(pattern, normalized_html, flags=re.IGNORECASE):
            candidate_url = urljoin(source_url, match.group(0))
            for variant_url in build_anime_library_m3u8_variants(
                candidate_url,
                prefer_sd_m3u8=prefer_sd_m3u8,
            ):
                if ".m3u8" in variant_url.lower():
                    return variant_url

    if depth < 2:
        for nested_page_url in dedupe_keep_order(nested_page_urls):
            if nested_page_url in seen_urls:
                continue
            try:
                nested_html = fetch_anime_library_source_html(nested_page_url)
            except HTTPException:
                continue

            nested_seen_urls = set(seen_urls)
            nested_seen_urls.add(nested_page_url)
            nested_candidate = extract_anime_library_m3u8_url(
                nested_html,
                nested_page_url,
                depth=depth + 1,
                seen_urls=nested_seen_urls,
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
            if nested_candidate:
                return nested_candidate

    return None


def fetch_anime_library_source_html(source_url: str) -> str:
    session = create_rawkuma_session()
    try:
        response = rawkuma_get(
            session,
            source_url,
            referer=get_site_root_referer(source_url),
            timeout=20,
            accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        )
        response.raise_for_status()
        return response.text
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"anime source request failed: {exc}") from exc


def select_anime_library_m3u8_url(
    candidate_urls: list[str],
    *,
    prefer_sd_m3u8: bool = False,
) -> str | None:
    normalized_candidates: list[str] = []
    for candidate_url in candidate_urls:
        normalized_url = normalize_db_text(candidate_url)
        if not normalized_url or ".m3u8" not in normalized_url.lower():
            continue
        normalized_candidates.extend(
            build_anime_library_m3u8_variants(
                normalized_url,
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
        )

    for candidate_url in dedupe_keep_order(normalized_candidates):
        if ".m3u8" in candidate_url.lower():
            return candidate_url

    return None


def score_anime_library_m3u8_candidate(candidate: dict) -> tuple[int, int]:
    candidate_url = clean_text(candidate.get("url") or "")
    parsed = urlparse(candidate_url)
    path = (parsed.path or "").lower()
    host = (parsed.netloc or "").lower()
    frame_url = clean_text(candidate.get("frame_url") or "").lower()
    kind = clean_text(candidate.get("kind") or "").lower()
    status = candidate.get("status")
    sequence = int(candidate.get("sequence") or 0)
    body_length = int(candidate.get("body_length") or 0)
    extinf_count = int(candidate.get("extinf_count") or 0)
    has_playlist_header = bool(candidate.get("has_playlist_header"))
    content_type = clean_text(candidate.get("content_type") or "").lower()

    score = 0
    if path.endswith("/sd/index.m3u8"):
        score += 1000
    elif path.endswith("/index.m3u8"):
        score += 700
    elif ".m3u8" in path:
        score += 500

    if "playv2." in host:
        score += 120
    if "cachehd" in path:
        score += 80
    if "playhd2.php" in frame_url:
        score += 90
    if "player" in frame_url:
        score += 30
    if kind == "response":
        score += 40
    if status == 200:
        score += 60
    elif isinstance(status, int) and status >= 400:
        score -= 200

    if body_length > 0:
        score += min(body_length // 32, 250)
    if extinf_count > 0:
        score += min(extinf_count * 12, 180)
    if has_playlist_header:
        score += 80
    if "mpegurl" in content_type or "x-mpegurl" in content_type:
        score += 50

    score += min(sequence, 100)
    return score, sequence


def pick_best_anime_library_m3u8_candidate(candidates: list[dict]) -> dict | None:
    best_candidate: dict | None = None
    best_score: tuple[int, int] | None = None
    for candidate in candidates:
        candidate_url = clean_text(candidate.get("url") or "")
        if not candidate_url or ".m3u8" not in candidate_url.lower():
            continue

        score = score_anime_library_m3u8_candidate(candidate)
        if best_candidate is None or score > best_score:
            best_candidate = candidate
            best_score = score

    return best_candidate


def clean_anime_library_series_title(title: str, episode_no: int) -> str:
    normalized_title = clean_text(title)
    if not normalized_title or episode_no <= 0:
        return normalized_title

    suffix_patterns = (
        rf"(?i)\s*[-:|]?\s*0*{episode_no}\s*(?:화|회|편)\s*$",
        rf"(?i)\s*[-:|]?\s*(?:episode|ep\.?|ep)\s*0*{episode_no}\s*$",
    )
    for pattern in suffix_patterns:
        candidate = re.sub(pattern, "", normalized_title)
        if candidate != normalized_title:
            return clean_text(candidate) or normalized_title

    return normalized_title


async def scrape_anime_library_page_with_browser(
    browser,
    source_url: str,
    *,
    prefer_sd_m3u8: bool = False,
) -> dict[str, object]:
    context = await browser.new_context(
        user_agent=RAWKUMA_BROWSER_HEADERS["User-Agent"],
        locale="ko-KR",
        viewport={"width": 1440, "height": 3200},
        ignore_https_errors=True,
        extra_http_headers={
            "Accept-Language": RAWKUMA_BROWSER_HEADERS["Accept-Language"],
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    try:
        page = await context.new_page()
        captured_m3u8_candidates: list[dict[str, object]] = []
        captured_m3u8_seen: set[tuple[str, str, str]] = set()
        captured_vtt_candidates: list[dict[str, object]] = []
        captured_vtt_seen: set[tuple[str, str, str]] = set()
        response_tasks: list[asyncio.Task] = []

        def record_m3u8_candidate(
            kind: str,
            candidate_url: str,
            *,
            status: int | None = None,
            frame_url: str | None = None,
            body_length: int | None = None,
            extinf_count: int | None = None,
            has_playlist_header: bool | None = None,
            content_type: str | None = None,
        ) -> None:
            normalized_url = clean_text(candidate_url)
            normalized_frame_url = clean_text(frame_url or "")
            if not normalized_url or ".m3u8" not in normalized_url.lower():
                return
            candidate_key = (kind, normalized_url, normalized_frame_url)
            if candidate_key in captured_m3u8_seen:
                return
            captured_m3u8_seen.add(candidate_key)
            captured_m3u8_candidates.append(
                {
                    "kind": kind,
                    "url": normalized_url,
                    "status": status,
                    "frame_url": normalized_frame_url,
                    "body_length": int(body_length or 0),
                    "extinf_count": int(extinf_count or 0),
                    "has_playlist_header": bool(has_playlist_header),
                    "content_type": clean_text(content_type or ""),
                    "sequence": len(captured_m3u8_candidates) + 1,
                }
            )

        def record_vtt_candidate(kind: str, candidate_url: str, *, status: int | None = None, frame_url: str | None = None) -> None:
            normalized_url = clean_text(candidate_url)
            normalized_frame_url = clean_text(frame_url or "")
            if not normalized_url or ".vtt" not in normalized_url.lower():
                return
            candidate_key = (kind, normalized_url, normalized_frame_url)
            if candidate_key in captured_vtt_seen:
                return
            captured_vtt_seen.add(candidate_key)
            captured_vtt_candidates.append(
                {
                    "kind": kind,
                    "url": normalized_url,
                    "status": status,
                    "frame_url": normalized_frame_url,
                    "sequence": len(captured_vtt_candidates) + 1,
                }
            )

        def handle_request(request) -> None:
            request_url = clean_text(getattr(request, "url", "") or "")
            frame_url = None
            try:
                frame = getattr(request, "frame", None)
                if frame is not None:
                    frame_url = getattr(frame, "url", None)
            except Exception:
                frame_url = None
            record_m3u8_candidate("request", request_url, frame_url=frame_url)
            record_vtt_candidate("request", request_url, frame_url=frame_url)

        async def handle_response_async(response) -> None:
            response_url = clean_text(getattr(response, "url", "") or "")
            frame_url = None
            try:
                request_obj = getattr(response, "request", None)
                frame = getattr(request_obj, "frame", None) if request_obj is not None else None
                if frame is not None:
                    frame_url = getattr(frame, "url", None)
            except Exception:
                frame_url = None

            status = getattr(response, "status", None)
            headers = {}
            try:
                headers = dict(getattr(response, "headers", {}) or {})
            except Exception:
                headers = {}
            content_type = clean_text(headers.get("content-type") or headers.get("Content-Type") or "")

            body_text = ""
            if any(marker in response_url.lower() for marker in (".m3u8", ".vtt")):
                try:
                    body_text = await asyncio.wait_for(response.text(), timeout=5)
                except Exception:
                    body_text = ""
            body_length = len(body_text)
            has_playlist_header = "#EXTM3U" in body_text.upper()
            extinf_count = body_text.count("#EXTINF")

            record_m3u8_candidate(
                "response",
                response_url,
                status=status,
                frame_url=frame_url,
                body_length=body_length,
                extinf_count=extinf_count,
                has_playlist_header=has_playlist_header,
                content_type=content_type,
            )
            record_vtt_candidate("response", response_url, status=status, frame_url=frame_url)

        page.on("request", handle_request)
        page.on("response", lambda response: response_tasks.append(asyncio.create_task(handle_response_async(response))))

        goto_response = None
        try:
            goto_response = await page.goto(
                source_url,
                wait_until="networkidle",
                timeout=30000,
            )
        except PlaywrightTimeoutError:
            pass

        try:
            await page.wait_for_timeout(1200)
        except Exception:
            pass

        if response_tasks:
            try:
                await asyncio.gather(*response_tasks, return_exceptions=True)
            except Exception:
                pass

        try:
            page_html = await page.content()
        except Exception:
            page_html = ""

        best_candidate = pick_best_anime_library_m3u8_candidate(captured_m3u8_candidates)
        best_m3u8_url = None
        if best_candidate is not None:
            best_m3u8_url = select_anime_library_m3u8_url(
                [str(best_candidate.get("url") or "")],
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
        best_vtt_candidate = pick_best_anime_library_vtt_candidate(captured_vtt_candidates)
        best_subtitle_url = None
        if best_vtt_candidate is not None:
            best_subtitle_url = select_anime_library_vtt_url([str(best_vtt_candidate.get("url") or "")])

        return {
            "page_html": page_html,
            "m3u8_urls": dedupe_keep_order([str(candidate.get("url") or "") for candidate in captured_m3u8_candidates]),
            "m3u8_candidates": captured_m3u8_candidates,
            "subtitle_urls": dedupe_keep_order([str(candidate.get("url") or "") for candidate in captured_vtt_candidates]),
            "subtitle_candidates": captured_vtt_candidates,
            "best_m3u8_url": best_m3u8_url,
            "best_subtitle_url": best_subtitle_url,
            "status_code": getattr(goto_response, "status", None),
            "final_url": getattr(page, "url", source_url),
        }
    finally:
        await context.close()


async def scrape_anime_library_with_playwright(
    source_url: str,
    *,
    prefer_sd_m3u8: bool = False,
) -> dict[str, object]:
    if async_playwright is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "playwright package가 없습니다. "
                "./.venv/bin/pip install playwright && "
                "./.venv/bin/python -m playwright install chromium"
            ),
        )

    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            try:
                return await scrape_anime_library_page_with_browser(
                    browser,
                    source_url,
                    prefer_sd_m3u8=prefer_sd_m3u8,
                )
            finally:
                await browser.close()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"playwright anime scrape failed: {exc}") from exc


async def scrape_anime_library_series_with_playwright(
    source_url: str,
    *,
    existing_row: dict | None = None,
    episode_no: int | None = None,
    prefer_sd_m3u8: bool = False,
) -> dict[str, object]:
    if async_playwright is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "playwright package가 없습니다. "
                "./.venv/bin/pip install playwright && "
                "./.venv/bin/python -m playwright install chromium"
            ),
        )

    normalized_source_url = normalize_anime_library_url(source_url)
    if not normalized_source_url:
        raise HTTPException(status_code=400, detail="url is required")
    if episode_no is not None and episode_no <= 0:
        raise HTTPException(status_code=400, detail="episode_no는 1 이상이어야 합니다.")

    series_root_url = build_anime_library_series_root_url(normalized_source_url)
    if not series_root_url:
        raise HTTPException(status_code=400, detail="url is required")

    default_title = infer_anime_library_title_from_url(series_root_url)
    title = default_title
    thumbnail: str | None = normalize_anime_library_url(existing_row.get("thumbnail")) if existing_row else None
    subtitle_url: str | None = normalize_anime_library_url(existing_row.get("subtitle_url")) if existing_row else None
    episodes: list[dict[str, object]] = []

    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            try:
                target_episode_numbers = [episode_no] if episode_no is not None else list(range(1, 201))
                for target_episode_no in target_episode_numbers:
                    episode_url = build_anime_library_episode_url(series_root_url, target_episode_no)
                    if not episode_url:
                        if episode_no is not None:
                            raise HTTPException(status_code=400, detail="episode_no는 시리즈 URL에서만 지원합니다.")
                        break

                    try:
                        page_result = await scrape_anime_library_page_with_browser(
                            browser,
                            episode_url,
                            prefer_sd_m3u8=prefer_sd_m3u8,
                        )
                    except HTTPException as exc:
                        if target_episode_no == 1 or episode_no is not None:
                            raise
                        break

                    page_html = str(page_result.get("page_html") or "")
                    status_code = page_result.get("status_code")
                    captured_urls = list(page_result.get("m3u8_urls") or [])
                    captured_subtitle_urls = list(page_result.get("subtitle_urls") or [])
                    m3u8_url = normalize_db_text(page_result.get("best_m3u8_url"))
                    if not m3u8_url:
                        m3u8_url = select_anime_library_m3u8_url(
                            captured_urls,
                            prefer_sd_m3u8=prefer_sd_m3u8,
                        )
                    if not m3u8_url:
                        m3u8_url = extract_anime_library_m3u8_url(
                            page_html,
                            episode_url,
                            prefer_sd_m3u8=prefer_sd_m3u8,
                        )

                    page_subtitle_url = normalize_db_text(page_result.get("best_subtitle_url"))
                    if not page_subtitle_url:
                        page_subtitle_url = select_anime_library_vtt_url(captured_subtitle_urls)
                    if not page_subtitle_url:
                        page_subtitle_url = extract_anime_library_vtt_url(page_html, episode_url)

                    missing_episode = not m3u8_url
                    if isinstance(status_code, int) and status_code >= 400:
                        missing_episode = True

                    if missing_episode:
                        if target_episode_no == 1 or episode_no is not None:
                            raise HTTPException(
                                status_code=404 if status_code == 404 else 422,
                                detail="m3u8 주소를 찾지 못했습니다.",
                            )
                        break

                    if target_episode_no == 1 or episode_no is not None:
                        extracted_title = extract_anime_library_title_from_html(page_html, episode_url)
                        if extracted_title:
                            title = clean_anime_library_series_title(extracted_title, target_episode_no)

                        extracted_thumbnail = extract_anime_library_thumbnail_from_html(page_html, episode_url)
                        if extracted_thumbnail:
                            thumbnail = extracted_thumbnail

                    episode_title = f"{target_episode_no}화"
                    episodes.append(
                        {
                            "episode_no": target_episode_no,
                            "episode_title": episode_title,
                            "episode_url": episode_url,
                            "m3u8_url": m3u8_url,
                            "subtitle_url": page_subtitle_url,
                            "thumbnail": thumbnail,
                        }
                    )
            finally:
                await browser.close()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"playwright anime series scrape failed: {exc}") from exc

    if not episodes:
        if existing_row and normalize_db_text(existing_row.get("m3u8_url")):
            return {
                "title": normalize_db_text(existing_row.get("title")) or title,
                "m3u8_url": normalize_db_text(existing_row.get("m3u8_url")),
                "subtitle_url": normalize_anime_library_url(existing_row.get("subtitle_url")),
                "original_url": normalized_source_url,
                "thumbnail": normalize_anime_library_url(existing_row.get("thumbnail")),
                "is_watched": bool(int(existing_row.get("is_watched") or 0)),
                "episodes": [],
            }
        raise HTTPException(status_code=422, detail="시리즈 회차를 찾지 못했습니다.")

    return {
        "title": title or default_title,
        "m3u8_url": episodes[-1]["m3u8_url"],
        "subtitle_url": episodes[-1].get("subtitle_url") or subtitle_url,
        "original_url": series_root_url,
        "thumbnail": thumbnail,
        "is_watched": bool(int(existing_row.get("is_watched") or 0)) if existing_row else False,
        "episodes": episodes,
    }


async def resolve_anime_library_metadata(
    source_url: str,
    *,
    existing_row: dict | None = None,
    episode_no: int | None = None,
    prefer_sd_m3u8: bool = False,
) -> dict[str, object]:
    normalized_source_url = normalize_anime_library_url(source_url)
    if not normalized_source_url:
        raise HTTPException(status_code=400, detail="url is required")

    parsed_url = urlparse(normalized_source_url)
    if parsed_url.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="http/https URL만 지원합니다.")

    if is_anime_library_series_url(normalized_source_url):
        try:
            return await scrape_anime_library_series_with_playwright(
                normalized_source_url,
                existing_row=existing_row,
                episode_no=episode_no,
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
        except HTTPException:
            if existing_row and normalize_db_text(existing_row.get("m3u8_url")):
                episodes = fetch_anime_library_episode_rows(int(existing_row["id"]))
                return {
                    "title": normalize_db_text(existing_row.get("title")) or infer_anime_library_title_from_url(normalized_source_url),
                    "m3u8_url": normalize_db_text(existing_row.get("m3u8_url")),
                    "subtitle_url": normalize_anime_library_url(existing_row.get("subtitle_url")),
                    "original_url": normalize_db_text(existing_row.get("original_url")) or normalized_source_url,
                    "thumbnail": normalize_anime_library_url(existing_row.get("thumbnail")),
                    "is_watched": bool(int(existing_row.get("is_watched") or 0)),
                    "episodes": [serialize_anime_library_episode_row(episode_row) for episode_row in episodes],
                }
            raise

    title = infer_anime_library_title_from_url(normalized_source_url)
    m3u8_url: str | None = None
    subtitle_url: str | None = normalize_anime_library_url(existing_row.get("subtitle_url")) if existing_row else None
    thumbnail: str | None = normalize_anime_library_url(existing_row.get("thumbnail")) if existing_row else None

    if parsed_url.path.lower().endswith(".m3u8"):
        m3u8_url = normalized_source_url
    else:
        page_html = ""
        network_m3u8_urls: list[str] = []
        network_vtt_urls: list[str] = []
        page_result: dict[str, object] | None = None
        try:
            page_result = await scrape_anime_library_with_playwright(
                normalized_source_url,
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
            page_html = str(page_result.get("page_html") or "")
            network_m3u8_urls = list(page_result.get("m3u8_urls") or [])
            network_vtt_urls = list(page_result.get("subtitle_urls") or [])
        except HTTPException:
            if existing_row and normalize_db_text(existing_row.get("m3u8_url")):
                existing_episode_rows = fetch_anime_library_episode_rows(int(existing_row["id"]))
                return {
                    "title": normalize_db_text(existing_row.get("title")) or title,
                    "m3u8_url": normalize_db_text(existing_row.get("m3u8_url")),
                    "subtitle_url": normalize_anime_library_url(existing_row.get("subtitle_url")),
                    "original_url": normalize_db_text(existing_row.get("original_url")) or normalized_source_url,
                    "is_watched": bool(int(existing_row.get("is_watched") or 0)),
                    "thumbnail": normalize_anime_library_url(existing_row.get("thumbnail")),
                    "episodes": [
                        serialize_anime_library_episode_row(episode_row)
                        for episode_row in existing_episode_rows
                    ],
                }
            raise

        title = extract_anime_library_title_from_html(page_html, normalized_source_url) or title
        thumbnail = extract_anime_library_thumbnail_from_html(page_html, normalized_source_url) or thumbnail
        m3u8_url = normalize_db_text(page_result.get("best_m3u8_url")) if page_result else None
        subtitle_url = normalize_db_text(page_result.get("best_subtitle_url")) if page_result else subtitle_url
        if not m3u8_url:
            m3u8_url = select_anime_library_m3u8_url(
                network_m3u8_urls,
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
        if not subtitle_url:
            subtitle_url = select_anime_library_vtt_url(network_vtt_urls)

        if not m3u8_url:
            m3u8_url = extract_anime_library_m3u8_url(
                page_html,
                normalized_source_url,
                prefer_sd_m3u8=prefer_sd_m3u8,
            )
        if not subtitle_url:
            subtitle_url = extract_anime_library_vtt_url(page_html, normalized_source_url)

        if not m3u8_url and webdriver is not None:
            try:
                selenium_html = fetch_html_with_selenium(normalized_source_url, timeout=20)
                title = extract_anime_library_title_from_html(
                    selenium_html,
                    normalized_source_url,
                ) or title
                thumbnail = (
                    extract_anime_library_thumbnail_from_html(
                        selenium_html,
                        normalized_source_url,
                        )
                    or thumbnail
                )
                m3u8_url = extract_anime_library_m3u8_url(
                    selenium_html,
                    normalized_source_url,
                    prefer_sd_m3u8=prefer_sd_m3u8,
                )
                subtitle_url = extract_anime_library_vtt_url(selenium_html, normalized_source_url) or subtitle_url
            except HTTPException:
                pass

    if not m3u8_url:
        if existing_row and normalize_anime_library_url(existing_row.get("m3u8_url")):
            existing_episode_rows = fetch_anime_library_episode_rows(int(existing_row["id"]))
            m3u8_url = normalize_anime_library_url(existing_row.get("m3u8_url"))
            return {
                "title": normalize_db_text(existing_row.get("title")) or title,
                "m3u8_url": m3u8_url,
                "subtitle_url": subtitle_url or normalize_anime_library_url(existing_row.get("subtitle_url")),
                "original_url": normalize_db_text(existing_row.get("original_url")) or normalized_source_url,
                "thumbnail": normalize_anime_library_url(existing_row.get("thumbnail")),
                "is_watched": bool(int(existing_row.get("is_watched") or 0)),
                "episodes": [
                    serialize_anime_library_episode_row(episode_row)
                    for episode_row in existing_episode_rows
                ],
            }
        else:
            raise HTTPException(status_code=422, detail="m3u8 주소를 찾지 못했습니다.")

    return {
        "title": title or infer_anime_library_title_from_url(normalized_source_url),
        "m3u8_url": m3u8_url,
        "subtitle_url": subtitle_url,
        "original_url": normalized_source_url,
        "thumbnail": thumbnail,
        "is_watched": bool(int(existing_row.get("is_watched") or 0)) if existing_row else False,
        "episodes": [
            {
                "episode_no": 1,
                "episode_title": "1화",
                "episode_url": normalized_source_url,
                "m3u8_url": m3u8_url,
                "subtitle_url": subtitle_url,
                "thumbnail": thumbnail,
            }
        ],
    }


async def upsert_anime_library_entry(
    source_url: str,
    *,
    episode_no: int | None = None,
    prefer_sd_m3u8: bool = False,
) -> dict:
    existing_row: dict | None = None
    existing_episode_rows: list[dict] = []
    normalized_source_url = normalize_anime_library_url(source_url)
    if normalized_source_url:
        try:
            existing_row = fetch_anime_library_row_by_original_url(normalized_source_url)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise

    metadata = await resolve_anime_library_metadata(
        source_url,
        existing_row=existing_row,
        episode_no=episode_no,
        prefer_sd_m3u8=prefer_sd_m3u8,
    )
    if existing_row is None:
        try:
            existing_row = fetch_anime_library_row_by_m3u8_url(str(metadata["m3u8_url"]))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise

    if existing_row is not None:
        existing_episode_rows = fetch_anime_library_episode_rows(int(existing_row["id"]))
        current_snapshot = build_anime_library_entry_snapshot_from_row(
            existing_row,
            existing_episode_rows,
        )
        incoming_snapshot = build_anime_library_entry_snapshot(
            title=str(metadata["title"]),
            m3u8_url=str(metadata["m3u8_url"]),
            subtitle_url=metadata.get("subtitle_url") if isinstance(metadata.get("subtitle_url"), str) else None,
            original_url=str(metadata["original_url"]),
            thumbnail=metadata.get("thumbnail") if isinstance(metadata.get("thumbnail"), str) else None,
            is_watched=bool(metadata["is_watched"]),
            episodes=list(metadata.get("episodes") or []),
        )

        if current_snapshot == incoming_snapshot:
            saved_row = serialize_anime_library_row(existing_row, episodes=existing_episode_rows)
            saved_row["message"] = "갱신할 내용이 없습니다."
            return saved_row

        metadata["is_watched"] = bool(int(existing_row.get("is_watched") or 0))
        if not normalize_db_text(metadata.get("thumbnail")):
            metadata["thumbnail"] = normalize_anime_library_url(existing_row.get("thumbnail"))
        if not normalize_db_text(metadata.get("subtitle_url")):
            metadata["subtitle_url"] = normalize_anime_library_url(existing_row.get("subtitle_url"))

    episode_payloads = list(metadata.get("episodes") or [])
    is_update = existing_row is not None
    previous_episode_count = len(existing_episode_rows)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO anime_library (
                        title,
                        m3u8_url,
                        subtitle_url,
                        original_url,
                        thumbnail,
                        is_watched
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        title = VALUES(title),
                        m3u8_url = VALUES(m3u8_url),
                        subtitle_url = VALUES(subtitle_url),
                        original_url = VALUES(original_url),
                        thumbnail = VALUES(thumbnail)
                    """,
                    (
                        metadata["title"],
                        metadata["m3u8_url"],
                        metadata.get("subtitle_url"),
                        metadata["original_url"],
                        metadata["thumbnail"],
                        1 if metadata["is_watched"] else 0,
                    ),
                )
                cursor.execute(
                    """
                    SELECT id
                    FROM anime_library
                    WHERE original_url = %s
                    LIMIT 1
                    """,
                    (metadata["original_url"],),
                )
                saved_root_row = cursor.fetchone()
                if not saved_root_row:
                    raise HTTPException(status_code=502, detail="anime root row was not saved")

                anime_id = int(saved_root_row["id"])
                for episode in episode_payloads:
                    episode_no = int(episode.get("episode_no") or 0)
                    episode_title = clean_text(episode.get("episode_title") or "") or f"{episode_no}화"
                    episode_url = normalize_anime_library_url(episode.get("episode_url"))
                    episode_m3u8_url = normalize_anime_library_url(episode.get("m3u8_url"))
                    episode_subtitle_url = normalize_anime_library_url(episode.get("subtitle_url"))
                    episode_thumbnail = normalize_anime_library_url(episode.get("thumbnail"))
                    if episode_no <= 0 or not episode_url or not episode_m3u8_url:
                        continue

                    cursor.execute(
                        """
                        INSERT INTO anime_library_episode (
                            anime_id,
                            episode_no,
                            episode_title,
                            episode_url,
                            m3u8_url,
                            subtitle_url,
                            thumbnail,
                            is_watched
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            episode_title = VALUES(episode_title),
                            episode_url = VALUES(episode_url),
                            m3u8_url = VALUES(m3u8_url),
                            subtitle_url = VALUES(subtitle_url),
                            thumbnail = VALUES(thumbnail)
                        """,
                        (
                            anime_id,
                            episode_no,
                            episode_title,
                            episode_url,
                            episode_m3u8_url,
                            episode_subtitle_url,
                            episode_thumbnail,
                            1 if bool(episode.get("is_watched")) else 0,
                        ),
                    )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    saved_row_source: dict
    try:
        saved_row_source = fetch_anime_library_row_by_original_url(str(metadata["original_url"]))
    except HTTPException:
        saved_row_source = fetch_anime_library_row_by_m3u8_url(str(metadata["m3u8_url"]))

    saved_episode_rows = fetch_anime_library_episode_rows(int(saved_row_source["id"]))
    saved_row = serialize_anime_library_row(saved_row_source, episodes=saved_episode_rows)
    if is_update:
        if episode_no is not None and len(episode_payloads) == 1:
            saved_row["message"] = f"{episode_payloads[0].get('episode_no')}화만 테스트 저장했습니다."
        else:
            added_episode_count = max(len(saved_episode_rows) - previous_episode_count, 0)
            saved_row["message"] = (
                f"애니메이션이 갱신되었습니다. 새 회차 {added_episode_count}개를 확인했습니다."
                if added_episode_count > 0
                else "애니메이션이 갱신되었습니다."
            )
    else:
        if episode_no is not None and len(episode_payloads) == 1:
            saved_row["message"] = f"{episode_payloads[0].get('episode_no')}화만 테스트 저장했습니다."
        else:
            saved_row["message"] = "애니메이션이 저장되었습니다."
    return saved_row


def serialize_library_manga_episode(row: dict) -> dict:
    image_count = int(row.get("image_count") or 0)
    ocr_page_count = int(row.get("ocr_page_count") or 0)
    recognized_block_count = int(row.get("recognized_block_count") or 0)
    translated_block_count = int(row.get("translated_block_count") or 0)
    translation_status = row.get("translation_status") or "not_started"
    ocr_status = row.get("ocr_status") or "not_started"

    if recognized_block_count > 0 and (
        translated_block_count < recognized_block_count
        or translation_status != "translated"
    ):
        completion_summary = summarize_manga_ocr_translation_completion(int(row["id"]))
        recognized_block_count = int(completion_summary["recognized_block_count"])
        translated_block_count = int(completion_summary["translated_block_count"])
        translation_status = str(completion_summary["translation_status"])

    if not has_matching_manga_episode_page_inventory(image_count, ocr_page_count):
        if ocr_page_count <= 0:
            translation_status = "not_started"
        else:
            translation_status = "partial"
            if ocr_status == "recognized":
                ocr_status = "partial"

    rendered_output_dir = get_manga_episode_rendered_dir(
        row["manga_id"],
        int(row.get("episode_no") or 0),
        row.get("episode_title"),
    )
    rendered_page_count = 0
    if os.path.isdir(rendered_output_dir):
        try:
            rendered_page_count = sum(
                1
                for filename in os.listdir(rendered_output_dir)
                if filename.lower().endswith(".png")
            )
        except OSError:
            rendered_page_count = 0

    if rendered_page_count <= 0:
        render_status = "not_started"
    elif image_count > 0 and rendered_page_count >= image_count:
        render_status = "rendered"
    else:
        render_status = "partial"

    return {
        "id": int(row["id"]),
        "manga_id": row["manga_id"],
        "episode_no": int(row.get("episode_no") or 0),
        "episode_title": row.get("episode_title") or "",
        "episode_url": row.get("episode_url") or "",
        "status": row.get("status") or "pending",
        "image_count": image_count,
        "ocr_page_count": ocr_page_count,
        "ocr_block_count": int(row.get("ocr_block_count") or 0),
        "recognized_block_count": recognized_block_count,
        "translated_block_count": translated_block_count,
        "rendered_page_count": rendered_page_count,
        "ocr_status": ocr_status,
        "ocr_detection_source": normalize_db_text(row.get("ocr_detection_source")),
        "translation_status": translation_status,
        "render_status": render_status,
        "created_at": format_db_datetime(row.get("created_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def fetch_library_manga_episode_rows(manga_id: str) -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        e.id,
                        e.manga_id,
                        e.episode_no,
                        e.episode_title,
                        e.episode_url,
                        e.status,
                        e.created_at,
                        e.updated_at,
                        (
                            SELECT COUNT(*)
                            FROM manga_image AS mi
                            WHERE mi.episode_id = e.id
                        ) AS image_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_page AS op
                            WHERE op.episode_id = e.id
                        ) AS ocr_page_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                        ) AS ocr_block_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                              AND ob.text_original IS NOT NULL
                              AND TRIM(ob.text_original) != ''
                        ) AS recognized_block_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                              AND ob.text_translated IS NOT NULL
                              AND TRIM(ob.text_translated) != ''
                        ) AS translated_block_count,
                        COALESCE(
                            (
                                SELECT CASE
                                    WHEN COUNT(*) = 0 THEN 'not_started'
                                    WHEN SUM(CASE WHEN op.status = 'recognized' THEN 1 ELSE 0 END) = COUNT(*) THEN 'recognized'
                                    WHEN SUM(CASE WHEN op.status = 'error' THEN 1 ELSE 0 END) > 0 THEN 'error'
                                    WHEN SUM(CASE WHEN op.status = 'ready' THEN 1 ELSE 0 END) = COUNT(*) THEN 'ready'
                                    ELSE 'prepared'
                                END
                                FROM manga_ocr_page AS op
                                WHERE op.episode_id = e.id
                            ),
                            'not_started'
                        ) AS ocr_status,
                        (
                            SELECT CASE
                                WHEN COUNT(*) = 0 THEN NULL
                                WHEN COUNT(DISTINCT COALESCE(ob.detection_source, '')) = 1 THEN MAX(COALESCE(ob.detection_source, ''))
                                ELSE 'mixed'
                            END
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                        ) AS ocr_detection_source,
                        COALESCE(
                            (
                                SELECT CASE
                                    WHEN COUNT(CASE WHEN ob.text_original IS NOT NULL AND TRIM(ob.text_original) != '' THEN 1 END) = 0 THEN 'not_started'
                                    WHEN COUNT(CASE WHEN ob.text_translated IS NOT NULL AND TRIM(ob.text_translated) != '' THEN 1 END) = 0 THEN 'not_started'
                                    WHEN COUNT(CASE WHEN ob.text_translated IS NOT NULL AND TRIM(ob.text_translated) != '' THEN 1 END)
                                        >= COUNT(CASE WHEN ob.text_original IS NOT NULL AND TRIM(ob.text_original) != '' THEN 1 END) THEN 'translated'
                                    ELSE 'partial'
                                END
                                FROM manga_ocr_block AS ob
                                INNER JOIN manga_ocr_page AS op
                                    ON op.id = ob.page_id
                                WHERE op.episode_id = e.id
                            ),
                            'not_started'
                        ) AS translation_status
                    FROM manga_episode AS e
                    WHERE e.manga_id = %s
                    ORDER BY e.episode_no ASC
                    """,
                    (manga_id,),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_library_manga_episode_row(manga_id: str, episode_id: int) -> dict:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        e.id,
                        e.manga_id,
                        e.episode_no,
                        e.episode_title,
                        e.episode_url,
                        e.status,
                        e.created_at,
                        e.updated_at,
                        (
                            SELECT COUNT(*)
                            FROM manga_image AS mi
                            WHERE mi.episode_id = e.id
                        ) AS image_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_page AS op
                            WHERE op.episode_id = e.id
                        ) AS ocr_page_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                        ) AS ocr_block_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                              AND ob.text_original IS NOT NULL
                              AND TRIM(ob.text_original) != ''
                        ) AS recognized_block_count,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                              AND ob.text_translated IS NOT NULL
                              AND TRIM(ob.text_translated) != ''
                        ) AS translated_block_count,
                        COALESCE(
                            (
                                SELECT CASE
                                    WHEN COUNT(*) = 0 THEN 'not_started'
                                    WHEN SUM(CASE WHEN op.status = 'recognized' THEN 1 ELSE 0 END) = COUNT(*) THEN 'recognized'
                                    WHEN SUM(CASE WHEN op.status = 'error' THEN 1 ELSE 0 END) > 0 THEN 'error'
                                    WHEN SUM(CASE WHEN op.status = 'ready' THEN 1 ELSE 0 END) = COUNT(*) THEN 'ready'
                                    ELSE 'prepared'
                                END
                                FROM manga_ocr_page AS op
                                WHERE op.episode_id = e.id
                            ),
                            'not_started'
                        ) AS ocr_status,
                        (
                            SELECT CASE
                                WHEN COUNT(*) = 0 THEN NULL
                                WHEN COUNT(DISTINCT COALESCE(ob.detection_source, '')) = 1 THEN MAX(COALESCE(ob.detection_source, ''))
                                ELSE 'mixed'
                            END
                            FROM manga_ocr_block AS ob
                            INNER JOIN manga_ocr_page AS op
                                ON op.id = ob.page_id
                            WHERE op.episode_id = e.id
                        ) AS ocr_detection_source,
                        COALESCE(
                            (
                                SELECT CASE
                                    WHEN COUNT(CASE WHEN ob.text_original IS NOT NULL AND TRIM(ob.text_original) != '' THEN 1 END) = 0 THEN 'not_started'
                                    WHEN COUNT(CASE WHEN ob.text_translated IS NOT NULL AND TRIM(ob.text_translated) != '' THEN 1 END) = 0 THEN 'not_started'
                                    WHEN COUNT(CASE WHEN ob.text_translated IS NOT NULL AND TRIM(ob.text_translated) != '' THEN 1 END)
                                        >= COUNT(CASE WHEN ob.text_original IS NOT NULL AND TRIM(ob.text_original) != '' THEN 1 END) THEN 'translated'
                                    ELSE 'partial'
                                END
                                FROM manga_ocr_block AS ob
                                INNER JOIN manga_ocr_page AS op
                                    ON op.id = ob.page_id
                                WHERE op.episode_id = e.id
                            ),
                            'not_started'
                        ) AS translation_status
                    FROM manga_episode AS e
                    WHERE e.manga_id = %s AND e.id = %s
                    LIMIT 1
                    """,
                    (manga_id, episode_id),
                )
                row = cursor.fetchone()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    if not row:
        raise HTTPException(status_code=404, detail="episode not found")

    return row


def fetch_manga_image_rows_for_episode(episode_id: int) -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, episode_id, image_url, image_path, order_idx, created_at, updated_at
                    FROM manga_image
                    WHERE episode_id = %s
                    ORDER BY order_idx ASC
                    """,
                    (episode_id,),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def build_manga_episode_viewer_image_src(
    manga_id: str,
    episode_id: int,
    page_no: int,
    mode: str,
) -> str:
    return (
        f"{BACKEND_PUBLIC_BASE_URL}/api/library/mangas/{quote(manga_id)}/episodes/{episode_id}"
        f"/viewer/pages/{page_no}?mode={quote(mode)}"
    )


def get_library_manga_episode_viewer(
    manga_id: str,
    episode_id: int,
    mode: str | None = None,
) -> dict:
    manga = fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    episode = serialize_library_manga_episode(episode_row)
    episode_no = int(episode_row.get("episode_no") or 0)
    episode_title = episode_row.get("episode_title")

    source_rows = fetch_manga_image_rows_for_episode(episode_id)
    rendered_files = list_manga_episode_rendered_files(manga_id, episode_no, episode_title)

    available_modes: list[str] = []
    if rendered_files:
        available_modes.append("rendered")
    if source_rows:
        available_modes.append("source")

    if not available_modes:
        raise HTTPException(status_code=404, detail="뷰어에 표시할 이미지가 없습니다.")

    normalized_mode = clean_text(mode or "").lower()
    if normalized_mode not in {"rendered", "source"}:
        normalized_mode = available_modes[0]

    if normalized_mode not in available_modes:
        normalized_mode = available_modes[0]

    items: list[dict[str, int | str]] = []
    if normalized_mode == "rendered":
        for index, _image_path in enumerate(rendered_files, start=1):
            items.append(
                {
                    "page_no": index,
                    "image_src": build_manga_episode_viewer_image_src(
                        manga_id,
                        episode_id,
                        index,
                        "rendered",
                    ),
                    "mode": "rendered",
                }
            )
    else:
        for row in source_rows:
            page_no = int(row.get("order_idx") or 0)
            if page_no <= 0:
                continue
            items.append(
                {
                    "page_no": page_no,
                    "image_src": build_manga_episode_viewer_image_src(
                        manga_id,
                        episode_id,
                        page_no,
                        "source",
                    ),
                    "mode": "source",
                }
            )

    return {
        "manga_id": manga_id,
        "episode": episode,
        "manga_title": manga.get("title") or "",
        "manga_title_ko": manga.get("title_ko"),
        "view_mode": normalized_mode,
        "available_modes": available_modes,
        "page_count": len(items),
        "items": items,
    }


def get_library_manga_episode_viewer_page_file(
    manga_id: str,
    episode_id: int,
    page_no: int,
    mode: str | None = None,
):
    fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    normalized_mode = clean_text(mode or "").lower()

    if normalized_mode == "source":
        image_rows = fetch_manga_image_rows_for_episode(episode_id)
        target_row = next(
            (
                row
                for row in image_rows
                if int(row.get("order_idx") or 0) == page_no
            ),
            None,
        )
        if target_row is None:
            raise HTTPException(status_code=404, detail="원본 페이지 이미지를 찾지 못했습니다.")
        resolved_path = resolve_manga_episode_page_image_path(
            manga_id,
            int(episode_row.get("episode_no") or 0),
            episode_row.get("episode_title"),
            page_no,
            stored_path=normalize_db_text(target_row.get("image_path")),
            stored_url=normalize_db_text(target_row.get("image_url")),
        )
    else:
        rendered_files = list_manga_episode_rendered_files(
            manga_id,
            int(episode_row.get("episode_no") or 0),
            episode_row.get("episode_title"),
        )
        if page_no < 1 or page_no > len(rendered_files):
            raise HTTPException(status_code=404, detail="렌더 페이지 이미지를 찾지 못했습니다.")
        resolved_path = rendered_files[page_no - 1]

    if not resolved_path or not os.path.isfile(resolved_path):
        raise HTTPException(status_code=404, detail="뷰어 이미지 파일을 찾지 못했습니다.")

    media_type = mimetypes.guess_type(resolved_path)[0] or "image/png"
    return FileResponse(resolved_path, media_type=media_type)


def serialize_manga_ocr_block(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "page_id": int(row["page_id"]),
        "block_no": int(row.get("block_no") or 0),
        "bbox_x": int(row.get("bbox_x") or 0),
        "bbox_y": int(row.get("bbox_y") or 0),
        "bbox_width": int(row.get("bbox_width") or 0),
        "bbox_height": int(row.get("bbox_height") or 0),
        "text_original": row.get("text_original"),
        "text_translated": normalize_visible_manga_ocr_translation_text(row.get("text_translated")),
        "confidence": float(row["confidence"]) if row.get("confidence") is not None else None,
        "detection_source": row.get("detection_source") or "heuristic",
        "created_at": format_db_datetime(row.get("created_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def fetch_manga_ocr_page_rows(episode_id: int) -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        op.id,
                        op.episode_id,
                        op.manga_id,
                        op.page_no,
                        op.image_url,
                        op.image_path,
                        op.width,
                        op.height,
                        op.status,
                        op.last_error,
                        op.created_at,
                        op.updated_at,
                        (
                            SELECT COUNT(*)
                            FROM manga_ocr_block AS ob
                            WHERE ob.page_id = op.id
                        ) AS block_count
                    FROM manga_ocr_page AS op
                    WHERE op.episode_id = %s
                    ORDER BY op.page_no ASC
                    """,
                    (episode_id,),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_manga_ocr_block_rows(page_ids: list[int]) -> list[dict]:
    if not page_ids:
        return []

    placeholders = ", ".join(["%s"] * len(page_ids))
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT
                        id,
                        page_id,
                        block_no,
                        bbox_x,
                        bbox_y,
                        bbox_width,
                        bbox_height,
                        text_original,
                        text_translated,
                        confidence,
                        detection_source,
                        created_at,
                        updated_at
                    FROM manga_ocr_block
                    WHERE page_id IN ({placeholders})
                    ORDER BY page_id ASC, block_no ASC
                    """,
                    tuple(page_ids),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def fetch_manga_ocr_translation_block_rows_for_episode(episode_id: int) -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        ob.id,
                        ob.page_id,
                        ob.block_no,
                        ob.text_original,
                        ob.text_translated
                    FROM manga_ocr_block AS ob
                    INNER JOIN manga_ocr_page AS op
                        ON op.id = ob.page_id
                    WHERE op.episode_id = %s
                    ORDER BY ob.page_id ASC, ob.block_no ASC
                    """,
                    (episode_id,),
                )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def summarize_manga_ocr_translation_completion(episode_id: int) -> dict[str, int | str]:
    block_rows = fetch_manga_ocr_translation_block_rows_for_episode(episode_id)
    recognized_block_count = 0
    translated_block_count = 0
    passthrough_block_count = 0
    meaningful_untranslated_count = 0

    for block_row in block_rows:
        source_text = normalize_db_text(block_row.get("text_original"))
        if not source_text:
            continue

        recognized_block_count += 1
        if is_manga_ocr_translation_skip_text(block_row.get("text_translated")):
            translated_block_count += 1
            passthrough_block_count += 1
            continue

        translated_text = normalize_db_text(block_row.get("text_translated"))
        if translated_text:
            translated_block_count += 1
            continue

        if should_passthrough_manga_ocr_text(source_text):
            translated_block_count += 1
            passthrough_block_count += 1
            continue

        meaningful_untranslated_count += 1

    if recognized_block_count <= 0:
        translation_status = "not_started"
    elif translated_block_count >= recognized_block_count:
        translation_status = "translated"
    elif translated_block_count > 0:
        translation_status = "partial"
    else:
        translation_status = "not_started"

    return {
        "recognized_block_count": recognized_block_count,
        "translated_block_count": translated_block_count,
        "passthrough_block_count": passthrough_block_count,
        "meaningful_untranslated_count": meaningful_untranslated_count,
        "translation_status": translation_status,
    }


def autofill_passthrough_manga_ocr_blocks(episode_id: int) -> int:
    block_rows = fetch_manga_ocr_translation_block_rows_for_episode(episode_id)
    pending_updates: list[tuple[str, int]] = []

    for block_row in block_rows:
        source_text = normalize_db_text(block_row.get("text_original"))
        if not source_text:
            continue

        translated_text = normalize_db_text(block_row.get("text_translated"))
        if translated_text:
            continue

        if should_passthrough_manga_ocr_text(source_text):
            pending_updates.append((source_text, int(block_row["id"])))

    if not pending_updates:
        return 0

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.executemany(
                    """
                    UPDATE manga_ocr_block
                    SET text_translated = %s
                    WHERE id = %s
                      AND (
                          text_translated IS NULL
                          OR TRIM(text_translated) = ''
                      )
                    """,
                    pending_updates,
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb update failed: {exc}") from exc

    return len(pending_updates)


def serialize_manga_ocr_page(row: dict, blocks: list[dict] | None = None) -> dict:
    return {
        "id": int(row["id"]),
        "episode_id": int(row["episode_id"]),
        "manga_id": row["manga_id"],
        "page_no": int(row.get("page_no") or 0),
        "image_url": row.get("image_url"),
        "image_path": row.get("image_path") or "",
        "width": int(row["width"]) if row.get("width") is not None else None,
        "height": int(row["height"]) if row.get("height") is not None else None,
        "status": row.get("status") or "ready",
        "last_error": row.get("last_error"),
        "block_count": int(row.get("block_count") or 0),
        "blocks": blocks or [],
        "created_at": format_db_datetime(row.get("created_at")),
        "updated_at": format_db_datetime(row.get("updated_at")),
    }


def split_manga_text_values(value: str | None) -> list[str]:
    if not value:
        return []

    return dedupe_keep_order(
        [
            clean_text(part)
            for part in re.split(r"[,/\n]+", value)
            if clean_text(part)
        ]
    )


def extract_rawkuma_manga_api_url(link_header: str | None, page_html: str) -> str | None:
    patterns = []
    if link_header:
        patterns.append(link_header)
    if page_html:
        patterns.append(page_html)

    for source in patterns:
        match = re.search(r"https?://[^\"'<> ]+/wp-json/wp/v2/manga/\d+", source)
        if match:
            return match.group(0)
        match = re.search(r"/wp-json/wp/v2/manga/\d+", source)
        if match:
            return urljoin("https://rawkuma.net", match.group(0))

    return None


def parse_rawkuma_manga_metadata_payload(payload: dict) -> dict:
    meta_root = payload.get("meta")
    meta = meta_root.get("meta") if isinstance(meta_root, dict) else {}
    tax_entries = meta_root.get("tax") if isinstance(meta_root, dict) else []
    alt_titles = split_manga_text_values(meta.get("alternative_title")) if isinstance(meta, dict) else []

    title_ko = next((item for item in alt_titles if contains_korean_text(item)), None)
    genres = [
        clean_text(str(item.get("name", "")))
        for item in tax_entries
        if isinstance(item, dict) and item.get("taxonomy") == "genre" and clean_text(str(item.get("name", "")))
    ] if isinstance(tax_entries, list) else []
    authors = [
        clean_text(str(item.get("name", "")))
        for item in tax_entries
        if isinstance(item, dict) and item.get("taxonomy") == "series-author" and clean_text(str(item.get("name", "")))
    ] if isinstance(tax_entries, list) else []
    artists = [
        clean_text(str(item.get("name", "")))
        for item in tax_entries
        if isinstance(item, dict) and item.get("taxonomy") == "artist" and clean_text(str(item.get("name", "")))
    ] if isinstance(tax_entries, list) else []
    statuses = [
        clean_text(str(item.get("name", "")))
        for item in tax_entries
        if isinstance(item, dict) and item.get("taxonomy") == "status" and clean_text(str(item.get("name", "")))
    ] if isinstance(tax_entries, list) else []

    summary = (
        strip_html_to_text(payload.get("content", {}).get("rendered"))
        or strip_html_to_text(payload.get("excerpt", {}).get("rendered"))
    )

    return {
        "title": strip_html_to_text(payload.get("title", {}).get("rendered")),
        "title_ko": title_ko,
        "summary": summary,
        "alternative_title": ", ".join(alt_titles) if alt_titles else None,
        "author": ", ".join(dedupe_keep_order(authors)) if authors else None,
        "artist": ", ".join(dedupe_keep_order(artists)) if artists else None,
        "genres": ", ".join(dedupe_keep_order(genres)) if genres else None,
        "status": statuses[0] if statuses else None,
        "serialization": clean_text(str(meta.get("serialization", ""))) if isinstance(meta, dict) and clean_text(str(meta.get("serialization", ""))) else None,
        "thumbnail": clean_text(str(meta.get("thumbnail", ""))) if isinstance(meta, dict) and clean_text(str(meta.get("thumbnail", ""))) else None,
    }


def fetch_rawkuma_manga_metadata(url: str) -> dict:
    session = create_rawkuma_session()
    try:
        page_html, response = fetch_rawkuma_html(
            session,
            url,
            referer=get_site_root_referer(url),
            timeout=20,
            expected_selectors=[
                "title",
                'meta[property=\"og:title\"]',
                '[hx-get*=\"action=chapter_list\"]',
            ],
        )
    except HTTPException:
        return {}

    metadata: dict[str, str | None] = {}
    api_url = extract_rawkuma_manga_api_url(
        response.headers.get("Link") if response is not None else None,
        page_html,
    )

    if api_url:
        try:
            api_response = rawkuma_get(
                session,
                api_url,
                referer=url,
                ajax=True,
                timeout=20,
            )
            api_response.raise_for_status()
            payload = api_response.json()
            if isinstance(payload, dict):
                metadata = parse_rawkuma_manga_metadata_payload(payload)
        except (requests.RequestException, ValueError):
            metadata = {}

    soup = BeautifulSoup(page_html, "html.parser")
    title_tag = soup.select_one("title")
    og_title = soup.select_one('meta[property="og:title"]')
    og_description = soup.select_one('meta[property="og:description"]')
    og_image = soup.select_one('meta[property="og:image"]')

    title_fallback = None
    if title_tag:
        title_fallback = clean_text(title_tag.get_text(" ", strip=True))
        title_fallback = re.sub(r"\s*-\s*Rawkuma\s*$", "", title_fallback)

    if not metadata.get("title"):
        metadata["title"] = (
            strip_html_to_text(og_title.get("content")) if og_title and og_title.get("content") else title_fallback
        )

    if not metadata.get("summary") and og_description and og_description.get("content"):
        metadata["summary"] = strip_html_to_text(og_description.get("content"))

    if not metadata.get("thumbnail") and og_image and og_image.get("content"):
        metadata["thumbnail"] = clean_text(str(og_image.get("content")))

    if metadata.get("thumbnail") and not is_absolute_http_url(str(metadata["thumbnail"])):
        metadata["thumbnail"] = urljoin(url, str(metadata["thumbnail"]))

    return metadata


def resolve_library_manga_metadata(req: MangaLibraryUpsertRequest) -> dict:
    manga_id = generate_manga_id(req.url)
    existing_row = fetch_library_manga_info_row(manga_id)
    fetched = fetch_rawkuma_manga_metadata(req.url)
    requested_title_ko = (
        normalize_db_text(req.title_ko)
        or normalize_db_text(req.selected_candidate)
        or normalize_db_text(req.corrected_query)
        or normalize_db_text(req.source_title_input)
    )
    summary = normalize_db_text(req.summary) or normalize_db_text(fetched.get("summary"))
    summary_ko = normalize_db_text(req.summary_ko)

    if not summary_ko and summary:
        existing_summary = normalize_db_text(existing_row.get("summary")) if existing_row else None
        existing_summary_ko = normalize_db_text(existing_row.get("summary_ko")) if existing_row else None
        if existing_summary == summary and existing_summary_ko:
            summary_ko = existing_summary_ko
        else:
            try:
                summary_ko = normalize_db_text(
                    translate_manga_summary_to_ko(
                        summary,
                        title=normalize_db_text(req.title) or normalize_db_text(fetched.get("title")),
                        title_ko=requested_title_ko or normalize_db_text(fetched.get("title_ko")),
                    )
                )
            except HTTPException as exc:
                print(f"warning: manga summary translation failed for {req.url}: {exc.detail}")

    return {
        "title": normalize_db_text(req.title) or normalize_db_text(fetched.get("title")) or "",
        "title_ko": requested_title_ko or normalize_db_text(fetched.get("title_ko")),
        "url": req.url,
        "thumbnail": normalize_db_text(req.thumbnail) or normalize_db_text(fetched.get("thumbnail")),
        "provider": normalize_db_text(req.provider) or "rawkuma",
        "summary": summary,
        "summary_ko": summary_ko,
        "alternative_title": normalize_db_text(req.alternative_title) or normalize_db_text(fetched.get("alternative_title")),
        "author": normalize_db_text(req.author) or normalize_db_text(fetched.get("author")),
        "artist": normalize_db_text(req.artist) or normalize_db_text(fetched.get("artist")),
        "genres": normalize_db_text(req.genres) or normalize_db_text(fetched.get("genres")),
        "status": normalize_db_text(req.status) or normalize_db_text(fetched.get("status")),
        "serialization": normalize_db_text(req.serialization) or normalize_db_text(fetched.get("serialization")),
        "source_title_input": normalize_db_text(req.source_title_input),
        "corrected_query": normalize_db_text(req.corrected_query),
        "selected_candidate": normalize_db_text(req.selected_candidate),
        "selected_jp_candidate": normalize_db_text(req.selected_jp_candidate),
        "selected_jp_candidate_kind": normalize_db_text(req.selected_jp_candidate_kind),
    }


@app.post("/api/library/mangas", response_model=MangaLibraryResponse)
def create_or_update_library_manga(req: MangaLibraryUpsertRequest):
    manga_id = generate_manga_id(req.url)
    metadata = resolve_library_manga_metadata(req)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO manga_info (
                        manga_id,
                        title,
                        title_ko,
                        url,
                        thumbnail,
                        summary,
                        summary_ko,
                        alternative_title,
                        author,
                        artist,
                        genres,
                        status,
                        serialization,
                        provider,
                        source_title_input,
                        corrected_query,
                        selected_candidate,
                        selected_jp_candidate,
                        selected_jp_candidate_kind
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        title = VALUES(title),
                        title_ko = VALUES(title_ko),
                        url = VALUES(url),
                        thumbnail = VALUES(thumbnail),
                        summary = VALUES(summary),
                        summary_ko = VALUES(summary_ko),
                        alternative_title = VALUES(alternative_title),
                        author = VALUES(author),
                        artist = VALUES(artist),
                        genres = VALUES(genres),
                        status = VALUES(status),
                        serialization = VALUES(serialization),
                        provider = VALUES(provider),
                        source_title_input = VALUES(source_title_input),
                        corrected_query = VALUES(corrected_query),
                        selected_candidate = VALUES(selected_candidate),
                        selected_jp_candidate = VALUES(selected_jp_candidate),
                        selected_jp_candidate_kind = VALUES(selected_jp_candidate_kind)
                    """,
                    (
                        manga_id,
                        metadata["title"],
                        metadata["title_ko"],
                        metadata["url"],
                        metadata["thumbnail"],
                        metadata["summary"],
                        metadata["summary_ko"],
                        metadata["alternative_title"],
                        metadata["author"],
                        metadata["artist"],
                        metadata["genres"],
                        metadata["status"],
                        metadata["serialization"],
                        metadata["provider"],
                        metadata["source_title_input"],
                        metadata["corrected_query"],
                        metadata["selected_candidate"],
                        metadata["selected_jp_candidate"],
                        metadata["selected_jp_candidate_kind"],
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb upsert failed: {exc}") from exc

    return fetch_library_manga_by_id(manga_id)


@app.get("/api/library/mangas/ocr-jobs", response_model=MangaOcrBatchJobListResponse)
def list_library_manga_ocr_jobs():
    return {"items": list_active_manga_ocr_job_states()}


@app.post(
    "/api/library/mangas/{manga_id}/ocr-jobs/start",
    response_model=MangaOcrBatchJobStatusResponse,
)
def start_library_manga_ocr_job(manga_id: str, req: MangaOcrBatchJobStartRequest):
    return start_manga_ocr_batch_job(manga_id, req)


@app.post(
    "/api/library/mangas/{manga_id}/ocr-jobs/stop",
    response_model=MangaOcrBatchJobStatusResponse,
)
def stop_library_manga_ocr_job(manga_id: str, req: MangaOcrBatchJobStopRequest):
    return stop_manga_ocr_batch_job(manga_id, req)


@app.patch("/api/library/mangas/{manga_id}", response_model=MangaLibraryResponse)
def update_library_manga_title(manga_id: str, req: MangaLibraryTitleUpdateRequest):
    fetch_library_manga_by_id(manga_id)

    normalized_title = normalize_db_text(req.title)
    if not normalized_title:
        raise HTTPException(status_code=400, detail="제목은 비울 수 없습니다.")

    normalized_title_ko = normalize_db_text(req.title_ko)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE manga_info
                    SET
                        title = %s,
                        title_ko = %s
                    WHERE manga_id = %s
                    """,
                    (
                        normalized_title,
                        normalized_title_ko,
                        manga_id,
                    ),
                )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb update failed: {exc}") from exc

    return fetch_library_manga_by_id(manga_id)


@app.delete("/api/library/mangas/{manga_id}", response_model=MangaLibraryDeleteResponse)
def remove_library_manga(manga_id: str):
    return delete_library_manga(manga_id)


@app.get("/api/library/mangas", response_model=MangaLibraryListResponse)
def list_library_mangas():
    return {"items": [serialize_library_manga(row) for row in fetch_library_manga_rows()]}


@app.get("/api/anime-list", response_model=AnimeLibraryListResponse)
def list_anime_library():
    return {"items": [serialize_anime_library_row(row) for row in fetch_anime_library_rows()]}


@app.get("/api/anime-list/{anime_id}", response_model=AnimeLibraryResponse)
def get_anime_library_entry(anime_id: int):
    row = fetch_anime_library_row_by_id(anime_id)
    episodes = fetch_anime_library_episode_rows(anime_id)
    return serialize_anime_library_row(row, episodes=episodes)


@app.get("/api/anime-thumbnails/{anime_id}")
def get_anime_thumbnail(anime_id: int):
    return serve_anime_thumbnail(anime_id)


@app.post("/api/add-anime", response_model=AnimeLibraryAddResponse)
async def add_anime_library_entry(req: AnimeLibraryAddRequest):
    if req.dry_run:
        metadata = await resolve_anime_library_metadata(
            req.url,
            existing_row=None,
            episode_no=req.episode_no,
            prefer_sd_m3u8=req.prefer_sd_m3u8,
        )
        message = (
            f"{req.episode_no}화 테스트 미리보기입니다."
            if req.episode_no is not None
            else "애니메이션 테스트 미리보기입니다."
        )
        return build_anime_library_preview_response(metadata, message=message)

    return await upsert_anime_library_entry(
        req.url,
        episode_no=req.episode_no,
        prefer_sd_m3u8=req.prefer_sd_m3u8,
    )


@app.post("/api/anime-list/{anime_id}/refresh", response_model=AnimeLibraryAddResponse)
async def refresh_anime_library_entry(anime_id: int):
    row = fetch_anime_library_row_by_id(anime_id)
    source_url = normalize_anime_library_url(row.get("original_url")) or normalize_anime_library_url(row.get("m3u8_url"))
    if not source_url:
        raise HTTPException(status_code=404, detail="anime not found")

    return await upsert_anime_library_entry(source_url)


@app.post("/api/anime-list/{anime_id}/sync-macmini", response_model=AnimeLibraryMacMiniSyncResponse)
def sync_anime_macmini(anime_id: int):
    return sync_library_anime_to_macmini(anime_id)


@app.delete("/api/anime-list/{anime_id}", response_model=AnimeLibraryDeleteResponse)
def delete_anime_library_entry(anime_id: int):
    fetch_anime_library_row_by_id(anime_id)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    DELETE FROM anime_library
                    WHERE id = %s
                    """,
                    (anime_id,),
                )
                if cursor.rowcount <= 0:
                    raise HTTPException(status_code=404, detail="anime not found")
    except HTTPException:
        raise
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    return {"id": anime_id, "deleted": True}


@app.get("/api/proxy/m3u8")
async def proxy_m3u8(url: str):
    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="Invalid URL")

    try:
        response = requests.get(url, headers=HLS_PROXY_HEADERS, timeout=20)
        response.raise_for_status()
        m3u8_content = response.text
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch m3u8: {exc}")

    lines = m3u8_content.splitlines()
    new_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            if 'URI="' in line:
                uri_match = re.search(r'URI="([^"]+)"', line)
                if uri_match:
                    key_uri = uri_match.group(1)
                    absolute_key_uri = urljoin(url, key_uri)
                    proxied_key_uri = f"{BACKEND_PUBLIC_BASE_URL}/api/proxy/ts?url={quote(absolute_key_uri)}"
                    new_line = line.replace(key_uri, proxied_key_uri)
                    new_lines.append(new_line)
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)
        else:
            absolute_segment_url = urljoin(url, line)
            if absolute_segment_url.endswith(".m3u8"):
                proxied_url = f"{BACKEND_PUBLIC_BASE_URL}/api/proxy/m3u8?url={quote(absolute_segment_url)}"
            else:
                proxied_url = f"{BACKEND_PUBLIC_BASE_URL}/api/proxy/ts?url={quote(absolute_segment_url)}"
            new_lines.append(proxied_url)

    new_m3u8_content = "\n".join(new_lines)
    return Response(content=new_m3u8_content, media_type="application/vnd.apple.mpegurl")


@app.get("/api/proxy/ts")
async def proxy_ts(url: str):
    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="Invalid URL")

    response = requests.get(url, headers=HLS_PROXY_HEADERS, timeout=30, stream=True)
    response.raise_for_status()
    return StreamingResponse(response.iter_content(chunk_size=8192), media_type=response.headers.get("Content-Type"))


def fetch_rawkuma_chapters(url: str):
    session = create_rawkuma_session()
    try:
        page_html, _response = fetch_rawkuma_html(
            session,
            url,
            referer=get_site_root_referer(url),
            timeout=20,
            expected_selectors=[
                "#chapter-list[hx-get]",
                '[hx-get*=\"action=chapter_list\"]',
                "li[data-num]",
                "a[href*='chapter-']",
            ],
        )
    except HTTPException as exc:
        raise HTTPException(status_code=502, detail=f"rawkuma request failed: {exc.detail}") from exc
    soup = BeautifulSoup(page_html, "html.parser")
    chapters: list[dict[str, str]] = []

    chapter_list_node = soup.select_one("#chapter-list[hx-get]") or soup.select_one(
        '[hx-get*="action=chapter_list"]'
    )
    chapter_list_url = None
    if chapter_list_node and chapter_list_node.get("hx-get"):
        chapter_list_url = urljoin(url, clean_text(unescape(str(chapter_list_node.get("hx-get") or ""))))

    if chapter_list_url:
        try:
            chapter_list_response = rawkuma_get(
                session,
                chapter_list_url,
                referer=url,
                ajax=True,
                timeout=20,
            )
            chapter_list_response.raise_for_status()
            ajax_soup = BeautifulSoup(chapter_list_response.text, "html.parser")
            for anchor in ajax_soup.select("div[data-chapter-number] > a[href]"):
                href = clean_text(str(anchor.get("href") or ""))
                if not href:
                    continue
                title = clean_text(anchor.select_one("span").get_text(" ", strip=True)) if anchor.select_one("span") else ""
                if not title:
                    chapter_item = anchor.find_parent("div", attrs={"data-chapter-number": True})
                    chapter_number = clean_text(str(chapter_item.get("data-chapter-number") or "")) if chapter_item else ""
                    title = f"Chapter {chapter_number}" if chapter_number else ""
                chapters.append({"title": title or href, "url": urljoin(url, href)})
        except requests.RequestException:
            chapters = []

    # Fallback 로직 (구버전 테마나 AJAX 응답 실패 대비)
    if not chapters:
        for li in soup.select("li[data-num], #chapterlist li, .eplister li, .bxcl li"):
            a_tag = li.select_one("a[href]")
            if not a_tag:
                continue
            href = clean_text(str(a_tag.get("href") or ""))
            title_tag = li.select_one(".chapternum") or li.select_one(".chap") or a_tag
            title = clean_text(title_tag.get_text(" ", strip=True))
            if href:
                chapters.append({"title": title or href, "url": urljoin(url, href)})

    if not chapters:
        for a_tag in soup.select("a[href*='chapter-']"):
            href = clean_text(str(a_tag.get("href") or ""))
            if not href:
                continue
            title = clean_text(a_tag.get_text(" ", strip=True))
            chapters.append({"title": title or href, "url": urljoin(url, href)})

    seen = set()
    deduped = []
    for chapter in chapters:
        chapter_url = chapter["url"]
        if chapter_url in seen:
            continue
        seen.add(chapter_url)
        deduped.append(chapter)

    deduped.reverse()
    return deduped


def fetch_pending_manga_episode_rows(manga_id: str, episode_count: int | None = None) -> list[dict]:
    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                if episode_count is None:
                    cursor.execute(
                        """
                        SELECT id, manga_id, episode_no, episode_title, episode_url, status
                        FROM manga_episode
                        WHERE manga_id = %s AND status = 'pending'
                        ORDER BY episode_no ASC
                        """,
                        (manga_id,),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT id, manga_id, episode_no, episode_title, episode_url, status
                        FROM manga_episode
                        WHERE manga_id = %s AND status = 'pending'
                        ORDER BY episode_no ASC
                        LIMIT %s
                        """,
                        (manga_id, episode_count),
                    )
                return cursor.fetchall()
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc


def list_local_manga_episode_image_files(episode_dir: str) -> list[str]:
    if not os.path.isdir(episode_dir):
        return []

    supported_extensions = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
    image_paths: list[str] = []
    for filename in os.listdir(episode_dir):
        absolute_path = os.path.join(episode_dir, filename)
        if not os.path.isfile(absolute_path):
            continue
        _, extension = os.path.splitext(filename)
        if extension.lower() not in supported_extensions:
            continue
        image_paths.append(absolute_path)

    def sort_key(path: str) -> tuple[int, str]:
        filename = os.path.basename(path)
        stem, _ = os.path.splitext(filename)
        try:
            return (int(stem), filename)
        except ValueError:
            return (10**9, filename)

    return sorted(image_paths, key=sort_key)


def resolve_manga_episode_page_image_path(
    manga_id: str,
    episode_no: int,
    episode_title: str | None,
    page_no: int,
    stored_path: str | None = None,
    stored_url: str | None = None,
) -> str | None:
    resolved_stored_path = resolve_local_path(stored_path)
    if resolved_stored_path and os.path.isfile(resolved_stored_path):
        return resolved_stored_path

    normalized_url = clean_text(stored_url or "")
    if normalized_url and not re.match(r"^https?://", normalized_url, flags=re.IGNORECASE):
        resolved_stored_url = resolve_local_path(normalized_url)
        if resolved_stored_url and os.path.isfile(resolved_stored_url):
            return resolved_stored_url

    if page_no <= 0:
        return None

    episode_dir = get_manga_episode_storage_dir(manga_id, episode_no, episode_title)
    image_files = list_local_manga_episode_image_files(episode_dir)
    if page_no > len(image_files):
        return None

    return image_files[page_no - 1]


def sync_library_manga_storage(manga_id: str) -> dict:
    manga = fetch_library_manga_by_id(manga_id)
    episode_rows = fetch_library_manga_episode_rows(manga_id)
    if not episode_rows:
        raise HTTPException(status_code=404, detail="동기화할 회차가 없습니다.")

    synced_episode_count = 0
    image_upsert_count = 0
    updated_ocr_page_count = 0
    missing_storage_episode_count = 0

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                for episode_row in episode_rows:
                    episode_id = int(episode_row["id"])
                    episode_no = int(episode_row.get("episode_no") or 0)
                    episode_title = episode_row.get("episode_title")
                    episode_dir = get_manga_episode_storage_dir(
                        manga_id,
                        episode_no,
                        episode_title,
                    )
                    image_files = list_local_manga_episode_image_files(episode_dir)
                    if not image_files:
                        missing_storage_episode_count += 1
                        continue

                    cursor.execute(
                        """
                        SELECT order_idx, image_url
                        FROM manga_image
                        WHERE episode_id = %s
                        ORDER BY order_idx ASC
                        """,
                        (episode_id,),
                    )
                    existing_image_rows = cursor.fetchall()
                    existing_image_url_by_order = {
                        int(row.get("order_idx") or 0): normalize_db_text(row.get("image_url"))
                        for row in existing_image_rows
                    }

                    upserted_image_infos: dict[int, dict[str, str]] = {}
                    for order_idx, image_path in enumerate(image_files, start=1):
                        relative_image_path = make_repo_relative_path(image_path)
                        image_url = (
                            existing_image_url_by_order.get(order_idx)
                            or relative_image_path
                        )
                        cursor.execute(
                            """
                            INSERT INTO manga_image (episode_id, image_url, image_path, order_idx)
                            VALUES (%s, %s, %s, %s)
                            ON DUPLICATE KEY UPDATE
                                image_url = VALUES(image_url),
                                image_path = VALUES(image_path)
                            """,
                            (
                                episode_id,
                                image_url,
                                relative_image_path,
                                order_idx,
                            ),
                        )
                        upserted_image_infos[order_idx] = {
                            "image_url": image_url,
                            "image_path": relative_image_path,
                        }

                    cursor.execute(
                        """
                        DELETE FROM manga_image
                        WHERE episode_id = %s
                          AND order_idx > %s
                        """,
                        (episode_id, len(image_files)),
                    )
                    cursor.execute(
                        """
                        UPDATE manga_episode
                        SET status = 'downloaded'
                        WHERE id = %s
                        """,
                        (episode_id,),
                    )

                    cursor.execute(
                        """
                        SELECT id, page_no
                        FROM manga_ocr_page
                        WHERE episode_id = %s
                        ORDER BY page_no ASC
                        """,
                        (episode_id,),
                    )
                    ocr_page_rows = cursor.fetchall()
                    for ocr_page_row in ocr_page_rows:
                        page_no = int(ocr_page_row.get("page_no") or 0)
                        matched_image_info = upserted_image_infos.get(page_no)
                        if not matched_image_info:
                            continue
                        cursor.execute(
                            """
                            UPDATE manga_ocr_page
                            SET image_url = %s,
                                image_path = %s
                            WHERE id = %s
                            """,
                            (
                                matched_image_info["image_url"],
                                matched_image_info["image_path"],
                                int(ocr_page_row["id"]),
                            ),
                        )
                        updated_ocr_page_count += 1

                    synced_episode_count += 1
                    image_upsert_count += len(image_files)
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb sync failed: {exc}") from exc

    return {
        "manga": fetch_library_manga_by_id(manga_id),
        "synced_episode_count": synced_episode_count,
        "image_upsert_count": image_upsert_count,
        "updated_ocr_page_count": updated_ocr_page_count,
        "missing_storage_episode_count": missing_storage_episode_count,
    }


def get_library_manga_health_check(manga_id: str) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode_rows = fetch_library_manga_episode_rows(manga_id)

    source_missing_episodes: list[dict] = []
    translation_incomplete_episodes: list[dict] = []
    render_missing_episodes: list[dict] = []

    for episode_row in episode_rows:
        episode = serialize_library_manga_episode(episode_row)
        episode_id = int(episode["id"])
        episode_no = int(episode["episode_no"])
        episode_title = episode.get("episode_title") or ""

        image_files = list_local_manga_episode_image_files(
            get_manga_episode_storage_dir(
                manga_id,
                episode_no,
                episode_title,
            )
        )
        source_actual_count = len(image_files)
        source_expected_count = int(episode["image_count"])
        if source_actual_count < source_expected_count:
            source_missing_episodes.append(
                {
                    "episode_id": episode_id,
                    "episode_no": episode_no,
                    "episode_title": episode_title,
                    "expected_count": source_expected_count,
                    "actual_count": source_actual_count,
                }
            )

        translated_count = int(episode["translated_block_count"])
        recognized_count = int(episode["recognized_block_count"])
        ocr_page_count = int(episode["ocr_page_count"])
        image_count = int(episode["image_count"])
        if not has_matching_manga_episode_page_inventory(image_count, ocr_page_count):
            translation_incomplete_episodes.append(
                {
                    "episode_id": episode_id,
                    "episode_no": episode_no,
                    "episode_title": episode_title,
                    "expected_count": image_count,
                    "actual_count": ocr_page_count,
                }
            )
        elif translated_count < recognized_count:
            translation_incomplete_episodes.append(
                {
                    "episode_id": episode_id,
                    "episode_no": episode_no,
                    "episode_title": episode_title,
                    "expected_count": recognized_count,
                    "actual_count": translated_count,
                }
            )

        rendered_count = int(episode["rendered_page_count"])
        if rendered_count < image_count:
            render_missing_episodes.append(
                {
                    "episode_id": episode_id,
                    "episode_no": episode_no,
                    "episode_title": episode_title,
                    "expected_count": image_count,
                    "actual_count": rendered_count,
                }
            )

    total_episode_count = len(episode_rows)
    return {
        "manga_id": manga_id,
        "source_ok_count": total_episode_count - len(source_missing_episodes),
        "source_missing_count": len(source_missing_episodes),
        "source_missing_episodes": source_missing_episodes,
        "translation_complete_count": total_episode_count - len(translation_incomplete_episodes),
        "translation_incomplete_count": len(translation_incomplete_episodes),
        "translation_incomplete_episodes": translation_incomplete_episodes,
        "render_complete_count": total_episode_count - len(render_missing_episodes),
        "render_missing_count": len(render_missing_episodes),
        "render_missing_episodes": render_missing_episodes,
    }


def delete_library_manga(manga_id: str) -> dict:
    manga = fetch_library_manga_by_id(manga_id)
    source_dir = os.path.join(MANGA_IMAGE_STORAGE_DIR, manga_id)
    rendered_dir = os.path.join(MANGA_RENDERED_STORAGE_DIR, manga_id)

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM manga_info WHERE manga_id = %s", (manga_id,))
                if cursor.rowcount <= 0:
                    raise HTTPException(status_code=404, detail="manga not found")
    except HTTPException:
        raise
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb query failed: {exc}") from exc

    removed_source_dir = False
    removed_rendered_dir = False

    try:
        if os.path.isdir(source_dir):
            shutil.rmtree(source_dir)
            removed_source_dir = True
        if os.path.isdir(rendered_dir):
            shutil.rmtree(rendered_dir)
            removed_rendered_dir = True
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"manga storage delete failed: {exc}") from exc

    return {
        "manga_id": manga["manga_id"],
        "deleted": True,
        "removed_source_dir": removed_source_dir,
        "removed_rendered_dir": removed_rendered_dir,
        "source_dir": source_dir,
        "rendered_dir": rendered_dir,
    }


def summarize_command_output(stdout: str, stderr: str) -> str | None:
    lines = [
        line.strip()
        for line in f"{stdout}\n{stderr}".splitlines()
        if clean_text(line)
    ]
    if not lines:
        return None

    summary = " | ".join(lines[-3:])
    if len(summary) > 500:
        return f"{summary[:497]}..."
    return summary


def get_macmini_sync_progress_path(manga_id: str) -> str:
    return os.path.join(BASE_DIR, ".local", "macmini_sync", f"{manga_id}.json")


def read_macmini_sync_progress(manga_id: str) -> dict | None:
    progress_path = get_macmini_sync_progress_path(manga_id)
    if not os.path.isfile(progress_path):
        return None
    try:
        with open(progress_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def get_anime_macmini_sync_progress_path(anime_id: int) -> str:
    return os.path.join(BASE_DIR, ".local", "macmini_sync", f"anime_{anime_id}.json")


def read_anime_macmini_sync_progress(anime_id: int) -> dict | None:
    progress_path = get_anime_macmini_sync_progress_path(anime_id)
    if not os.path.isfile(progress_path):
        return None
    try:
        with open(progress_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def sync_library_manga_to_macmini(manga_id: str) -> dict:
    manga = fetch_library_manga_by_id(manga_id)

    db_script_path = os.path.join(BASE_DIR, "sync-macmini-db.sh")
    storage_script_path = os.path.join(BASE_DIR, "sync-macmini-storage.sh")
    if not os.path.isfile(db_script_path):
        raise HTTPException(status_code=500, detail="맥미니 DB 동기화 스크립트를 찾지 못했습니다.")
    if not os.path.isfile(storage_script_path):
        raise HTTPException(status_code=500, detail="맥미니 스토리지 동기화 스크립트를 찾지 못했습니다.")

    progress_path = get_macmini_sync_progress_path(manga_id)
    env_with_progress = dict(os.environ)
    env_with_progress["TRANSNOVEL_SYNC_PROGRESS_PATH"] = progress_path

    try:
        db_result = subprocess.run(
            [db_script_path, "--manga-id", manga_id],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
            env=env_with_progress,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail=f"맥미니 DB 동기화 시간 초과: {exc}") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"맥미니 DB 동기화 실행 실패: {exc}") from exc

    try:
        storage_result = subprocess.run(
            [storage_script_path, manga_id],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
            env=env_with_progress,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail=f"맥미니 스토리지 동기화 시간 초과: {exc}") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"맥미니 스토리지 동기화 실행 실패: {exc}") from exc

    return {
        "manga": manga,
        "manga_id": manga_id,
        "db_synced": db_result.returncode == 0,
        "storage_synced": storage_result.returncode == 0,
        "db_exit_code": int(db_result.returncode),
        "storage_exit_code": int(storage_result.returncode),
        "db_summary": summarize_command_output(db_result.stdout, db_result.stderr),
        "storage_summary": summarize_command_output(storage_result.stdout, storage_result.stderr),
        "progress": read_macmini_sync_progress(manga_id),
    }


def sync_library_anime_to_macmini(anime_id: int) -> dict:
    anime = fetch_anime_library_row_by_id(anime_id)

    db_script_path = os.path.join(BASE_DIR, "sync-macmini-db.sh")
    if not os.path.isfile(db_script_path):
        raise HTTPException(status_code=500, detail="맥미니 DB 동기화 스크립트를 찾지 못했습니다.")

    progress_path = get_anime_macmini_sync_progress_path(anime_id)
    env_with_progress = dict(os.environ)
    env_with_progress["TRANSNOVEL_SYNC_PROGRESS_PATH"] = progress_path

    try:
        db_result = subprocess.run(
            [db_script_path, "--anime-id", str(anime_id)],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
            env=env_with_progress,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail=f"맥미니 DB 동기화 시간 초과: {exc}") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"맥미니 DB 동기화 실행 실패: {exc}") from exc

    return {
        "anime": anime,
        "anime_id": anime_id,
        "db_synced": db_result.returncode == 0,
        "db_exit_code": int(db_result.returncode),
        "db_summary": summarize_command_output(db_result.stdout, db_result.stderr),
        "progress": read_anime_macmini_sync_progress(anime_id),
    }


@app.get("/api/library/mangas/{manga_id}/sync-macmini/status")
def get_library_manga_macmini_sync_status(manga_id: str):
    fetch_library_manga_by_id(manga_id)
    progress = read_macmini_sync_progress(manga_id) or {}
    return {"manga_id": manga_id, "progress": progress}


@app.post("/api/library/mangas/{manga_id}/refresh-episodes", response_model=MangaLibraryRefreshResponse)
def refresh_manga_episodes(manga_id: str):
    manga = fetch_library_manga_by_id(manga_id)
    metadata = resolve_library_manga_metadata(
        MangaLibraryUpsertRequest(
            title=manga["title"],
            title_ko=manga.get("title_ko"),
            url=manga["url"],
            thumbnail=manga.get("thumbnail"),
            provider=manga.get("provider") or "rawkuma",
            summary=manga.get("summary"),
            summary_ko=manga.get("summary_ko"),
            alternative_title=manga.get("alternative_title"),
            author=manga.get("author"),
            artist=manga.get("artist"),
            genres=manga.get("genres"),
            status=manga.get("status"),
            serialization=manga.get("serialization"),
            source_title_input=manga.get("source_title_input"),
            corrected_query=manga.get("corrected_query"),
            selected_candidate=manga.get("selected_candidate"),
            selected_jp_candidate=manga.get("selected_jp_candidate"),
            selected_jp_candidate_kind=manga.get("selected_jp_candidate_kind"),
        )
    )
    chapters = fetch_rawkuma_chapters(manga["url"])

    try:
        with get_mariadb_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE manga_info
                    SET
                        title = %s,
                        title_ko = %s,
                        thumbnail = %s,
                        summary = %s,
                        summary_ko = %s,
                        alternative_title = %s,
                        author = %s,
                        artist = %s,
                        genres = %s,
                        status = %s,
                        serialization = %s,
                        provider = %s
                    WHERE manga_id = %s
                    """,
                    (
                        metadata["title"],
                        metadata["title_ko"],
                        metadata["thumbnail"],
                        metadata["summary"],
                        metadata["summary_ko"],
                        metadata["alternative_title"],
                        metadata["author"],
                        metadata["artist"],
                        metadata["genres"],
                        metadata["status"],
                        metadata["serialization"],
                        metadata["provider"],
                        manga_id,
                    ),
                )
                for idx, ch in enumerate(chapters, start=1):
                    cur.execute(
                        """
                        INSERT INTO manga_episode (manga_id, episode_no, episode_title, episode_url, status)
                        VALUES (%s, %s, %s, %s, 'pending')
                        ON DUPLICATE KEY UPDATE
                            episode_title = VALUES(episode_title),
                            episode_url = VALUES(episode_url)
                        """,
                        (manga_id, idx, ch["title"], ch["url"]),
                    )
                cur.execute(
                    """
                    DELETE FROM manga_episode
                    WHERE manga_id = %s
                      AND status IN ('pending', 'skipped')
                      AND episode_no > %s
                    """,
                    (manga_id, len(chapters)),
                )
        return {"manga": fetch_library_manga_by_id(manga_id), "fetched_count": len(chapters)}
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


def prepare_library_manga_episode_ocr(manga_id: str, episode_id: int) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    if (episode_row.get("status") or "") != "downloaded":
        raise HTTPException(
            status_code=400,
            detail="이미지를 먼저 다운로드한 회차만 OCR 준비를 시작할 수 있습니다.",
        )

    image_rows = fetch_manga_image_rows_for_episode(episode_id)
    if not image_rows:
        raise HTTPException(status_code=404, detail="OCR 대상 페이지 이미지가 없습니다.")

    if Image is None:
        raise HTTPException(
            status_code=503,
            detail="Pillow is not installed. OCR prepare is unavailable.",
        )

    release_ollama_model_resources()

    prepared_page_count = 0
    detected_block_count = 0

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    DELETE ob
                    FROM manga_ocr_block AS ob
                    INNER JOIN manga_ocr_page AS op
                        ON op.id = ob.page_id
                    WHERE op.episode_id = %s
                    """,
                    (episode_id,),
                )
                cursor.execute(
                    "DELETE FROM manga_ocr_page WHERE episode_id = %s",
                    (episode_id,),
                )

                for image_row in image_rows:
                    source_path = resolve_manga_episode_page_image_path(
                        manga_id,
                        int(episode_row.get("episode_no") or 0),
                        episode_row.get("episode_title"),
                        int(image_row.get("order_idx") or 0),
                        stored_path=normalize_db_text(image_row.get("image_path")),
                        stored_url=normalize_db_text(image_row.get("image_url")),
                    )
                    if not source_path:
                        raise HTTPException(
                            status_code=404,
                            detail=(
                                f"OCR 대상 이미지 경로가 비어 있습니다. "
                                f"{int(episode_row.get('episode_no') or 0)}화 "
                                f"{int(image_row.get('order_idx') or 0)}페이지 파일을 찾지 못했습니다."
                            ),
                        )

                    cursor.execute(
                        """
                        UPDATE manga_image
                        SET image_path = %s
                        WHERE id = %s
                        """,
                        (
                            make_repo_relative_path(source_path),
                            int(image_row["id"]),
                        ),
                    )

                    width = None
                    height = None
                    status = "ready"
                    last_error = None
                    blocks: list[dict] = []

                    try:
                        analysis = analyze_manga_page_image(source_path)
                        width = int(analysis.get("width")) if analysis.get("width") is not None else None
                        height = int(analysis.get("height")) if analysis.get("height") is not None else None
                        blocks = analysis.get("blocks") or []
                    except HTTPException as exc:
                        status = "error"
                        last_error = str(exc.detail)

                    cursor.execute(
                        """
                        INSERT INTO manga_ocr_page (
                            episode_id,
                            manga_id,
                            page_no,
                            image_url,
                            image_path,
                            width,
                            height,
                            status,
                            last_error
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            episode_id,
                            manga_id,
                            int(image_row.get("order_idx") or 0),
                            normalize_db_text(image_row.get("image_url")),
                            source_path,
                            width,
                            height,
                            status,
                            last_error,
                        ),
                    )
                    page_id = int(cursor.lastrowid)
                    prepared_page_count += 1

                    for block_no, block in enumerate(blocks, start=1):
                        cursor.execute(
                            """
                            INSERT INTO manga_ocr_block (
                                page_id,
                                block_no,
                                bbox_x,
                                bbox_y,
                                bbox_width,
                                bbox_height,
                                text_original,
                                text_translated,
                                confidence,
                                detection_source
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, NULL, NULL, %s, %s)
                            """,
                            (
                                page_id,
                                block_no,
                                int(block.get("bbox_x") or 0),
                                int(block.get("bbox_y") or 0),
                                int(block.get("bbox_width") or 0),
                                int(block.get("bbox_height") or 0),
                                block.get("confidence"),
                                normalize_db_text(block.get("detection_source")) or "heuristic",
                            ),
                        )
                    detected_block_count += len(blocks)
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb update failed: {exc}") from exc

    return {
        "manga_id": manga_id,
        "episode": serialize_library_manga_episode(
            fetch_library_manga_episode_row(manga_id, episode_id)
        ),
        "page_count": prepared_page_count,
        "block_count": detected_block_count,
    }


def get_library_manga_episode_ocr(manga_id: str, episode_id: int) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode = serialize_library_manga_episode(fetch_library_manga_episode_row(manga_id, episode_id))
    page_rows = fetch_manga_ocr_page_rows(episode_id)
    block_rows = fetch_manga_ocr_block_rows([int(row["id"]) for row in page_rows])
    blocks_by_page_id: dict[int, list[dict]] = defaultdict(list)
    for row in block_rows:
        blocks_by_page_id[int(row["page_id"])].append(serialize_manga_ocr_block(row))

    items = [
        serialize_manga_ocr_page(
            row,
            blocks=blocks_by_page_id.get(int(row["id"]), []),
        )
        for row in page_rows
    ]

    return {
        "manga_id": manga_id,
        "episode": episode,
        "page_count": len(items),
        "block_count": sum(len(item["blocks"]) for item in items),
        "items": items,
    }


def run_library_manga_episode_ocr(manga_id: str, episode_id: int) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    if (episode_row.get("status") or "") != "downloaded":
        raise HTTPException(
            status_code=400,
            detail="이미지를 먼저 다운로드한 회차만 OCR을 실행할 수 있습니다.",
        )

    page_rows = fetch_manga_ocr_page_rows(episode_id)
    if not page_rows:
        raise HTTPException(
            status_code=400,
            detail="먼저 OCR 준비를 완료한 뒤 OCR을 실행해주세요.",
        )
    expected_image_count = int(episode_row.get("image_count") or 0)
    actual_ocr_page_count = len(page_rows)
    if not has_matching_manga_episode_page_inventory(expected_image_count, actual_ocr_page_count):
        raise HTTPException(
            status_code=400,
            detail=build_manga_episode_page_inventory_error_detail(
                expected_image_count,
                actual_ocr_page_count,
            ),
        )

    release_ollama_model_resources()

    block_rows = fetch_manga_ocr_block_rows([int(row["id"]) for row in page_rows])
    blocks_by_page_id: dict[int, list[dict]] = defaultdict(list)
    for row in block_rows:
        blocks_by_page_id[int(row["page_id"])].append(row)

    recognized_block_count = 0

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                for page_row in page_rows:
                    page_id = int(page_row["id"])
                    page_status = "recognized"
                    page_error = None
                    page_blocks = blocks_by_page_id.get(page_id, [])
                    source_path = resolve_manga_episode_page_image_path(
                        manga_id,
                        int(episode_row.get("episode_no") or 0),
                        episode_row.get("episode_title"),
                        int(page_row.get("page_no") or 0),
                        stored_path=normalize_db_text(page_row.get("image_path")),
                        stored_url=normalize_db_text(page_row.get("image_url")),
                    )

                    try:
                        if not source_path:
                            raise HTTPException(status_code=404, detail="OCR 대상 이미지 경로가 비어 있습니다.")
                        for block_row in page_blocks:
                            text_original = run_manga_ocr_on_block_image(
                                source_path,
                                int(block_row.get("bbox_x") or 0),
                                int(block_row.get("bbox_y") or 0),
                                int(block_row.get("bbox_width") or 0),
                                int(block_row.get("bbox_height") or 0),
                            )
                            cursor.execute(
                                """
                                UPDATE manga_ocr_block
                                SET text_original = %s
                                WHERE id = %s
                                """,
                                (
                                    text_original,
                                    int(block_row["id"]),
                                ),
                            )
                            if text_original:
                                recognized_block_count += 1
                    except HTTPException as exc:
                        page_status = "error"
                        page_error = str(exc.detail)
                    except Exception as exc:
                        page_status = "error"
                        page_error = str(exc)

                    cursor.execute(
                        """
                        UPDATE manga_ocr_page
                        SET status = %s, last_error = %s, image_path = %s
                        WHERE id = %s
                        """,
                        (
                            page_status,
                            page_error,
                            make_repo_relative_path(source_path) if source_path else "",
                            page_id,
                        ),
                    )
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=f"mariadb update failed: {exc}") from exc

    episode = serialize_library_manga_episode(fetch_library_manga_episode_row(manga_id, episode_id))
    return {
        "manga_id": manga_id,
        "episode": episode,
        "page_count": int(episode.get("ocr_page_count") or 0),
        "block_count": int(episode.get("ocr_block_count") or 0),
        "recognized_block_count": recognized_block_count,
    }


def translate_library_manga_episode_ocr(
    manga_id: str,
    episode_id: int,
    *,
    request_text_func=None,
    chunk_max_items: int = 40,
    chunk_max_chars: int = 2200,
) -> dict:
    manga = fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    episode_no = int(episode_row.get("episode_no") or 0)
    if (episode_row.get("status") or "") != "downloaded":
        raise HTTPException(
            status_code=400,
            detail="이미지를 먼저 다운로드한 회차만 번역할 수 있습니다.",
        )

    page_rows = fetch_manga_ocr_page_rows(episode_id)
    if not page_rows:
        raise HTTPException(
            status_code=400,
            detail="먼저 OCR 준비를 완료한 뒤 번역해주세요.",
        )
    expected_image_count = int(episode_row.get("image_count") or 0)
    actual_ocr_page_count = len(page_rows)
    if not has_matching_manga_episode_page_inventory(expected_image_count, actual_ocr_page_count):
        raise HTTPException(
            status_code=400,
            detail=build_manga_episode_page_inventory_error_detail(
                expected_image_count,
                actual_ocr_page_count,
            ),
        )

    completion_summary = summarize_manga_ocr_translation_completion(episode_id)
    passthrough_block_count = int(completion_summary["passthrough_block_count"])
    total_blocks = int(completion_summary["recognized_block_count"])
    already_translated_count = int(completion_summary["translated_block_count"])
    if passthrough_block_count > 0:
        autofill_passthrough_manga_ocr_blocks(episode_id)

    block_rows = fetch_manga_ocr_block_rows([int(row["id"]) for row in page_rows])
    target_block_rows = [
        row
        for row in block_rows
        if normalize_db_text(row.get("text_original"))
        and not is_effectively_translated_manga_ocr_block(
            row.get("text_original"),
            row.get("text_translated"),
        )
    ]

    set_manga_ocr_translation_progress(
        manga_id,
        episode_id,
        episode_no=episode_no,
        state="running",
        total_blocks=total_blocks,
        completed_blocks=already_translated_count,
        passthrough_block_count=passthrough_block_count,
        current_chunk_index=0,
        total_chunks=0,
        current_chunk_block_count=0,
        retry_count=0,
        last_retry_message=None,
        last_error=None,
    )

    if not target_block_rows:
        episode = serialize_library_manga_episode(fetch_library_manga_episode_row(manga_id, episode_id))
        set_manga_ocr_translation_progress(
            manga_id,
            episode_id,
            episode_no=episode_no,
            state="completed",
            total_blocks=int(episode.get("recognized_block_count") or 0),
            completed_blocks=int(episode.get("translated_block_count") or 0),
            current_chunk_index=0,
            total_chunks=0,
            current_chunk_block_count=0,
            last_error=None,
        )
        return {
            "manga_id": manga_id,
            "episode": episode,
            "recognized_block_count": int(episode.get("recognized_block_count") or 0),
            "translated_block_count": int(episode.get("translated_block_count") or 0),
        }

    chunks = chunk_manga_ocr_block_rows(
        target_block_rows,
        max_items=chunk_max_items,
        max_chars=chunk_max_chars,
    )
    translated_count = 0
    retry_count = 0

    def report_retry(*, retry_depth: int, chunk_size: int, left_size: int, right_size: int) -> None:
        nonlocal retry_count
        retry_count += 1
        set_manga_ocr_translation_progress(
            manga_id,
            episode_id,
            retry_count=retry_count,
            last_retry_message=(
                f"청크 {chunk_size}블럭 응답이 흔들려 {left_size}/{right_size}로 나눠 재시도"
                f" · 깊이 {retry_depth + 1}"
            ),
        )

    try:
        with get_mariadb_connection() as connection:
            with connection.cursor() as cursor:
                total_chunks = len(chunks)
                for chunk_index, chunk in enumerate(chunks, start=1):
                    set_manga_ocr_translation_progress(
                        manga_id,
                        episode_id,
                        current_chunk_index=chunk_index,
                        total_chunks=total_chunks,
                        current_chunk_block_count=len(chunk),
                    )
                    translated_by_id = translate_manga_ocr_block_chunk_to_ko(
                        chunk,
                        title=manga.get("title"),
                        title_ko=manga.get("title_ko"),
                        progress_reporter=report_retry,
                        request_text_func=request_text_func,
                    )
                    for row in chunk:
                        block_id = int(row["id"])
                        text_translated = translated_by_id.get(block_id)
                        cursor.execute(
                            """
                            UPDATE manga_ocr_block
                            SET text_translated = %s
                            WHERE id = %s
                            """,
                            (
                                text_translated,
                                block_id,
                            ),
                        )
                        if text_translated:
                            translated_count += 1
                            set_manga_ocr_translation_progress(
                                manga_id,
                                episode_id,
                                completed_blocks=already_translated_count + translated_count,
                            )
    except pymysql.MySQLError as exc:
        set_manga_ocr_translation_progress(
            manga_id,
            episode_id,
            state="error",
            last_error=f"mariadb update failed: {exc}",
        )
        raise HTTPException(status_code=502, detail=f"mariadb update failed: {exc}") from exc
    except HTTPException as exc:
        set_manga_ocr_translation_progress(
            manga_id,
            episode_id,
            state="error",
            last_error=str(exc.detail),
        )
        raise
    except Exception as exc:
        set_manga_ocr_translation_progress(
            manga_id,
            episode_id,
            state="error",
            last_error=str(exc),
        )
        raise

    episode = serialize_library_manga_episode(fetch_library_manga_episode_row(manga_id, episode_id))
    set_manga_ocr_translation_progress(
        manga_id,
        episode_id,
        episode_no=episode_no,
        state="completed",
        total_blocks=int(episode.get("recognized_block_count") or 0),
        completed_blocks=int(episode.get("translated_block_count") or 0),
        current_chunk_index=len(chunks),
        total_chunks=len(chunks),
        current_chunk_block_count=0,
        last_error=None,
    )
    return {
        "manga_id": manga_id,
        "episode": episode,
        "recognized_block_count": int(episode.get("recognized_block_count") or 0),
        "translated_block_count": int(episode.get("translated_block_count") or 0),
    }


def translate_library_manga_episode_ocr_with_free_llm(manga_id: str, episode_id: int) -> dict:
    return translate_library_manga_episode_ocr(
        manga_id,
        episode_id,
        request_text_func=lambda prompt: request_openrouter_response_text(
            prompt,
            model=OPENROUTER_FREE_MODEL,
            timeout=OPENROUTER_TRANSLATION_TIMEOUT_SECONDS,
            temperature=0.05,
        ),
    )


def translate_library_manga_episode_ocr_with_deepseek_web(
    manga_id: str,
    episode_id: int,
    *,
    lane: int = 1,
) -> dict:
    normalized_lane = normalize_deepseek_web_lane(lane)
    lane_config = DEEPSEEK_WEB_LANE_CONFIGS[normalized_lane]

    with deepseek_web_translation_locks[normalized_lane]:
        with DeepSeekWebTranslator(normalized_lane) as translator:
            if deepseek_web_episode_count_in_chat[normalized_lane] >= int(lane_config["episodes_per_chat"]):
                rotate_deepseek_chat_session(translator.driver, normalized_lane)
                translator.ensure_ready()
            result = translate_library_manga_episode_ocr(
                manga_id,
                episode_id,
                request_text_func=translator.request_text,
                chunk_max_items=int(lane_config["chunk_max_items"]),
                chunk_max_chars=int(lane_config["chunk_max_chars"]),
            )
            deepseek_web_episode_count_in_chat[normalized_lane] += 1
            return result


def get_library_manga_episode_ocr_translation_status(manga_id: str, episode_id: int) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    episode = serialize_library_manga_episode(episode_row)
    completion_summary = summarize_manga_ocr_translation_completion(episode_id)
    progress = get_manga_ocr_translation_progress(manga_id, episode_id)
    recognized_block_count = int(episode.get("recognized_block_count") or 0)
    translated_block_count = int(episode.get("translated_block_count") or 0)

    progress["episode_no"] = progress.get("episode_no") or int(episode.get("episode_no") or 0)
    progress["total_blocks"] = max(int(progress.get("total_blocks") or 0), recognized_block_count)
    progress["completed_blocks"] = max(
        int(progress.get("completed_blocks") or 0),
        translated_block_count,
    )
    progress["passthrough_block_count"] = max(
        int(progress.get("passthrough_block_count") or 0),
        int(completion_summary.get("passthrough_block_count") or 0),
    )

    if progress.get("state") == "idle":
        if recognized_block_count > 0 and translated_block_count >= recognized_block_count:
            progress["state"] = "completed"
        elif translated_block_count > 0:
            progress["state"] = "partial"

    return progress


def render_library_manga_episode_translated_images(manga_id: str, episode_id: int) -> dict:
    fetch_library_manga_by_id(manga_id)
    autofill_passthrough_manga_ocr_blocks(episode_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    episode = serialize_library_manga_episode(episode_row)
    episode_no = int(episode_row.get("episode_no") or 0)
    episode_title = episode_row.get("episode_title")

    if (episode_row.get("status") or "") != "downloaded":
        raise HTTPException(
            status_code=400,
            detail="이미지를 먼저 다운로드한 회차만 최종 이미지를 만들 수 있습니다.",
        )

    if (episode.get("translation_status") or "") != "translated":
        raise HTTPException(
            status_code=400,
            detail="번역이 끝난 회차만 최종 이미지를 만들 수 있습니다.",
        )

    page_rows = fetch_manga_ocr_page_rows(episode_id)
    if not page_rows:
        raise HTTPException(status_code=400, detail="OCR 준비 데이터가 없어 최종 이미지를 만들 수 없습니다.")
    expected_image_count = int(episode.get("image_count") or 0)
    actual_ocr_page_count = len(page_rows)
    if not has_matching_manga_episode_page_inventory(expected_image_count, actual_ocr_page_count):
        raise HTTPException(
            status_code=400,
            detail=build_manga_episode_page_inventory_error_detail(
                expected_image_count,
                actual_ocr_page_count,
            ),
        )

    block_rows = fetch_manga_ocr_block_rows([int(row["id"]) for row in page_rows])
    blocks_by_page_id: dict[int, list[dict]] = defaultdict(list)
    for block_row in block_rows:
        blocks_by_page_id[int(block_row["page_id"])].append(block_row)

    output_dir = get_manga_episode_rendered_dir(manga_id, episode_no, episode_title)
    if os.path.isdir(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    rendered_page_count = 0
    overlay_block_count = 0
    footer_block_count = 0
    skipped_block_count = 0
    sample_paths: list[str] = []

    try:
        for page_row in page_rows:
            page_no = int(page_row.get("page_no") or 0)
            source_path = resolve_manga_episode_page_image_path(
                manga_id,
                episode_no,
                episode_title,
                page_no,
                stored_path=normalize_db_text(page_row.get("image_path")),
                stored_url=normalize_db_text(page_row.get("image_url")),
            )
            if not source_path:
                raise HTTPException(status_code=404, detail="최종 이미지 대상 원본 경로를 찾지 못했습니다.")
            composed_image, render_counts = render_translated_manga_page_image(
                source_path,
                blocks_by_page_id.get(int(page_row["id"]), []),
            )
            output_path = os.path.join(output_dir, f"{page_no:03d}.png")
            composed_image.save(output_path, format="PNG")
            rendered_page_count += 1
            overlay_block_count += int(render_counts.get("overlay_block_count") or 0)
            footer_block_count += int(render_counts.get("footer_block_count") or 0)
            skipped_block_count += int(render_counts.get("skipped_block_count") or 0)
            if len(sample_paths) < 3:
                sample_paths.append(make_repo_relative_path(output_path))
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"최종 이미지 저장 실패: {exc}") from exc

    episode = serialize_library_manga_episode(fetch_library_manga_episode_row(manga_id, episode_id))
    return {
        "manga_id": manga_id,
        "episode": episode,
        "rendered_page_count": rendered_page_count,
        "output_dir": make_repo_relative_path(output_dir),
        "sample_paths": sample_paths,
        "overlay_block_count": overlay_block_count,
        "footer_block_count": footer_block_count,
        "skipped_block_count": skipped_block_count,
    }


def fetch_rawkuma_images(viewer_url: str):
    session = create_rawkuma_session()
    html, _response = fetch_rawkuma_html(
        session,
        viewer_url,
        referer=get_site_root_referer(viewer_url),
        timeout=20,
        expected_selectors=[
            "#readerarea img",
            ".reading-content img",
            ".ts-main-image",
            'section[data-image-data=\"1\"] img',
        ],
    )
    soup = BeautifulSoup(html, "html.parser")
    images = []
    # 뷰어 페이지에서 실제 만화 이미지만 긁어옵니다.
    for img in soup.select(
        '#readerarea img, .reading-content img, .ts-main-image, section[data-image-data="1"] img'
    ):
        src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
        if (
            src
            and not src.startswith("data:image")
            and "Rawkuma-Logo" not in src
            and "histats.com" not in src
        ):
            images.append(urljoin(viewer_url, src.strip()))
    return images


def download_manga_image_file(
    image_url: str,
    referer_url: str,
    destination_dir: str,
    order_idx: int,
) -> str:
    response = None
    absolute_image_url = urljoin(referer_url, image_url)
    session = create_rawkuma_session()

    try:
        response = rawkuma_get(
            session,
            absolute_image_url,
            referer=referer_url,
            timeout=30,
            stream=True,
            accept="image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"manga image download failed: {exc}") from exc

    extension = infer_manga_image_extension(
        absolute_image_url,
        response.headers.get("Content-Type"),
    )
    filename = f"{order_idx:03d}{extension}"
    final_path = os.path.join(destination_dir, filename)
    temp_path = f"{final_path}.tmp"

    try:
        with open(temp_path, "wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 64):
                if chunk:
                    file.write(chunk)
        os.replace(temp_path, final_path)
    finally:
        if response is not None:
            response.close()
        if os.path.exists(temp_path):
            os.remove(temp_path)

    return final_path


def reset_library_manga_episode_processing_state(
    episode_row: dict, *, target_status: str = "pending"
) -> None:
    episode_id = int(episode_row["id"])
    manga_id = str(episode_row["manga_id"])
    episode_no = int(episode_row["episode_no"])
    episode_title = episode_row.get("episode_title")

    rendered_dir = get_manga_episode_rendered_dir(manga_id, episode_no, episode_title)
    if os.path.isdir(rendered_dir):
        shutil.rmtree(rendered_dir, ignore_errors=True)

    with get_mariadb_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM manga_ocr_page WHERE episode_id = %s", (episode_id,))
            cur.execute("DELETE FROM manga_image WHERE episode_id = %s", (episode_id,))
            cur.execute(
                "UPDATE manga_episode SET status = %s WHERE id = %s",
                (target_status, episode_id),
            )


def download_library_manga_episode(episode_row: dict) -> dict:
    images = fetch_rawkuma_images(episode_row["episode_url"])
    if not images:
        raise HTTPException(status_code=404, detail="뷰어 페이지에서 이미지를 찾을 수 없습니다.")

    episode_dir = get_manga_episode_storage_dir(
        str(episode_row["manga_id"]),
        int(episode_row["episode_no"]),
        episode_row.get("episode_title"),
    )
    if os.path.isdir(episode_dir):
        shutil.rmtree(episode_dir)
    os.makedirs(episode_dir, exist_ok=True)

    stored_images: list[dict[str, str]] = []
    try:
        for idx, img_url in enumerate(images, start=1):
            image_path = download_manga_image_file(
                img_url,
                episode_row["episode_url"],
                episode_dir,
                idx,
            )
            stored_images.append(
                {
                    "image_url": img_url,
                    "image_path": make_repo_relative_path(image_path),
                }
            )
    except Exception:
        shutil.rmtree(episode_dir, ignore_errors=True)
        raise

    reset_library_manga_episode_processing_state(episode_row)

    with get_mariadb_connection() as conn:
        with conn.cursor() as cur:
            for idx, image_info in enumerate(stored_images, start=1):
                cur.execute(
                    """
                    INSERT INTO manga_image (episode_id, image_url, image_path, order_idx)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        int(episode_row["id"]),
                        image_info["image_url"],
                        image_info["image_path"],
                        idx,
                    ),
                )
            cur.execute(
                "UPDATE manga_episode SET status = 'downloaded' WHERE id = %s",
                (int(episode_row["id"]),),
            )

    return {
        "episode_id": int(episode_row["id"]),
        "episode_no": int(episode_row["episode_no"]),
        "episode_title": episode_row.get("episode_title") or "",
        "image_count": len(stored_images),
    }


def download_library_manga_episode_by_id(manga_id: str, episode_id: int) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    if (episode_row.get("status") or "") == "skipped":
        raise HTTPException(
            status_code=400,
            detail="스킵된 회차입니다. 스킵 해제 후 다운로드해주세요.",
        )

    try:
        episode = download_library_manga_episode(episode_row)
    except HTTPException:
        raise
    except OSError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except pymysql.MySQLError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "manga": fetch_library_manga_by_id(manga_id),
        "episode": episode,
    }


def set_library_manga_episode_skip_state(
    manga_id: str,
    episode_id: int,
    *,
    skipped: bool,
) -> dict:
    fetch_library_manga_by_id(manga_id)
    episode_row = fetch_library_manga_episode_row(manga_id, episode_id)
    current_status = (episode_row.get("status") or "").strip().lower()

    if skipped:
        if current_status != "skipped":
            reset_library_manga_episode_processing_state(
                episode_row,
                target_status="skipped",
            )
    else:
        if current_status == "skipped":
            with get_mariadb_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE manga_episode SET status = 'pending' WHERE id = %s",
                        (int(episode_row["id"]),),
                    )

    updated_episode = serialize_library_manga_episode(
        fetch_library_manga_episode_row(manga_id, episode_id)
    )
    return {
        "manga": fetch_library_manga_by_id(manga_id),
        "episode": updated_episode,
        "skipped": bool(skipped),
    }


def download_library_manga_episode_batch(
    manga_id: str, req: MangaBatchDownloadRequest
) -> dict:
    manga = fetch_library_manga_by_id(manga_id)
    pending_count = int(manga.get("pending_episodes") or 0)
    if pending_count <= 0:
        raise HTTPException(status_code=404, detail="다운로드할 다음 에피소드가 없습니다.")

    requested_episode_count = req.episode_count
    normalized_episode_count = (
        min(max(int(requested_episode_count), 1), pending_count)
        if requested_episode_count is not None
        else pending_count
    )
    pending_rows = fetch_pending_manga_episode_rows(manga_id, normalized_episode_count)
    if not pending_rows:
        raise HTTPException(status_code=404, detail="다운로드할 다음 에피소드가 없습니다.")

    downloaded_episodes: list[dict] = []
    stopped_reason: str | None = None

    for episode in pending_rows:
        try:
            downloaded_episodes.append(download_library_manga_episode(episode))
        except HTTPException as exc:
            stopped_reason = str(exc.detail)
            break
        except OSError as exc:
            stopped_reason = str(exc)
            break
        except pymysql.MySQLError as exc:
            stopped_reason = str(exc)
            break

    if not downloaded_episodes and stopped_reason:
        raise HTTPException(status_code=502, detail=stopped_reason)

    return {
        "manga": fetch_library_manga_by_id(manga_id),
        "episodes": downloaded_episodes,
        "requested_episode_count": normalized_episode_count,
        "downloaded_episode_count": len(downloaded_episodes),
        "stopped_reason": stopped_reason,
    }


@app.get("/api/library/mangas/{manga_id}/episodes", response_model=MangaLibraryEpisodeListResponse)
def list_library_manga_episodes(manga_id: str):
    fetch_library_manga_by_id(manga_id)
    return {
        "items": [
            serialize_library_manga_episode(row)
            for row in fetch_library_manga_episode_rows(manga_id)
        ]
    }


@app.get(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr",
    response_model=MangaEpisodeOcrResponse,
)
def get_manga_episode_ocr(manga_id: str, episode_id: int):
    return get_library_manga_episode_ocr(manga_id, episode_id)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/prepare",
    response_model=MangaEpisodeOcrPrepareResponse,
)
def prepare_manga_episode_ocr(manga_id: str, episode_id: int):
    return run_library_manga_episode_ocr_in_lane("prepare", manga_id, episode_id, lane=1)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/prepare/{lane}",
    response_model=MangaEpisodeOcrPrepareResponse,
)
def prepare_manga_episode_ocr_in_lane(manga_id: str, episode_id: int, lane: int):
    return run_library_manga_episode_ocr_in_lane("prepare", manga_id, episode_id, lane=lane)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/run",
    response_model=MangaEpisodeOcrRunResponse,
)
def run_manga_episode_ocr(manga_id: str, episode_id: int):
    return run_library_manga_episode_ocr_in_lane("run", manga_id, episode_id, lane=1)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/run/{lane}",
    response_model=MangaEpisodeOcrRunResponse,
)
def run_manga_episode_ocr_in_lane(manga_id: str, episode_id: int, lane: int):
    return run_library_manga_episode_ocr_in_lane("run", manga_id, episode_id, lane=lane)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/translate",
    response_model=MangaEpisodeOcrTranslateResponse,
)
def translate_manga_episode_ocr(manga_id: str, episode_id: int):
    return translate_library_manga_episode_ocr(manga_id, episode_id)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/translate/free-llm",
    response_model=MangaEpisodeOcrTranslateResponse,
)
def translate_manga_episode_ocr_with_free_llm(manga_id: str, episode_id: int):
    return translate_library_manga_episode_ocr_with_free_llm(manga_id, episode_id)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/translate/deepseek-web",
    response_model=MangaEpisodeOcrTranslateResponse,
)
def translate_manga_episode_ocr_with_deepseek_web(manga_id: str, episode_id: int):
    return translate_library_manga_episode_ocr_with_deepseek_web(manga_id, episode_id, lane=1)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/translate/deepseek-web/{lane}",
    response_model=MangaEpisodeOcrTranslateResponse,
)
def translate_manga_episode_ocr_with_deepseek_web_in_lane(
    manga_id: str,
    episode_id: int,
    lane: int,
):
    return translate_library_manga_episode_ocr_with_deepseek_web(manga_id, episode_id, lane=lane)


@app.get(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/ocr/translate-status",
    response_model=MangaEpisodeOcrTranslateStatusResponse,
)
def get_manga_episode_ocr_translation_status(manga_id: str, episode_id: int):
    return get_library_manga_episode_ocr_translation_status(manga_id, episode_id)


@app.get(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/viewer",
    response_model=MangaEpisodeViewerResponse,
)
def get_manga_episode_viewer(manga_id: str, episode_id: int, mode: str | None = None):
    return get_library_manga_episode_viewer(manga_id, episode_id, mode=mode)


@app.get("/api/library/mangas/{manga_id}/episodes/{episode_id}/viewer/pages/{page_no}")
def get_manga_episode_viewer_page(
    manga_id: str,
    episode_id: int,
    page_no: int,
    mode: str | None = None,
):
    return get_library_manga_episode_viewer_page_file(
        manga_id,
        episode_id,
        page_no,
        mode=mode,
    )


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/render-translated",
    response_model=MangaEpisodeRenderResponse,
)
def render_manga_episode_translated(manga_id: str, episode_id: int):
    return render_library_manga_episode_translated_images(manga_id, episode_id)


@app.post(
    "/api/library/mangas/{manga_id}/sync-storage",
    response_model=MangaLibraryStorageSyncResponse,
)
def sync_manga_storage(manga_id: str):
    return sync_library_manga_storage(manga_id)


@app.get(
    "/api/library/mangas/{manga_id}/health-check",
    response_model=MangaLibraryHealthCheckResponse,
)
def get_manga_health_check(manga_id: str):
    return get_library_manga_health_check(manga_id)


@app.post(
    "/api/library/mangas/{manga_id}/sync-macmini",
    response_model=MangaLibraryMacMiniSyncResponse,
)
def sync_manga_macmini(manga_id: str):
    return sync_library_manga_to_macmini(manga_id)


@app.post("/api/library/mangas/{manga_id}/download-next", response_model=MangaEpisodeDownloadResponse)
def download_manga_next_episode(manga_id: str):
    response = download_library_manga_episode_batch(
        manga_id, MangaBatchDownloadRequest(episode_count=1)
    )
    episode = response["episodes"][0] if response["episodes"] else None
    if not episode:
        raise HTTPException(status_code=404, detail="다운로드할 다음 에피소드가 없습니다.")

    return {
        "manga": response["manga"],
        "episode": episode,
    }


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/download",
    response_model=MangaEpisodeDownloadResponse,
)
def download_manga_episode_by_id(manga_id: str, episode_id: int):
    return download_library_manga_episode_by_id(manga_id, episode_id)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/skip",
    response_model=MangaEpisodeSkipResponse,
)
def skip_manga_episode(manga_id: str, episode_id: int):
    return set_library_manga_episode_skip_state(manga_id, episode_id, skipped=True)


@app.post(
    "/api/library/mangas/{manga_id}/episodes/{episode_id}/unskip",
    response_model=MangaEpisodeSkipResponse,
)
def unskip_manga_episode(manga_id: str, episode_id: int):
    return set_library_manga_episode_skip_state(manga_id, episode_id, skipped=False)


@app.post("/api/library/mangas/{manga_id}/download-batch", response_model=MangaBatchDownloadResponse)
def download_manga_episode_batch(manga_id: str, req: MangaBatchDownloadRequest):
    return download_library_manga_episode_batch(manga_id, req)
