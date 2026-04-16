import { proxyKoreanTitleSearch } from "@/features/title-search/server/proxy-korean-title-search";

export async function POST(request: Request) {
  return proxyKoreanTitleSearch(request);
}
