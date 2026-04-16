import { NextResponse } from "next/server";

import { requestJpTitleTranslations } from "@/features/title-translation/server/request-jp-title-translations";
import type { JpTitleTranslationRequest } from "@/features/title-translation/types";

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as JpTitleTranslationRequest;
    const titles = Array.isArray(body.titles) ? body.titles : [];
    const cleanedTitles = Array.from(
      new Set(
        titles
          .map((title) => (typeof title === "string" ? title.trim() : ""))
          .filter(Boolean)
      )
    );

    if (!cleanedTitles.length) {
      return NextResponse.json(
        { detail: "titles is required" },
        { status: 400 }
      );
    }

    const translatedMap = await requestJpTitleTranslations(cleanedTitles);

    return NextResponse.json({
      items: cleanedTitles.map((title) => ({
        title_jp: title,
        title_ko: translatedMap.get(title) ?? null,
      })),
    });
  } catch {
    return NextResponse.json(
      { detail: "JP title translation request failed." },
      { status: 502 }
    );
  }
}
