# TransNovel 개발/빌드 운영 가이드

이 문서는 이 저장소의 실행/빌드 절차를 고정하기 위한 기준 문서입니다.

## 1) 핵심 규칙 (반드시 준수)

- 프론트엔드는 전역 `node`/`npm`이 아니라 `frontend/npmw` 래퍼를 사용한다.
- 루트에서 프론트 빌드는 `./build-frontend.sh`만 사용한다.
- 전체 실행은 `./run-all.sh`, 전체 종료는 `./stop-all.sh`, 재시작은 `./restart-all.sh`를 사용한다.
서비스 포트:
- Frontend: `127.0.0.1:3000`
- Backend: `127.0.0.1:8000`
- MariaDB: `127.0.0.1:3307`

## 2) 빠른 시작

저장소 루트에서 실행:

```bash
./run-all.sh
```

정상 기동 시:

- Frontend: http://127.0.0.1:3000
- Backend: http://127.0.0.1:8000
- MariaDB: `127.0.0.1:3307`

종료:

```bash
./stop-all.sh
```

재시작:

```bash
./restart-all.sh
```

## 3) 빌드 명령 (공식)

### 프론트 빌드

```bash
./build-frontend.sh
```

내부적으로 아래와 동일:

```bash
cd frontend
./npmw run build
```

중요:

- `build`는 컴파일 검증만 한다. 이미 떠 있는 화면은 자동으로 바뀌지 않는다.
- 변경 사항을 화면에서 보려면 `./run-frontend.sh` 또는 `./run-all.sh`로 실행 중인 프론트를 다시 띄우고 브라우저를 새로고침해야 한다.
- 백엔드 관련 변경은 `./run-backend.sh` 또는 `./run-all.sh`를 다시 실행해야 반영된다.

### 백엔드 문법 체크

```bash
python3 -m py_compile main.py
```

## 4) 서비스별 개별 실행

### DB만 실행

```bash
./run-db.sh
```

### 백엔드만 실행

```bash
./run-backend.sh
```

참고:

- `.venv` 활성화 후 `uvicorn main:app --host 127.0.0.1 --port 8000`으로 실행된다.
- `TRANSNOVEL_BACKEND_RELOAD=1`이면 `--reload` 모드로 실행된다.

### 프론트만 실행

```bash
./run-frontend.sh
```

내부적으로:

- `cd frontend`
- `./npmw run dev -- --hostname 127.0.0.1 --port 3000`

## 5) 로그와 PID 위치

- 로그 디렉터리: `.local/devlogs`
- PID 디렉터리: `.local/pids`
주요 로그 파일:
- 프론트: `.local/devlogs/frontend.log`
- 백엔드: `.local/devlogs/backend.log`
- DB: `.local/devlogs/mariadb.log`

## 6) 트러블슈팅

### `node` / `npm` 명령이 없다고 나오는 경우

- 정상이다. 이 프로젝트는 전역 Node를 전제하지 않는다.
- 반드시 `frontend/npmw` 또는 루트 스크립트를 사용한다.

### Playwright가 필요한 경우

- `.venv`에 Python 패키지를 설치한다.

```bash
./.venv/bin/pip install playwright
./.venv/bin/python -m playwright install chromium
```

- 애니메이션 URL 스크래핑처럼 동적 페이지를 읽을 때는 Chromium 바이너리까지 같이 필요하다.

### `next/font/google` 다운로드 오류로 빌드 실패하는 경우

- 네트워크 제한 환경에서 발생한다.
- 본 저장소는 현재 `next/font/google` 의존을 제거했고, `frontend/app/layout.tsx` + `frontend/app/globals.css`의 로컬/시스템 폰트 fallback을 사용한다.
- 새 코드에서 `next/font/google`를 다시 추가하지 않는다.

### Turbopack `Operation not permitted (os error 1)` 오류

- 제한된 샌드박스 환경에서 프로세스/포트 바인딩 제약 때문에 발생할 수 있다.
- 가능하면 로컬 터미널(권한 제한 없는 환경)에서 동일 명령으로 재시도한다.

### 포트 충돌

- `run-*.sh`는 이미 포트가 떠 있으면 중복 기동하지 않는다.
- 프로세스 정리가 필요하면 `./stop-all.sh` 후 재실행한다.

## 7) 프론트 빌드 확인 기준

프론트 빌드 성공 기준:

- `./build-frontend.sh` 실행 시 `Compiled successfully`가 출력된다.
- Route 목록 출력 후 종료 코드 0이어야 한다.

검증 완료 기록:

- 2026-04-14 기준 `./build-frontend.sh` 빌드 성공 확인.

## 8) 스크립트 인덱스

- 전체 시작: `run-all.sh`
- 전체 종료: `stop-all.sh`
- 전체 재시작: `restart-all.sh`
- 프론트 시작: `run-frontend.sh`
- 백엔드 시작: `run-backend.sh`
- DB 시작: `run-db.sh`
- 프론트 빌드: `build-frontend.sh`
- 로컬 MariaDB 시작: `run-local-mariadb.sh`
- 로컬 MariaDB 종료: `stop-local-mariadb.sh`

## 9) 애니메이션 데이터 동기화

- `anime_library` / `anime_library_episode`는 DB 업서트 방식으로 동기화한다.
- `thumbnail`은 DB에 원본 URL을 저장하고, 서버는 `/api/anime-thumbnails/{anime_id}`로 캐시 파일을 서빙한다.
- 애니메이션 썸네일 캐시 파일은 `storage/anime_thumbnails`에 저장되며, 맥미니 스토리지 동기화에 포함된다.
- 그래서 이 기능은 “새 항목 추가 + 기존 항목 갱신”의 의미로는 업서트가 맞고, 전체 운영 관점에서는 동기화라고 부르는 게 맞다.
- 애니메이션 리스트의 `맥미니 업서트` 버튼은 `/api/anime-list/{anime_id}/sync-macmini`를 호출하고, 내부적으로 `sync-macmini-db.sh --anime-id`로 맥미니 DB에 반영한다.
