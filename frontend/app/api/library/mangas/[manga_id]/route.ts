import {
  proxyDeleteLibraryManga,
  proxyUpdateLibraryManga,
} from "@/features/saved-mangas/server/proxy-library-mangas";

type RouteContext = {
  params: Promise<{
    manga_id: string;
  }>;
};

export async function DELETE(_request: Request, context: RouteContext) {
  const { manga_id } = await context.params;
  return proxyDeleteLibraryManga(manga_id);
}

export async function PATCH(request: Request, context: RouteContext) {
  const { manga_id } = await context.params;
  return proxyUpdateLibraryManga(manga_id, request);
}
