import type { CachedJpTitleTranslationResponse } from "../types";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

export async function requestCachedJpTitleTranslations(
  titles: string[]
): Promise<CachedJpTitleTranslationResponse> {
  const cleanedTitles = Array.from(
    new Set(titles.map((title) => title.trim()).filter(Boolean))
  );

  if (!cleanedTitles.length) {
    return { items: [] };
  }

  const response = await fetch(`${BACKEND_BASE_URL}/api/translate/jp-titles/cache`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ titles: cleanedTitles }),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error("cached jp title translation request failed");
  }

  return (await response.json()) as CachedJpTitleTranslationResponse;
}
