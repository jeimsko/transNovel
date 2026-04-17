"use client";

import Link from "next/link";
import { useDeferredValue, useMemo, useState, type FormEvent } from "react";

import {
  addAnimeLibraryEntry,
  deleteAnimeLibraryEntry,
  syncAnimeLibraryMacMini,
} from "../lib/request-anime-library";
import type { AnimeLibraryEntry } from "../types";

type AnimeListScreenProps = {
  initialAnimeList: AnimeLibraryEntry[];
  initialError?: string | null;
};

function buildGradientStyle(source: string, variant = 0) {
  let hash = 0;
  const seed = `${source}:${variant}`;
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) >>> 0;
  }

  const hue = hash % 360;
  const hue2 = (hue + 34) % 360;
  const hue3 = (hue + 86) % 360;

  return {
    backgroundImage: `linear-gradient(145deg, hsl(${hue} 58% 22%), hsl(${hue2} 58% 34%) 54%, hsl(${hue3} 72% 48%))`,
  };
}

function buildArtworkStyle(source: string, variant = 0, thumbnail: string | null) {
  if (thumbnail) {
    return {
      backgroundImage: `linear-gradient(180deg, rgba(4, 10, 13, 0.08), rgba(4, 10, 13, 0.68)), url(${JSON.stringify(
        thumbnail
      )})`,
      backgroundPosition: "center",
      backgroundSize: "cover",
    };
  }

  return buildGradientStyle(source, variant);
}

const titleClampStyle = {
  display: "-webkit-box",
  WebkitBoxOrient: "vertical" as const,
  WebkitLineClamp: 2,
  overflow: "hidden",
};

const ANIME_INITIAL_FILTERS = [
  "전체",
  "ㄱ",
  "ㄲ",
  "ㄴ",
  "ㄷ",
  "ㄸ",
  "ㄹ",
  "ㅁ",
  "ㅂ",
  "ㅃ",
  "ㅅ",
  "ㅆ",
  "ㅇ",
  "ㅈ",
  "ㅉ",
  "ㅊ",
  "ㅋ",
  "ㅌ",
  "ㅍ",
  "ㅎ",
  "기타",
] as const;

const HANGUL_INITIALS: string[] = ANIME_INITIAL_FILTERS.slice(1, 20);

function normalizeAnimeSearchText(value: string) {
  return value.normalize("NFKC").toLowerCase().replace(/\s+/g, "");
}

function cleanAnimeTitlePrefix(value: string) {
  return value
    .normalize("NFKC")
    .trim()
    .replace(/^[\s"'“”‘’()[\]{}<>·•\-–—_.]+/, "");
}

function getAnimeTitleInitial(title: string) {
  const normalizedTitle = cleanAnimeTitlePrefix(title);
  if (!normalizedTitle) {
    return "기타";
  }

  const firstCharacter = normalizedTitle[0];
  const codePoint = firstCharacter.charCodeAt(0);
  if (codePoint >= 0xac00 && codePoint <= 0xd7a3) {
    const initialIndex = Math.floor((codePoint - 0xac00) / 588);
    return HANGUL_INITIALS[initialIndex] ?? "기타";
  }

  if (HANGUL_INITIALS.includes(firstCharacter)) {
    return firstCharacter;
  }

  return "기타";
}

export function AnimeListScreen({
  initialAnimeList,
  initialError,
}: AnimeListScreenProps) {
  const [animeList, setAnimeList] = useState(initialAnimeList);
  const [sourceUrl, setSourceUrl] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [initialFilter, setInitialFilter] =
    useState<(typeof ANIME_INITIAL_FILTERS)[number]>("전체");
  const [isSaving, setIsSaving] = useState(false);
  const [deletingAnimeId, setDeletingAnimeId] = useState<number | null>(null);
  const [syncingAnimeId, setSyncingAnimeId] = useState<number | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(initialError ?? null);
  const deferredSearchQuery = useDeferredValue(searchQuery);

  const stats = useMemo(() => {
    const watchedCount = animeList.filter((anime) => anime.is_watched).length;
    return {
      total: animeList.length,
      watched: watchedCount,
      unwatched: animeList.length - watchedCount,
    };
  }, [animeList]);

  const filteredAnimeList = useMemo(() => {
    const normalizedQuery = normalizeAnimeSearchText(deferredSearchQuery);

    return animeList.filter((anime) => {
      if (initialFilter !== "전체" && getAnimeTitleInitial(anime.title) !== initialFilter) {
        return false;
      }

      if (!normalizedQuery) {
        return true;
      }

      return normalizeAnimeSearchText(anime.title).includes(normalizedQuery);
    });
  }, [animeList, deferredSearchQuery, initialFilter]);

  function resetFilters() {
    setSearchQuery("");
    setInitialFilter("전체");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextUrl = sourceUrl.trim();
    if (!nextUrl) {
      setErrorMessage("외부 URL을 입력해주세요.");
      return;
    }

    setIsSaving(true);
    setErrorMessage(null);
    setStatusMessage(null);

    try {
      const savedAnime = await addAnimeLibraryEntry({ url: nextUrl });
      setAnimeList((current) => [
        savedAnime,
        ...current.filter(
          (item) =>
            item.id !== savedAnime.id && item.original_url !== savedAnime.original_url
        ),
      ]);
      setSourceUrl("");
      setStatusMessage(savedAnime.message ?? `"${savedAnime.title}" 등록이 완료되었습니다.`);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "애니메이션 저장에 실패했습니다.");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDeleteAnime(anime: AnimeLibraryEntry) {
    const confirmed = window.confirm(`"${anime.title}" 항목을 삭제할까요?`);
    if (!confirmed) {
      return;
    }

    setDeletingAnimeId(anime.id);
    setErrorMessage(null);
    setStatusMessage(null);

    try {
      const deletedAnime = await deleteAnimeLibraryEntry(anime.id);
      setAnimeList((current) => current.filter((item) => item.id !== deletedAnime.id));
      setStatusMessage(`"${anime.title}" 항목을 삭제했습니다.`);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "애니메이션 삭제에 실패했습니다.");
    } finally {
      setDeletingAnimeId(null);
    }
  }

  async function handleSyncAnimeMacMini(anime: AnimeLibraryEntry) {
    setSyncingAnimeId(anime.id);
    setErrorMessage(null);
    setStatusMessage(null);

    try {
      const syncResult = await syncAnimeLibraryMacMini(anime.id);
      if (syncResult.db_synced) {
        setStatusMessage(
          syncResult.db_summary?.trim() || `"${anime.title}" 항목을 맥미니에 업서트했습니다.`
        );
      } else {
        setErrorMessage(
          syncResult.db_summary?.trim() || `"${anime.title}" 항목의 맥미니 업서트에 실패했습니다.`
        );
      }
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "애니메이션 맥미니 업서트에 실패했습니다.");
    } finally {
      setSyncingAnimeId(null);
    }
  }

  return (
    <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
      <div className="mx-auto flex max-w-7xl flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
          >
            <span aria-hidden="true" className="text-base leading-none">
              ←
            </span>
            <span>홈으로</span>
          </Link>
          <div className="rounded-full border border-[var(--line)] bg-white/70 px-4 py-2 text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
            Anime Library
          </div>
        </div>

        <section className="panel rounded-[2rem] p-6 sm:p-8">
          <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-3xl">
              <p className="text-xs font-semibold tracking-[0.3em] text-[var(--accent-strong)] uppercase">
                Anime Library
              </p>
              <h1 className="mt-3 text-3xl font-black tracking-tight text-[var(--foreground)] sm:text-4xl">
                애니메이션 도서관
              </h1>
              <p className="mt-4 text-sm leading-7 text-[var(--muted)] sm:text-base">
                로컬 MariaDB에 저장된 애니메이션 항목을 불러오고, 외부 URL을
                넣으면 제목과 .m3u8 주소를 스크래핑해서 등록합니다.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-[1.5rem] border border-[var(--line)] bg-white/75 px-5 py-4">
                <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  Titles
                </div>
                <div className="mt-2 text-3xl font-black text-[var(--foreground)]">
                  {stats.total}
                </div>
              </div>
              <div className="rounded-[1.5rem] border border-[var(--line)] bg-white/75 px-5 py-4">
                <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  Watched
                </div>
                <div className="mt-2 text-3xl font-black text-[var(--foreground)]">
                  {stats.watched}
                </div>
              </div>
              <div className="rounded-[1.5rem] border border-[var(--line)] bg-white/75 px-5 py-4">
                <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  Ready
                </div>
                <div className="mt-2 text-3xl font-black text-[var(--foreground)]">
                  {stats.unwatched}
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="panel rounded-[2rem] p-5 sm:p-6">
          <form onSubmit={handleSubmit} className="grid gap-4 lg:grid-cols-[1fr_auto]">
            <div className="space-y-2">
              <label htmlFor="anime-source-url" className="text-sm font-semibold text-[var(--foreground)]">
                애니메이션 원본 URL
              </label>
              <input
                id="anime-source-url"
                type="url"
                value={sourceUrl}
                onChange={(event) => setSourceUrl(event.target.value)}
                placeholder="https://example.com/watch-page 또는 직접 .m3u8 주소"
                className="w-full rounded-[1.25rem] border border-[var(--line)] bg-white px-4 py-3 text-sm text-[var(--foreground)] outline-none transition placeholder:text-[var(--muted)] focus:border-[var(--accent)]"
              />
            </div>
            <div className="flex flex-col justify-end gap-2">
              <button
                type="submit"
                disabled={isSaving}
                className="inline-flex items-center justify-center rounded-full border border-[var(--accent)] bg-[var(--accent-soft)] px-5 py-3 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[rgba(15,118,110,0.18)] disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isSaving ? "등록 중..." : "애니메이션 등록"}
              </button>
              <div className="text-xs text-[var(--muted)]">
                페이지에서 제목과 .m3u8 주소를 자동 추출합니다. 같은 URL을 다시 넣으면 기존 항목을 갱신하고 새 회차를 추가합니다.
              </div>
            </div>
          </form>

          {initialError ? (
            <div className="mt-4 rounded-[1.2rem] border border-[rgba(185,28,28,0.18)] bg-[rgba(185,28,28,0.08)] px-4 py-3 text-sm text-[#7f1d1d]">
              {initialError}
            </div>
          ) : null}
          {statusMessage ? (
            <div className="mt-4 rounded-[1.2rem] border border-[rgba(15,118,110,0.22)] bg-[rgba(15,118,110,0.08)] px-4 py-3 text-sm text-[var(--accent-strong)]">
              {statusMessage}
            </div>
          ) : null}
          {errorMessage ? (
            <div className="mt-4 rounded-[1.2rem] border border-[rgba(185,28,28,0.18)] bg-[rgba(185,28,28,0.08)] px-4 py-3 text-sm text-[#7f1d1d]">
              {errorMessage}
            </div>
          ) : null}
        </section>

        <section className="panel rounded-[2rem] p-5 sm:p-6">
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
              <div className="min-w-0 flex-1 space-y-2">
                <label
                  htmlFor="anime-title-search"
                  className="text-sm font-semibold text-[var(--foreground)]"
                >
                  제목 검색
                </label>
                <input
                  id="anime-title-search"
                  type="search"
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  placeholder="제목 일부를 입력하세요"
                  className="w-full rounded-[1.25rem] border border-[var(--line)] bg-white px-4 py-3 text-sm text-[var(--foreground)] outline-none transition placeholder:text-[var(--muted)] focus:border-[var(--accent)]"
                />
              </div>

              <div className="flex flex-col items-start gap-2 lg:items-end">
                <div className="rounded-full border border-[var(--line)] bg-white/75 px-4 py-2 text-xs font-semibold tracking-[0.16em] text-[var(--muted)] uppercase">
                  {filteredAnimeList.length} / {stats.total}
                </div>
                <button
                  type="button"
                  onClick={resetFilters}
                  className="rounded-full border border-[var(--line)] bg-white/75 px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:border-[var(--accent)] hover:text-[var(--accent-strong)]"
                >
                  필터 초기화
                </button>
              </div>
            </div>

            <div className="overflow-x-auto pb-1">
              <div className="flex min-w-max items-center gap-2">
                {ANIME_INITIAL_FILTERS.map((initial) => {
                  const isActive = initialFilter === initial;
                  return (
                    <button
                      key={initial}
                      type="button"
                      onClick={() => setInitialFilter(initial)}
                      className={`flex-shrink-0 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                        isActive
                          ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent-strong)]"
                          : "border-[var(--line)] bg-white/70 text-[var(--muted)] hover:border-[var(--accent)] hover:text-[var(--foreground)]"
                      }`}
                    >
                      {initial}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        {animeList.length ? (
          filteredAnimeList.length ? (
            <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
              {filteredAnimeList.map((anime) => (
                <article
                  key={anime.id}
                  className={`panel group relative flex h-full flex-col overflow-hidden rounded-[2rem] transition duration-200 hover:-translate-y-1 hover:shadow-[0_24px_70px_rgba(19,36,43,0.14)] ${
                    anime.is_watched ? "opacity-70 grayscale-[0.1]" : ""
                  }`}
                >
                  <Link
                    href={`/anime/${anime.id}`}
                    className="block p-4"
                    aria-label={`${anime.title} 재생`}
                  >
                    <div
                      className="relative overflow-hidden rounded-[1.6rem] px-6 py-8 text-white"
                      style={buildArtworkStyle(anime.title, anime.id, anime.thumbnail)}
                    >
                      <div className="absolute inset-0 bg-[radial-gradient(circle_at_top,rgba(255,255,255,0.24),transparent_42%)]" />
                      <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(6,16,22,0.02),rgba(6,16,22,0.42))]" />
                      <div className="absolute right-4 top-4 rounded-full border border-white/20 bg-black/24 px-3 py-1 text-[11px] font-semibold tracking-[0.2em] text-white/90 uppercase backdrop-blur">
                        {anime.episode_count > 1 ? `${anime.episode_count}화` : "단일"}
                      </div>
                      <div className="relative flex min-h-56 items-end">
                        <h2
                          className="max-w-full text-2xl font-black tracking-tight text-white sm:text-3xl"
                          style={titleClampStyle}
                          title={anime.title}
                        >
                          {anime.title}
                        </h2>
                      </div>
                    </div>
                  </Link>

                  <div className="mt-auto border-t border-[var(--line)] px-6 py-5">
                    <div className="flex items-center gap-3">
                      <Link
                        href={`/anime/${anime.id}`}
                        className="inline-flex flex-1 items-center justify-center rounded-full border border-[var(--accent)] bg-[var(--accent-soft)] px-4 py-2.5 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[rgba(15,118,110,0.18)]"
                      >
                        재생
                      </Link>
                      <button
                        type="button"
                        onClick={() => handleSyncAnimeMacMini(anime)}
                        disabled={syncingAnimeId === anime.id}
                        className="rounded-full border border-[rgba(15,118,110,0.18)] bg-[rgba(255,255,255,0.92)] px-3 py-2.5 text-xs font-semibold text-[var(--accent-strong)] whitespace-nowrap shadow-[0_10px_24px_rgba(0,0,0,0.08)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {syncingAnimeId === anime.id ? "맥미니 업서트 중..." : "맥미니 업서트"}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteAnime(anime)}
                        disabled={deletingAnimeId === anime.id}
                        className="rounded-full border border-[rgba(185,28,28,0.2)] bg-[rgba(255,255,255,0.88)] px-4 py-2.5 text-sm font-semibold text-[#b91c1c] shadow-[0_10px_24px_rgba(0,0,0,0.08)] transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {deletingAnimeId === anime.id ? "삭제 중..." : "삭제"}
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </section>
          ) : (
            <section className="panel rounded-[2rem] p-8">
              <div className="max-w-2xl">
                <p className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  Search Result
                </p>
                <h2 className="mt-3 text-2xl font-black tracking-tight text-[var(--foreground)]">
                  검색 결과가 없습니다.
                </h2>
                <p className="mt-4 text-sm leading-7 text-[var(--muted)]">
                  제목 검색이나 초성 필터를 바꾸면 다시 목록이 나옵니다.
                </p>
                <button
                  type="button"
                  onClick={resetFilters}
                  className="mt-5 inline-flex items-center justify-center rounded-full border border-[var(--accent)] bg-[var(--accent-soft)] px-4 py-2.5 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[rgba(15,118,110,0.18)]"
                >
                  필터 초기화
                </button>
              </div>
            </section>
          )
        ) : (
          <section className="panel rounded-[2rem] p-8">
            <div className="max-w-2xl">
              <p className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                Empty Library
              </p>
              <h2 className="mt-3 text-2xl font-black tracking-tight text-[var(--foreground)]">
                아직 등록된 애니메이션이 없습니다.
              </h2>
              <p className="mt-4 text-sm leading-7 text-[var(--muted)]">
                위 입력칸에 외부 URL을 넣으면 제목과 스트림 주소를 자동으로
                수집해서 라이브러리에 추가합니다. 추가 후 카드로 바로 들어가서
                재생할 수 있습니다.
              </p>
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
