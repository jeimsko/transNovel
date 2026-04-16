import type {
  DeleteLibraryMangaResponse,
  DownloadLibraryMangaBatchResponse,
  DownloadNextLibraryMangaResponse,
  MangaOcrBatchJobListResponse,
  MangaOcrBatchJobStartRequest,
  MangaOcrBatchJobStatus,
  MangaOcrBatchJobStopRequest,
  LibraryMangaHealthCheck,
  LibraryMangaEpisodeOcrTranslationStatus,
  LibraryMangaTitleUpdateRequest,
  LibraryMangaUpsertRequest,
  PrepareLibraryMangaEpisodeOcrResponse,
  RenderLibraryMangaEpisodeResponse,
  RefreshLibraryMangaResponse,
  RunLibraryMangaEpisodeOcrResponse,
  SavedMangaEntry,
  SavedMangaEpisode,
  SavedMangaEpisodeOcrDetail,
  SavedMangaEpisodeViewer,
  SyncLibraryMangaMacMiniResponse,
  MacMiniSyncStatusResponse,
  SyncLibraryMangaStorageResponse,
  TranslateLibraryMangaEpisodeOcrResponse,
  MangaEpisodeSkipResponse,
} from "../types";

const LIBRARY_MANGAS_ENDPOINT = "/api/library/mangas";
const OCR_BACKEND_BASE_URL =
  process.env.NEXT_PUBLIC_BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

type LibraryMangaErrorResponse = {
  detail?: string;
};

function readErrorDetail(data: unknown) {
  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "detail" in data &&
    typeof data.detail === "string"
  ) {
    return data.detail;
  }

  return null;
}

export async function fetchLibraryMangas(): Promise<SavedMangaEntry[]> {
  const response = await fetch(LIBRARY_MANGAS_ENDPOINT, {
    cache: "no-store",
  });
  const data = (await response.json()) as
    | { items: SavedMangaEntry[] }
    | LibraryMangaErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 리스트 조회에 실패했습니다.");
  }

  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "items" in data &&
    Array.isArray(data.items)
  ) {
    return data.items as SavedMangaEntry[];
  }

  return [];
}

export async function saveLibraryManga(
  payload: LibraryMangaUpsertRequest
): Promise<SavedMangaEntry> {
  const response = await fetch(LIBRARY_MANGAS_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as SavedMangaEntry & LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 저장에 실패했습니다.");
  }

  return data;
}

export async function deleteLibraryManga(
  mangaId: string
): Promise<DeleteLibraryMangaResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}`,
    {
      method: "DELETE",
    }
  );

  const data = (await response.json()) as DeleteLibraryMangaResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 삭제에 실패했습니다.");
  }

  return data;
}

export async function updateLibraryMangaTitle(
  mangaId: string,
  payload: LibraryMangaTitleUpdateRequest
): Promise<SavedMangaEntry> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}`,
    {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  );

  const data = (await response.json()) as SavedMangaEntry & LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 제목 수정에 실패했습니다.");
  }

  return data;
}

export async function refreshLibraryMangaEpisodes(
  mangaId: string
): Promise<RefreshLibraryMangaResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/refresh-episodes`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as RefreshLibraryMangaResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 회차 목록 업데이트에 실패했습니다.");
  }

  return data;
}

export async function syncLibraryMangaStorage(
  mangaId: string
): Promise<SyncLibraryMangaStorageResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/sync-storage`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as SyncLibraryMangaStorageResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 로컬 DB 싱크에 실패했습니다.");
  }

  return data;
}

export async function syncLibraryMangaMacMini(
  mangaId: string
): Promise<SyncLibraryMangaMacMiniResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/sync-macmini`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as SyncLibraryMangaMacMiniResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 맥미니 싱크에 실패했습니다.");
  }

  return data;
}

export async function fetchLibraryMangaMacMiniSyncStatus(
  mangaId: string
): Promise<MacMiniSyncStatusResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/sync-macmini/status`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as MacMiniSyncStatusResponse & LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "맥미니 싱크 상태를 불러오지 못했습니다.");
  }

  return data;
}

export async function fetchLibraryMangaHealthCheck(
  mangaId: string
): Promise<LibraryMangaHealthCheck> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/health-check`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as LibraryMangaHealthCheck &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 HELP 점검에 실패했습니다.");
  }

  return data;
}

export async function downloadNextLibraryMangaEpisode(
  mangaId: string
): Promise<DownloadNextLibraryMangaResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/download-next`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as DownloadNextLibraryMangaResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "다음 만화 회차 다운로드에 실패했습니다.");
  }

  return data;
}

export async function downloadLibraryMangaEpisodeById(
  mangaId: string,
  episodeId: number
): Promise<DownloadNextLibraryMangaResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/episodes/${episodeId}/download`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as DownloadNextLibraryMangaResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 회차 다운로드에 실패했습니다.");
  }

  return data;
}

export async function skipLibraryMangaEpisodeById(
  mangaId: string,
  episodeId: number
): Promise<MangaEpisodeSkipResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/episodes/${episodeId}/skip`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as MangaEpisodeSkipResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 회차 스킵에 실패했습니다.");
  }

  return data;
}

export async function unskipLibraryMangaEpisodeById(
  mangaId: string,
  episodeId: number
): Promise<MangaEpisodeSkipResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/episodes/${episodeId}/unskip`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as MangaEpisodeSkipResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 회차 스킵 해제에 실패했습니다.");
  }

  return data;
}

export async function downloadLibraryMangaBatch(
  mangaId: string,
  episodeCount?: number | null
): Promise<DownloadLibraryMangaBatchResponse> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/download-batch`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        episode_count: episodeCount ?? null,
      }),
    }
  );

  const data = (await response.json()) as DownloadLibraryMangaBatchResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 일괄 다운로드에 실패했습니다.");
  }

  return data;
}

export async function fetchLibraryMangaEpisodes(
  mangaId: string
): Promise<SavedMangaEpisode[]> {
  const response = await fetch(
    `${LIBRARY_MANGAS_ENDPOINT}/${encodeURIComponent(mangaId)}/episodes`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as
    | { items: SavedMangaEpisode[] }
    | LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 회차 목록을 불러오지 못했습니다.");
  }

  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "items" in data &&
    Array.isArray(data.items)
  ) {
    return data.items as SavedMangaEpisode[];
  }

  return [];
}

export async function fetchLibraryMangaOcrJobs(): Promise<MangaOcrBatchJobStatus[]> {
  const response = await fetch(`${OCR_BACKEND_BASE_URL}/api/library/mangas/ocr-jobs`, {
    cache: "no-store",
  });

  const data = (await response.json()) as MangaOcrBatchJobListResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR job 목록을 불러오지 못했습니다.");
  }

  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "items" in data &&
    Array.isArray(data.items)
  ) {
    return data.items as MangaOcrBatchJobStatus[];
  }

  return [];
}

export async function startLibraryMangaOcrJob(
  mangaId: string,
  payload: MangaOcrBatchJobStartRequest
): Promise<MangaOcrBatchJobStatus> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/ocr-jobs/start`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        stage: payload.stage,
        lane: payload.lane ?? 1,
      }),
    }
  );

  const data = (await response.json()) as MangaOcrBatchJobStatus & LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR job 시작에 실패했습니다.");
  }

  return data;
}

export async function stopLibraryMangaOcrJob(
  mangaId: string,
  payload: MangaOcrBatchJobStopRequest
): Promise<MangaOcrBatchJobStatus> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/ocr-jobs/stop`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        stage: payload.stage,
        lane: payload.lane ?? null,
      }),
    }
  );

  const data = (await response.json()) as MangaOcrBatchJobStatus & LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR job 중지에 실패했습니다.");
  }

  return data;
}

export async function prepareLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number,
  lane = 1
): Promise<PrepareLibraryMangaEpisodeOcrResponse> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/prepare/${lane}`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as PrepareLibraryMangaEpisodeOcrResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 준비에 실패했습니다.");
  }

  return data;
}

export async function fetchLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number
): Promise<SavedMangaEpisodeOcrDetail> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as SavedMangaEpisodeOcrDetail &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 데이터를 불러오지 못했습니다.");
  }

  return data;
}

export async function fetchLibraryMangaEpisodeViewer(
  mangaId: string,
  episodeId: number,
  mode?: string | null
): Promise<SavedMangaEpisodeViewer> {
  const searchParams = new URLSearchParams();
  if (mode) {
    searchParams.set("mode", mode);
  }

  const queryString = searchParams.toString();
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/viewer${
      queryString ? `?${queryString}` : ""
    }`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as SavedMangaEpisodeViewer &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 뷰어 데이터를 불러오지 못했습니다.");
  }

  return data;
}

export async function runLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number,
  lane = 1
): Promise<RunLibraryMangaEpisodeOcrResponse> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/run/${lane}`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as RunLibraryMangaEpisodeOcrResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 실행에 실패했습니다.");
  }

  return data;
}

export async function translateLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number
): Promise<TranslateLibraryMangaEpisodeOcrResponse> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/translate`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as TranslateLibraryMangaEpisodeOcrResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 번역에 실패했습니다.");
  }

  return data;
}

export async function translateLibraryMangaEpisodeOcrWithFreeLlm(
  mangaId: string,
  episodeId: number
): Promise<TranslateLibraryMangaEpisodeOcrResponse> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/translate/free-llm`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as TranslateLibraryMangaEpisodeOcrResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 무료 LLM 번역에 실패했습니다.");
  }

  return data;
}

export async function translateLibraryMangaEpisodeOcrWithDeepSeekWebLane(
  mangaId: string,
  episodeId: number,
  lane = 1
): Promise<TranslateLibraryMangaEpisodeOcrResponse> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/translate/deepseek-web/${lane}`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as TranslateLibraryMangaEpisodeOcrResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 딥시크 웹 번역에 실패했습니다.");
  }

  return data;
}

export async function translateLibraryMangaEpisodeOcrWithDeepSeekWeb(
  mangaId: string,
  episodeId: number
): Promise<TranslateLibraryMangaEpisodeOcrResponse> {
  return translateLibraryMangaEpisodeOcrWithDeepSeekWebLane(mangaId, episodeId, 1);
}

export async function translateLibraryMangaEpisodeOcrWithDeepSeekWeb2(
  mangaId: string,
  episodeId: number
): Promise<TranslateLibraryMangaEpisodeOcrResponse> {
  return translateLibraryMangaEpisodeOcrWithDeepSeekWebLane(mangaId, episodeId, 2);
}

export async function fetchLibraryMangaEpisodeOcrTranslationStatus(
  mangaId: string,
  episodeId: number
): Promise<LibraryMangaEpisodeOcrTranslationStatus> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/translate-status`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as LibraryMangaEpisodeOcrTranslationStatus &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 OCR 번역 상태를 불러오지 못했습니다.");
  }

  return data;
}

export async function renderLibraryMangaEpisodeTranslated(
  mangaId: string,
  episodeId: number
): Promise<RenderLibraryMangaEpisodeResponse> {
  const response = await fetch(
    `${OCR_BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/render-translated`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as RenderLibraryMangaEpisodeResponse &
    LibraryMangaErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "만화 최종 이미지 생성에 실패했습니다.");
  }

  return data;
}
