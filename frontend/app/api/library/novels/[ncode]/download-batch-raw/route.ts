import { proxyDownloadLibraryNovelRawBatch } from "@/features/saved-novels/server/proxy-library-novels";

type RouteContext = {
  params: Promise<{
    ncode: string;
  }>;
};

export async function POST(request: Request, context: RouteContext) {
  const params = await context.params;
  return proxyDownloadLibraryNovelRawBatch(params.ncode, request);
}
