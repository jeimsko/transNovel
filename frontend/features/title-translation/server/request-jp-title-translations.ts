import type { JpTitleTranslationResponse } from "../types";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

export async function requestJpTitleTranslations(
  titles: string[]
): Promise<Map<string, string | null>> {
  const cleanedTitles = Array.from(
    new Set(titles.map((title) => title.trim()).filter(Boolean))
  );
  if (!cleanedTitles.length) {
    return new Map();
  }

  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/translate/jp-titles`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ titles: cleanedTitles }),
      cache: "no-store",
    });

    if (!response.ok) {
      return new Map();
    }

    const data = (await response.json()) as JpTitleTranslationResponse;
    const translatedEntries = Array.isArray(data.items)
      ? data.items
          .filter((item) => item && typeof item.title_jp === "string")
          .map((item) => [item.title_jp, item.title_ko ?? null] as const)
      : [];

    return new Map(translatedEntries);
  } catch {
    return new Map();
  }
}
