import { proxyNarouSearch } from "@/features/narou-search/server/proxy-narou-search";

export async function POST(request: Request) {
  return proxyNarouSearch(request);
}
