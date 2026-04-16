import type {
  NarouSearchErrorResponse,
  NarouSearchRequest,
  NarouSearchResponse,
} from "../types";

const NAROU_SEARCH_ENDPOINT = "/api/search/narou";

export async function requestNarouSearch(
  payload: NarouSearchRequest
): Promise<NarouSearchResponse> {
  const response = await fetch(NAROU_SEARCH_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as NarouSearchResponse &
    NarouSearchErrorResponse;
  if (!response.ok) {
    throw new Error(data.detail || "소설가가 되자 검색 요청이 실패했습니다.");
  }

  return data;
}
