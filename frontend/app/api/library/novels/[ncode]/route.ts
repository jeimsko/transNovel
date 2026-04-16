import { proxyGetLibraryNovel } from "@/features/saved-novels/server/proxy-library-novels";

type RouteContext = {
  params: Promise<{
    ncode: string;
  }>;
};

export async function GET(_: Request, context: RouteContext) {
  const params = await context.params;
  return proxyGetLibraryNovel(params.ncode);
}
