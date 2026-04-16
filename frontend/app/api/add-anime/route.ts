import { proxyAddAnimeLibraryEntry } from "@/features/anime/server/proxy-anime-library";

export async function POST(request: Request) {
  return proxyAddAnimeLibraryEntry(request);
}
