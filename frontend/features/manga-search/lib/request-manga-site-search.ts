import type {
  MangaSiteSearchErrorResponse,
  MangaSiteSearchRequest,
  MangaSiteSearchResponse,
} from "../types";

const MANGA_SITE_SEARCH_ENDPOINT = "/api/search/manga-site";

export async function requestMangaSiteSearch(
  payload: MangaSiteSearchRequest
): Promise<MangaSiteSearchResponse> {
  const response = await fetch(MANGA_SITE_SEARCH_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as MangaSiteSearchResponse &
    MangaSiteSearchErrorResponse;

  if (!response.ok) {
    throw new Error(data.detail || "만화 사이트 검색 요청이 실패했습니다.");
  }

  return data;
}
