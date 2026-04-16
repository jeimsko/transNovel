import { proxyTranslateNextLibraryNovelEpisode } from "@/features/saved-novels/server/proxy-library-novels";

type RouteContext = {
  params: Promise<{
    ncode: string;
  }>;
};

export async function POST(_: Request, context: RouteContext) {
  const params = await context.params;
  return proxyTranslateNextLibraryNovelEpisode(params.ncode);
}
