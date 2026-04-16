import {
  proxyListLibraryNovels,
  proxySaveLibraryNovel,
} from "@/features/saved-novels/server/proxy-library-novels";

export async function GET() {
  return proxyListLibraryNovels();
}

export async function POST(request: Request) {
  return proxySaveLibraryNovel(request);
}
