import { NextResponse } from "next/server";

import { requestJpTitleTranslations } from "@/features/title-translation/server/request-jp-title-translations";

import type { NarouNovelSummary, NarouSearchResponse } from "../types";

const NAROU_API_URL = "https://api.syosetu.com/novelapi/api/";
const NCODE_RE = /^n\d{4}[a-z]{1,2}$/i;

function readString(source: Record<string, unknown>, key: string) {
  return typeof source[key] === "string" ? source[key] : "";
}

function readNumber(source: Record<string, unknown>, key: string) {
  return typeof source[key] === "number" ? source[key] : null;
}

function normalizeNarouItem(item: Record<string, unknown>): NarouNovelSummary {
  return {
    title: readString(item, "title"),
    ncode: readString(item, "ncode"),
    writer: readString(item, "writer"),
    story: readString(item, "story"),
    keyword: readString(item, "keyword"),
    genre: readNumber(item, "genre"),
    biggenre: readNumber(item, "biggenre"),
    general_firstup: readString(item, "general_firstup") || null,
    general_lastup: readString(item, "general_lastup") || null,
    general_all_no: readNumber(item, "general_all_no"),
    global_point: readNumber(item, "global_point"),
    fav_novel_cnt: readNumber(item, "fav_novel_cnt"),
  };
}

function parseNarouPayload(
  payload: unknown
): Pick<NarouSearchResponse, "allcount" | "items"> {
  if (!Array.isArray(payload)) {
    return { allcount: 0, items: [] };
  }

  const [meta, ...rows] = payload;
  const allcount =
    meta &&
    typeof meta === "object" &&
    !Array.isArray(meta) &&
    typeof meta.allcount === "number"
      ? meta.allcount
      : 0;

  const items = rows
    .filter(
      (row): row is Record<string, unknown> =>
        Boolean(row) && typeof row === "object" && !Array.isArray(row)
    )
    .map(normalizeNarouItem)
    .filter((item) => item.title && item.ncode);

  return { allcount, items };
}

async function fetchNarouSearch(
  query: string,
  strategy: NarouSearchResponse["strategy"]
) {
  const url = new URL(NAROU_API_URL);
  url.searchParams.set("out", "json");
  url.searchParams.set("of", "t-n-w-s-k-g-bg-gf-gl-ga-gp-f");
  url.searchParams.set("lim", "10");
  url.searchParams.set("order", "hyoka");

  if (strategy === "ncode") {
    url.searchParams.set("ncode", query);
  } else {
    url.searchParams.set("word", query);
    if (strategy === "title") {
      url.searchParams.set("title", "1");
    }
  }

  const response = await fetch(url.toString(), {
    cache: "no-store",
    headers: {
      "User-Agent": "transNovel/1.0",
    },
  });

  if (!response.ok) {
    throw new Error(`Narou API returned ${response.status}`);
  }

  const payload = (await response.json()) as unknown;
  const parsed = parseNarouPayload(payload);
  const translatedTitles = await requestJpTitleTranslations(
    parsed.items.map((item) => item.title)
  );

  return {
    query,
    strategy,
    allcount: parsed.allcount,
    items: parsed.items.map((item) => ({
      ...item,
      translated_title_ko: translatedTitles.get(item.title) ?? null,
    })),
  } satisfies NarouSearchResponse;
}

export async function proxyNarouSearch(request: Request) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  const query =
    payload &&
    typeof payload === "object" &&
    "query" in payload &&
    typeof payload.query === "string"
      ? payload.query.trim()
      : "";

  if (!query) {
    return NextResponse.json({ detail: "query is required." }, { status: 400 });
  }

  try {
    if (NCODE_RE.test(query)) {
      const ncodeResult = await fetchNarouSearch(query, "ncode");
      return NextResponse.json(ncodeResult);
    }

    const titleResult = await fetchNarouSearch(query, "title");
    if (titleResult.items.length > 0) {
      return NextResponse.json(titleResult);
    }

    const fallbackResult = await fetchNarouSearch(query, "all");
    return NextResponse.json(fallbackResult);
  } catch {
    return NextResponse.json(
      { detail: "Narou API request failed." },
      { status: 502 }
    );
  }
}
