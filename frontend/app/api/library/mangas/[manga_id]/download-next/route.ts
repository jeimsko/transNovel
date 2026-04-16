import { proxyDownloadNextLibraryMangaEpisode } from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
  }>;
};

export async function POST(_request: Request, context: RouteContext) {
  const { manga_id } = await context.params;
  return proxyDownloadNextLibraryMangaEpisode(manga_id);
}
