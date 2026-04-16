import { NextResponse } from "next/server";

import { proxyPrepareLibraryMangaEpisodeOcr } from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
    episode_id: string;
    lane: string;
  }>;
};

function parsePositiveInteger(rawValue: string) {
  const value = Number(rawValue);
  if (!Number.isFinite(value) || value <= 0) {
    return null;
  }
  return value;
}

export async function POST(_request: Request, context: RouteContext) {
  const { manga_id, episode_id, lane } = await context.params;
  const parsedEpisodeId = parsePositiveInteger(episode_id);
  const parsedLane = parsePositiveInteger(lane);
  if (parsedEpisodeId === null) {
    return NextResponse.json({ detail: "Invalid episode id." }, { status: 400 });
  }
  if (parsedLane === null) {
    return NextResponse.json({ detail: "Invalid OCR lane." }, { status: 400 });
  }
  return proxyPrepareLibraryMangaEpisodeOcr(manga_id, parsedEpisodeId, parsedLane);
}
