import { proxyMangaSiteSearch } from "@/features/manga-search/server/proxy-manga-site-search";

export async function POST(request: Request) {
  return proxyMangaSiteSearch(request);
}
