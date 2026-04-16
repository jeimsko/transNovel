import { proxyStartLibraryNovelTranslationJob } from "@/features/saved-novels/server/proxy-library-novels";

type RouteContext = {
  params: Promise<{
    ncode: string;
  }>;
};

export async function POST(request: Request, context: RouteContext) {
  const { ncode } = await context.params;
  return proxyStartLibraryNovelTranslationJob(ncode, request);
}
