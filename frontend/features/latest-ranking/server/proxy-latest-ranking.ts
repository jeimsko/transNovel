import { NextResponse } from "next/server";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

export async function proxyLatestRanking(request: Request) {
  try {
    const url = new URL(request.url);
    const queryString = url.searchParams.toString();
    const targetUrl = queryString
      ? `${BACKEND_BASE_URL}/api/library/latest-ranking?${queryString}`
      : `${BACKEND_BASE_URL}/api/library/latest-ranking`;

    const response = await fetch(targetUrl, {
      cache: "no-store",
    });
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend latest ranking request failed." },
      { status: 502 }
    );
  }
}
