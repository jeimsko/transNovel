import { NextResponse } from "next/server";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

type RouteContext = {
  params: Promise<{
    anime_id: string;
  }>;
};

export async function GET(_request: Request, context: RouteContext) {
  const { anime_id } = await context.params;

  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/anime-thumbnails/${encodeURIComponent(anime_id)}`,
      {
        cache: "no-store",
      }
    );
    const arrayBuffer = await response.arrayBuffer();
    const contentType =
      response.headers.get("content-type") ?? "application/octet-stream";

    return new NextResponse(arrayBuffer, {
      status: response.status,
      headers: {
        "content-type": contentType,
        "cache-control": response.headers.get("cache-control") ?? "public, max-age=60",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend anime thumbnail request failed." },
      { status: 502 }
    );
  }
}
