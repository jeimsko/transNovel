import { proxyJpTitleCandidates } from "@/features/jp-title-candidates/server/proxy-jp-title-candidates";

export async function POST(request: Request) {
  return proxyJpTitleCandidates(request);
}
