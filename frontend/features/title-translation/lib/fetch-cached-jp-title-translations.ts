import type { CachedJpTitleTranslationResponse } from "../types";

type ErrorResponse = {
  detail?: string;
};

function isCachedJpTitleTranslationResponse(
  data: CachedJpTitleTranslationResponse | ErrorResponse
): data is CachedJpTitleTranslationResponse {
  return "items" in data && Array.isArray(data.items);
}

export async function fetchCachedJpTitleTranslations(
  titles: string[]
): Promise<CachedJpTitleTranslationResponse> {
  const cleanedTitles = Array.from(
    new Set(titles.map((title) => title.trim()).filter(Boolean))
  );
  if (!cleanedTitles.length) {
    return { items: [] };
  }

  const response = await fetch("/api/translate/jp-titles/cache", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ titles: cleanedTitles }),
    cache: "no-store",
  });

  const data = (await response.json()) as CachedJpTitleTranslationResponse | ErrorResponse;

  if (!response.ok) {
    throw new Error(
      data && typeof data === "object" && "detail" in data && typeof data.detail === "string"
        ? data.detail
        : "제목 번역 캐시를 불러오지 못했습니다."
    );
  }

  if (!isCachedJpTitleTranslationResponse(data)) {
    throw new Error("제목 번역 캐시 응답 형식이 올바르지 않습니다.");
  }

  return data;
}
