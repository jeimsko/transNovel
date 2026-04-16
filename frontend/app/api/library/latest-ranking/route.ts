import { proxyLatestRanking } from "@/features/latest-ranking/server/proxy-latest-ranking";

export async function GET(request: Request) {
  return proxyLatestRanking(request);
}
