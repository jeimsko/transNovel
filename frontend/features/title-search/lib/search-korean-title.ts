import type {
  TitleSearchErrorResponse,
  TitleSearchPayload,
  TitleSearchResponse,
} from "../types";

const SEARCH_ENDPOINT = "/api/search/ko-raw";

export async function searchKoreanTitle(
  payload: TitleSearchPayload
): Promise<TitleSearchResponse> {
  const response = await fetch(SEARCH_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as TitleSearchResponse & TitleSearchErrorResponse;
  if (!response.ok) {
    throw new Error(data.detail || "검색 요청이 실패했습니다.");
  }

  return data;
}
