import { proxyGetLibraryMangaMacMiniSyncStatus } from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
  }>;
};

export async function GET(_request: Request, context: RouteContext) {
  const { manga_id } = await context.params;
  return proxyGetLibraryMangaMacMiniSyncStatus(manga_id);
}
