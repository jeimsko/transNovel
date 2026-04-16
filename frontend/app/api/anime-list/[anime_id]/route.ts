import {
  proxyDeleteAnimeLibraryEntry,
  proxyGetAnimeLibraryEntry,
} from "@/features/anime/server/proxy-anime-library";

type RouteContext = {
  params: Promise<{
    anime_id: string;
  }>;
};

export async function GET(_request: Request, context: RouteContext) {
  const { anime_id } = await context.params;
  return proxyGetAnimeLibraryEntry(anime_id);
}

export async function DELETE(_request: Request, context: RouteContext) {
  const { anime_id } = await context.params;
  return proxyDeleteAnimeLibraryEntry(anime_id);
}
