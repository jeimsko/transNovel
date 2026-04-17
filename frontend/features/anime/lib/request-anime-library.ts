import type {
  AddAnimeLibraryRequest,
  AnimeLibraryDeleteResponse,
  AnimeLibraryEntry,
  AnimeLibraryEntryResponse,
  AnimeLibraryListResponse,
  AnimeLibraryMacMiniSyncResponse,
} from "../types";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";
const ANIME_LIST_ENDPOINT = "/api/anime-list";
const ADD_ANIME_ENDPOINT = "/api/add-anime";

type AnimeLibraryErrorResponse = {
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

function readAnimeListItems(data: unknown): AnimeLibraryEntry[] {
  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "items" in data &&
    Array.isArray(data.items)
  ) {
    return data.items as AnimeLibraryEntry[];
  }

  return [];
}

export async function fetchAnimeLibraryList(): Promise<AnimeLibraryEntry[]> {
  const response = await fetch(ANIME_LIST_ENDPOINT, {
    cache: "no-store",
  });
  const data = (await response.json()) as
    | AnimeLibraryListResponse
    | AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 리스트 조회에 실패했습니다.");
  }

  return readAnimeListItems(data);
}

export async function fetchAnimeLibraryEntry(animeId: number): Promise<AnimeLibraryEntry> {
  const response = await fetch(
    `${ANIME_LIST_ENDPOINT}/${encodeURIComponent(String(animeId))}`,
    {
      cache: "no-store",
    }
  );
  const data = (await response.json()) as AnimeLibraryEntry & AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 항목 조회에 실패했습니다.");
  }

  return data;
}

export async function addAnimeLibraryEntry(
  payload: AddAnimeLibraryRequest
): Promise<AnimeLibraryEntryResponse> {
  const response = await fetch(ADD_ANIME_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as AnimeLibraryEntryResponse & AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 저장에 실패했습니다.");
  }

  return data;
}

export async function deleteAnimeLibraryEntry(
  animeId: number
): Promise<AnimeLibraryDeleteResponse> {
  const response = await fetch(
    `${ANIME_LIST_ENDPOINT}/${encodeURIComponent(String(animeId))}`,
    {
      method: "DELETE",
    }
  );
  const data = (await response.json()) as
    | AnimeLibraryDeleteResponse
    | AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 삭제에 실패했습니다.");
  }

  if (
    !data ||
    typeof data !== "object" ||
    Array.isArray(data) ||
    !("id" in data) ||
    !("deleted" in data)
  ) {
    return { id: animeId, deleted: true };
  }

  return data as AnimeLibraryDeleteResponse;
}

export async function refreshAnimeLibraryEntry(
  animeId: number
): Promise<AnimeLibraryEntryResponse> {
  const response = await fetch(
    `${BACKEND_BASE_URL}/api/anime-list/${encodeURIComponent(String(animeId))}/refresh`,
    {
      method: "POST",
    }
  );
  const data = (await response.json()) as AnimeLibraryEntryResponse & AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 업데이트에 실패했습니다.");
  }

  return data;
}

export async function syncAnimeLibraryMacMini(
  animeId: number
): Promise<AnimeLibraryMacMiniSyncResponse> {
  const response = await fetch(
    `${BACKEND_BASE_URL}/api/anime-list/${encodeURIComponent(String(animeId))}/sync-macmini`,
    {
      method: "POST",
    }
  );
  const data = (await response.json()) as
    | AnimeLibraryMacMiniSyncResponse
    | AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 맥미니 업서트에 실패했습니다.");
  }

  return data as AnimeLibraryMacMiniSyncResponse;
}
