import { proxyListAnimeLibrary } from "@/features/anime/server/proxy-anime-library";

export async function GET() {
  return proxyListAnimeLibrary();
}
