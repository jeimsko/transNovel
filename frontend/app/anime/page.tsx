import { AnimeListScreen } from "@/features/anime";
import { fetchAnimeLibraryList } from "@/features/anime/server/request-anime-library";

export const dynamic = "force-dynamic";

export default async function AnimeListPage() {
  try {
    const animeList = await fetchAnimeLibraryList();
    return <AnimeListScreen initialAnimeList={animeList} />;
  } catch (error) {
    return (
      <AnimeListScreen
        initialAnimeList={[]}
        initialError={
          error instanceof Error
            ? error.message
            : "애니메이션 리스트를 불러오지 못했습니다."
        }
      />
    );
  }
}
