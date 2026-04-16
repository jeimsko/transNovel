import { proxyDownloadLibraryMangaEpisodeBatch } from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
  }>;
};

export async function POST(request: Request, context: RouteContext) {
  const { manga_id } = await context.params;
  return proxyDownloadLibraryMangaEpisodeBatch(manga_id, request);
}
