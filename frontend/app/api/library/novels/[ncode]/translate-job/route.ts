import { proxyGetLibraryNovelTranslationJob } from "@/features/saved-novels/server/proxy-library-novels";

type RouteContext = {
  params: Promise<{
    ncode: string;
  }>;
};

export async function GET(_: Request, context: RouteContext) {
  const { ncode } = await context.params;
  return proxyGetLibraryNovelTranslationJob(ncode);
}
