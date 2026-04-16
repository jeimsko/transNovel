import { NextResponse } from "next/server";

import { requestCachedJpTitleTranslations } from "@/features/title-translation/server/request-cached-jp-title-translations";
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

    const data = await requestCachedJpTitleTranslations(cleanedTitles);
    return NextResponse.json(data);
  } catch {
    return NextResponse.json(
      { detail: "Cached JP title translation request failed." },
      { status: 502 }
    );
  }
}
