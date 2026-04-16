import type {
  DownloadNextEpisodeResponse,
  LibraryNovelUpsertRequest,
  RawBatchDownloadResponse,
  RefreshLibraryNovelInfoResponse,
  SavedNovelDetail,
  SavedNovelEpisode,
  SavedNovelEntry,
  TranslateBatchResponse,
  TranslationJobStartRequest,
  TranslationJobStatus,
  TranslateNextEpisodeResponse,
} from "../types";

const LIBRARY_NOVELS_ENDPOINT = "/api/library/novels";

type LibraryNovelListResponse = {
  items: SavedNovelEntry[];
};

type LibraryNovelErrorResponse = {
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

function readLibraryNovelItems(data: unknown): SavedNovelEntry[] {
  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "items" in data &&
    Array.isArray(data.items)
  ) {
    return data.items as SavedNovelEntry[];
  }

  return [];
}

export async function fetchLibraryNovels(): Promise<SavedNovelEntry[]> {
  const response = await fetch(LIBRARY_NOVELS_ENDPOINT, {
    cache: "no-store",
  });
  const data = (await response.json()) as
    | LibraryNovelListResponse
    | LibraryNovelErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "소설 리스트 조회에 실패했습니다.");
  }

  return readLibraryNovelItems(data);
}

export async function saveLibraryNovel(
  payload: LibraryNovelUpsertRequest
): Promise<SavedNovelEntry> {
  const response = await fetch(LIBRARY_NOVELS_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as SavedNovelEntry & LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "소설 저장에 실패했습니다.");
  }

  return data;
}

export async function downloadNextLibraryNovelEpisode(
  ncode: string
): Promise<DownloadNextEpisodeResponse> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/download-next`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as DownloadNextEpisodeResponse &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "다음 회차 다운로드에 실패했습니다.");
  }

  return data;
}

export async function downloadLibraryNovelRawBatch(
  ncode: string,
  episodeCount: number
): Promise<RawBatchDownloadResponse> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/download-batch-raw`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        episode_count: episodeCount,
      }),
    }
  );

  const data = (await response.json()) as RawBatchDownloadResponse &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "원문 일괄 다운로드에 실패했습니다.");
  }

  return data;
}

export async function translateNextLibraryNovelEpisode(
  ncode: string
): Promise<TranslateNextEpisodeResponse> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/translate-next`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as TranslateNextEpisodeResponse &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "다음 회차 번역에 실패했습니다.");
  }

  return data;
}

export async function translateLibraryNovelBatch(
  ncode: string,
  episodeCount: number
): Promise<TranslateBatchResponse> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/translate-batch`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        episode_count: episodeCount,
      }),
    }
  );

  const data = (await response.json()) as TranslateBatchResponse &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "일괄 번역에 실패했습니다.");
  }

  return data;
}

export async function refreshLibraryNovelInfo(
  ncode: string
): Promise<RefreshLibraryNovelInfoResponse> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/refresh-info`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as RefreshLibraryNovelInfoResponse &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "소설 정보 업데이트에 실패했습니다.");
  }

  return data;
}

export async function startLibraryNovelTranslationJob(
  ncode: string,
  payload: TranslationJobStartRequest = {}
): Promise<TranslationJobStatus> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/translate-job/start`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  );

  const data = (await response.json()) as TranslationJobStatus &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "자동 번역 시작에 실패했습니다.");
  }

  return data;
}

export async function stopLibraryNovelTranslationJob(
  ncode: string
): Promise<TranslationJobStatus> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/translate-job/stop`,
    {
      method: "POST",
    }
  );

  const data = (await response.json()) as TranslationJobStatus &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "자동 번역 중지에 실패했습니다.");
  }

  return data;
}

export async function fetchLibraryNovel(
  ncode: string
): Promise<SavedNovelDetail> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as SavedNovelDetail &
    LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "소설 정보를 불러오지 못했습니다.");
  }

  return data;
}

export async function fetchLibraryNovelEpisodes(
  ncode: string
): Promise<SavedNovelEpisode[]> {
  const response = await fetch(
    `${LIBRARY_NOVELS_ENDPOINT}/${encodeURIComponent(ncode)}/episodes`,
    {
      cache: "no-store",
    }
  );

  const data = (await response.json()) as
    | { items: SavedNovelEpisode[] }
    | LibraryNovelErrorResponse;
  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "회차 목록을 불러오지 못했습니다.");
  }

  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "items" in data &&
    Array.isArray(data.items)
  ) {
    return data.items as SavedNovelEpisode[];
  }

  return [];
}
