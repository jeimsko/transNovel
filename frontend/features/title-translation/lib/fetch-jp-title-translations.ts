import type { JpTitleTranslationResponse } from "../types";

type ErrorResponse = {
  detail?: string;
};

function isJpTitleTranslationResponse(
  data: JpTitleTranslationResponse | ErrorResponse
): data is JpTitleTranslationResponse {
  return "items" in data && Array.isArray(data.items);
}

export async function fetchJpTitleTranslations(
  titles: string[]
): Promise<Map<string, string | null>> {
  const cleanedTitles = Array.from(
    new Set(titles.map((title) => title.trim()).filter(Boolean))
  );
  if (!cleanedTitles.length) {
    return new Map();
  }

  const response = await fetch("/api/translate/jp-titles", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ titles: cleanedTitles }),
    cache: "no-store",
  });

  const data = (await response.json()) as JpTitleTranslationResponse | ErrorResponse;

  if (!response.ok) {
    throw new Error(
      data && typeof data === "object" && "detail" in data && typeof data.detail === "string"
        ? data.detail
        : "제목 번역을 불러오지 못했습니다."
    );
  }

  if (!isJpTitleTranslationResponse(data)) {
    throw new Error("제목 번역 응답 형식이 올바르지 않습니다.");
  }

  const translatedEntries = data.items
    .filter((item) => item && typeof item.title_jp === "string")
    .map((item) => [item.title_jp, item.title_ko ?? null] as const);

  return new Map(translatedEntries);
}
