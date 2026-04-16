import {
  proxyListLibraryMangas,
  proxySaveLibraryManga,
} from "@/features/saved-mangas/server/proxy-library-mangas";

export async function GET() {
  return proxyListLibraryMangas();
}

export async function POST(request: Request) {
  return proxySaveLibraryManga(request);
}
