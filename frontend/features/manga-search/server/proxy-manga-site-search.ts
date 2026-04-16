import * as cheerio from "cheerio";
import { NextResponse } from "next/server";

import type { MangaSiteSearchRequest, MangaSiteSearchResponse } from "../types";

const RAWKUMA_ADVANCED_SEARCH_URL =
  "https://rawkuma.net/wp-admin/admin-ajax.php?action=advanced_search";

function toAbsoluteUrl(url: string) {
  try {
    return new URL(url, "https://rawkuma.net").toString();
  } catch {
    return url;
  }
}

function normalizeSummaryText(text: string) {
  const normalized = text
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, "$1")
    .replace(/\s+/g, " ")
    .trim();

  return normalized || null;
}

function extractSearchSummary(
  $: cheerio.CheerioAPI,
  anchor: cheerio.Cheerio<any>
) {
  const rawSummary =
    anchor.parent().find("p.line-clamp-3").first().text() ||
    anchor.closest("div").find("p.line-clamp-3").first().text();

  return normalizeSummaryText(rawSummary);
}

export async function proxyMangaSiteSearch(request: Request) {
  let payload: Partial<MangaSiteSearchRequest>;

  try {
    payload = (await request.json()) as Partial<MangaSiteSearchRequest>;
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  const query = payload.query?.trim();

  if (!query) {
    return NextResponse.json(
      {
        detail: "만화 사이트 검색어가 비어 있습니다.",
      },
      { status: 400 }
    );
  }

  try {
    const formData = new URLSearchParams({
      query,
    });

    const crawlResponse = await fetch(RAWKUMA_ADVANCED_SEARCH_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "User-Agent":
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        Referer: "https://rawkuma.net/library/",
        Origin: "https://rawkuma.net",
      },
      body: formData.toString(),
      cache: "no-store",
    });

    const html = await crawlResponse.text();

    if (!crawlResponse.ok) {
      return new NextResponse(html, {
        status: crawlResponse.status,
        headers: {
          "content-type":
            crawlResponse.headers.get("content-type") ??
            "text/html; charset=utf-8",
        },
      });
    }

    const $ = cheerio.load(html);
    const seen = new Set<string>();
    const items = $('a[href*="/manga/"]:not([href*="/chapter-"])')
      .map((_, element) => {
        const anchor = $(element);
        const href = anchor.attr("href")?.trim() ?? "";
        const url = toAbsoluteUrl(href);

        if (!href || seen.has(url)) {
          return null;
        }

        const image = anchor.find("img.wp-post-image").first();
        const titleFromImage = image.attr("alt")?.trim() ?? "";
        const titleFromText = anchor.text().replace(/\s+/g, " ").trim();
        const title = titleFromImage || titleFromText;
        const thumbnailSrc =
          image.attr("src")?.trim() ||
          image.attr("data-src")?.trim() ||
          image.attr("srcset")?.split(",")[0]?.trim().split(" ")[0] ||
          null;

        if (!title) {
          return null;
        }

        seen.add(url);

        return {
          title,
          url,
          source: "rawkuma",
          thumbnail: thumbnailSrc ? toAbsoluteUrl(thumbnailSrc) : null,
          summary: extractSearchSummary($, anchor),
        };
      })
      .get()
      .filter((item): item is NonNullable<typeof item> => item !== null);

    const searchResponse: MangaSiteSearchResponse = {
      query,
      provider: "crawled-site",
      allcount: items.length,
      items,
      message:
        items.length > 0
          ? `Rawkuma 크롤링 검색 완료 (${items.length}건)`
          : "Rawkuma 검색 결과가 없습니다.",
    };

    return NextResponse.json(searchResponse);
  } catch (error) {
    console.error("Manga site crawl error:", error);
    return NextResponse.json(
      { detail: "만화 사이트 검색 요청 중 오류가 발생했습니다." },
      { status: 502 }
    );
  }
}
