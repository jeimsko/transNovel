import Link from "next/link";
import { notFound } from "next/navigation";

import { AnimePlayerScreen } from "@/features/anime";
import { fetchAnimeLibraryEntry } from "@/features/anime/server/request-anime-library";

export const dynamic = "force-dynamic";

type AnimePlayerPageProps = {
  params: Promise<{
    animeId: string;
  }>;
};

export default async function AnimePlayerPage({
  params,
}: AnimePlayerPageProps) {
  const resolvedParams = await params;
  const animeId = Number.parseInt(resolvedParams.animeId, 10);

  if (Number.isNaN(animeId)) {
    notFound();
  }

  let anime: Awaited<ReturnType<typeof fetchAnimeLibraryEntry>> | null = null;
  try {
    anime = await fetchAnimeLibraryEntry(animeId);
  } catch (error) {
    return (
      <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
        <div className="mx-auto flex max-w-5xl flex-col gap-6">
          <div className="flex items-center gap-3">
            <Link
              href="/anime"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
            >
              <span aria-hidden="true" className="text-base leading-none">
                ←
              </span>
              <span>목록으로</span>
            </Link>
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--line)] bg-white/70 px-4 py-2 text-sm font-semibold text-[var(--foreground)] transition hover:bg-white"
            >
              홈
            </Link>
          </div>

          <section className="panel rounded-[2rem] p-8">
            <p className="text-sm font-semibold text-[var(--accent-strong)]">Anime Library</p>
            <h1 className="mt-3 text-3xl font-black tracking-tight text-[var(--foreground)]">
              플레이어를 불러오지 못했습니다.
            </h1>
            <p className="mt-4 text-sm leading-7 text-[var(--muted)]">
              {error instanceof Error ? error.message : "애니메이션 항목을 확인할 수 없습니다."}
            </p>
          </section>
        </div>
      </main>
    );
  }

  if (!anime) {
    notFound();
  }

  return (
    <AnimePlayerScreen
      key={anime.id}
      anime={anime}
    />
  );
}
