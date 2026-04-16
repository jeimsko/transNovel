import { proxyDownloadLibraryMangaEpisodeById } from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
    episode_id: string;
  }>;
};

export async function POST(_request: Request, context: RouteContext) {
  const { manga_id, episode_id } = await context.params;
  const parsedEpisodeId = Number.parseInt(episode_id, 10);

  if (!Number.isFinite(parsedEpisodeId)) {
    return Response.json({ detail: "Invalid episode_id." }, { status: 400 });
  }

  return proxyDownloadLibraryMangaEpisodeById(manga_id, parsedEpisodeId);
}
