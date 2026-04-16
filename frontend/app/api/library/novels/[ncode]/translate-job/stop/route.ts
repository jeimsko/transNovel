import { proxyStopLibraryNovelTranslationJob } from "@/features/saved-novels/server/proxy-library-novels";

type RouteContext = {
  params: Promise<{
    ncode: string;
  }>;
};

export async function POST(_: Request, context: RouteContext) {
  const { ncode } = await context.params;
  return proxyStopLibraryNovelTranslationJob(ncode);
}
