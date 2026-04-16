import { NextResponse } from "next/server";
import { proxyUnskipLibraryMangaEpisodeById } from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
    episode_id: string;
  }>;
};

function parseEpisodeId(rawValue: string) {
  const episodeId = Number(rawValue);
  if (!Number.isFinite(episodeId) || episodeId <= 0) {
    return null;
  }
  return episodeId;
}

export async function POST(_request: Request, context: RouteContext) {
  const { manga_id, episode_id } = await context.params;
  const parsedEpisodeId = parseEpisodeId(episode_id);
  if (parsedEpisodeId === null) {
    return NextResponse.json({ detail: "Invalid episode id." }, { status: 400 });
  }
  return proxyUnskipLibraryMangaEpisodeById(manga_id, parsedEpisodeId);
}

