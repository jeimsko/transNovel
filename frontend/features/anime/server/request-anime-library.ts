import type { AnimeLibraryEntry, AnimeLibraryListResponse } from "../types";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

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
  const response = await fetch(`${BACKEND_BASE_URL}/api/anime-list`, {
    cache: "no-store",
  });
  const data = (await response.json()) as
    | AnimeLibraryListResponse
    | AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 리스트를 불러오지 못했습니다.");
  }

  return readAnimeListItems(data);
}

export async function fetchAnimeLibraryEntry(animeId: number): Promise<AnimeLibraryEntry> {
  const response = await fetch(`${BACKEND_BASE_URL}/api/anime-list/${encodeURIComponent(String(animeId))}`, {
    cache: "no-store",
  });
  const data = (await response.json()) as AnimeLibraryEntry & AnimeLibraryErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "애니메이션 항목을 불러오지 못했습니다.");
  }

  return data;
}
