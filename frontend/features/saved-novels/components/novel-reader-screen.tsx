"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import {
  fetchLibraryNovel,
  fetchLibraryNovelEpisodes,
} from "../lib/request-library-novels";
import type { SavedNovelDetail, SavedNovelEpisode } from "../types";

type NovelReaderScreenProps = {
  ncode: string;
};

const EPISODES_PER_PAGE = 20;

export function NovelReaderScreen({ ncode }: NovelReaderScreenProps) {
  const [novel, setNovel] = useState<SavedNovelDetail | null>(null);
  const [episodes, setEpisodes] = useState<SavedNovelEpisode[]>([]);
  const [selectedEpisodeNo, setSelectedEpisodeNo] = useState<number | null>(null);
  const [episodePage, setEpisodePage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const [novelData, episodeData] = await Promise.all([
          fetchLibraryNovel(ncode),
          fetchLibraryNovelEpisodes(ncode),
        ]);

        if (cancelled) {
          return;
        }

        setNovel(novelData);
        setEpisodes(episodeData);
        setSelectedEpisodeNo((current) => current ?? episodeData[0]?.episode_no ?? null);
        setEpisodePage(1);
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "소설 보기에 필요한 데이터를 불러오지 못했습니다."
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, [ncode]);

  const selectedEpisode = useMemo(
    () =>
      episodes.find((episode) => episode.episode_no === selectedEpisodeNo) ??
      episodes[0] ??
      null,
    [episodes, selectedEpisodeNo]
  );
  const selectedEpisodeIndex = selectedEpisode
    ? episodes.findIndex((episode) => episode.episode_no === selectedEpisode.episode_no)
    : -1;
  const previousEpisode =
    selectedEpisodeIndex > 0 ? episodes[selectedEpisodeIndex - 1] : null;
  const nextEpisode =
    selectedEpisodeIndex >= 0 && selectedEpisodeIndex < episodes.length - 1
      ? episodes[selectedEpisodeIndex + 1]
      : null;
  const totalEpisodePages = Math.max(1, Math.ceil(episodes.length / EPISODES_PER_PAGE));
  const currentEpisodePage = Math.min(episodePage, totalEpisodePages);
  const pagedEpisodes = useMemo(() => {
    const startIndex = (currentEpisodePage - 1) * EPISODES_PER_PAGE;
    return episodes.slice(startIndex, startIndex + EPISODES_PER_PAGE);
  }, [currentEpisodePage, episodes]);
  const currentEpisodeRangeStart =
    episodes.length > 0 ? (currentEpisodePage - 1) * EPISODES_PER_PAGE + 1 : 0;
  const currentEpisodeRangeEnd = Math.min(
    currentEpisodePage * EPISODES_PER_PAGE,
    episodes.length
  );

  function selectEpisodeAndScroll(episodeNo: number | null) {
    setSelectedEpisodeNo(episodeNo);
    if (episodeNo !== null) {
      const selectedIndex = episodes.findIndex((episode) => episode.episode_no === episodeNo);
      if (selectedIndex >= 0) {
        setEpisodePage(Math.floor(selectedIndex / EPISODES_PER_PAGE) + 1);
      }
    }
    window.scrollTo({
      top: 0,
      behavior: "smooth",
    });
  }

  return (
    <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
      <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-7xl flex-col">
        <header className="flex flex-wrap items-center gap-3">
          <Link
            href="/"
            className="inline-flex items-center justify-center rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-5 py-3 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
          >
            메인으로
          </Link>
          <span className="text-sm text-[var(--muted)]">{ncode}</span>
        </header>

        {loading ? (
          <section className="mt-6 rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-6 shadow-[0_24px_70px_rgba(44,31,22,0.08)]">
            <p className="text-sm text-[var(--muted)]">소설 데이터를 불러오는 중입니다.</p>
          </section>
        ) : error ? (
          <section className="mt-6 rounded-[1.8rem] border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] p-6 shadow-[0_24px_70px_rgba(44,31,22,0.08)]">
            <p className="text-sm text-[rgb(116,40,17)]">{error}</p>
          </section>
        ) : !novel ? (
          <section className="mt-6 rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-6 shadow-[0_24px_70px_rgba(44,31,22,0.08)]">
            <p className="text-sm text-[var(--muted)]">소설 정보를 찾을 수 없습니다.</p>
          </section>
        ) : (
          <div className="mt-6 grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
            <aside className="rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-5 shadow-[0_24px_70px_rgba(44,31,22,0.08)]">
              <div className="space-y-2">
                <p className="text-xs font-semibold tracking-[0.22em] text-[var(--accent-strong)] uppercase">
                  Novel Reader
                </p>
                <h1 className="text-2xl font-semibold leading-8 text-[var(--foreground)]">
                  {novel.translated_title_ko || novel.selected_candidate || novel.title}
                </h1>
                <p className="text-sm leading-6 text-[var(--muted)]">{novel.title}</p>
                <p className="text-sm leading-6 text-[var(--muted)]">
                  {novel.writer_ko || novel.writer || "작가 미상"}
                </p>
                <p className="text-sm text-[var(--muted)]">
                  다운로드 {novel.downloaded_episode_count}/{novel.total_episode_count ?? "?"}편
                </p>
              </div>

              {novel.story_ko || novel.story ? (
                <div className="mt-5 rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4">
                  <p className="text-xs font-semibold tracking-[0.18em] text-[var(--accent-strong)] uppercase">
                    Synopsis
                  </p>
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-[var(--foreground)]">
                    {novel.story_ko || novel.story}
                  </p>
                  {novel.story_ko && novel.story ? (
                    <details className="mt-3 text-xs text-[var(--muted)]">
                      <summary className="cursor-pointer select-none">일본어 원문 보기</summary>
                      <p className="mt-2 whitespace-pre-wrap leading-5">{novel.story}</p>
                    </details>
                  ) : null}
                </div>
              ) : null}

              <div className="mt-5 rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4">
                <div className="flex items-center justify-between gap-3">
                  <div className="space-y-1">
                    <p className="text-xs font-semibold tracking-[0.18em] text-[var(--accent-strong)] uppercase">
                      Episodes
                    </p>
                    <p className="text-sm text-[var(--muted)]">
                      {episodes.length
                        ? `${currentEpisodeRangeStart}~${currentEpisodeRangeEnd}편 / 총 ${episodes.length}편`
                        : "아직 다운로드된 회차가 없습니다."}
                    </p>
                  </div>
                  {episodes.length > EPISODES_PER_PAGE ? (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setEpisodePage((page) => Math.max(1, page - 1))}
                        disabled={currentEpisodePage <= 1}
                        className="rounded-full border border-[var(--line)] bg-white px-3 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        이전
                      </button>
                      <span className="text-xs text-[var(--muted)]">
                        {currentEpisodePage}/{totalEpisodePages}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setEpisodePage((page) => Math.min(totalEpisodePages, page + 1))
                        }
                        disabled={currentEpisodePage >= totalEpisodePages}
                        className="rounded-full border border-[var(--line)] bg-white px-3 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        다음
                      </button>
                    </div>
                  ) : null}
                </div>
              </div>

              <div className="mt-5 grid gap-2">
                {pagedEpisodes.length ? (
                  pagedEpisodes.map((episode) => {
                    const isSelected = episode.episode_no === selectedEpisode?.episode_no;

                    return (
                      <button
                        key={episode.episode_no}
                        type="button"
                        onClick={() => selectEpisodeAndScroll(episode.episode_no)}
                        className={`rounded-[1.2rem] border px-3 py-3 text-left transition ${
                          isSelected
                            ? "border-[var(--accent-strong)] bg-[#fff7ea]"
                            : "border-[var(--line)] bg-[var(--surface-strong)] hover:bg-white"
                        }`}
                      >
                        <p className="text-sm font-semibold text-[var(--foreground)]">
                          {episode.episode_no}편
                        </p>
                        <p className="mt-1 text-sm leading-6 text-[var(--foreground)]">
                          {episode.episode_title_ko || episode.episode_title}
                        </p>
                        <p className="text-xs text-[var(--muted)]">{episode.episode_title}</p>
                      </button>
                    );
                  })
                ) : (
                  <div className="rounded-[1.2rem] border border-dashed border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4 text-sm text-[var(--muted)]">
                    아직 다운로드된 회차가 없습니다.
                  </div>
                )}
              </div>
            </aside>

            <section className="rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-6 shadow-[0_24px_70px_rgba(44,31,22,0.08)]">
              {selectedEpisode ? (
                <div className="space-y-5">
                  <div className="space-y-2">
                    <p className="text-xs font-semibold tracking-[0.22em] text-[var(--accent-strong)] uppercase">
                      Episode
                    </p>
                    <h2 className="text-3xl font-semibold leading-9 text-[var(--foreground)]">
                      {selectedEpisode.episode_title_ko || selectedEpisode.episode_title}
                    </h2>
                    <p className="text-sm text-[var(--muted)]">
                      {selectedEpisode.episode_no}편 · {selectedEpisode.episode_title}
                    </p>
                  </div>

                  <article className="rounded-[1.4rem] border border-[var(--line)] bg-[var(--surface-strong)] px-5 py-5">
                    <pre className="whitespace-pre-wrap break-words text-base leading-8 text-[var(--foreground)] [font-family:inherit]">
                      {selectedEpisode.body_translated || selectedEpisode.body}
                    </pre>
                  </article>

                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4">
                    <button
                      type="button"
                      onClick={() =>
                        selectEpisodeAndScroll(previousEpisode?.episode_no ?? null)
                      }
                      disabled={!previousEpisode}
                      className="rounded-full border border-[var(--line)] bg-white px-4 py-2 text-sm font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      이전 편
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        selectEpisodeAndScroll(nextEpisode?.episode_no ?? null)
                      }
                      disabled={!nextEpisode}
                      className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      다음 편
                    </button>
                  </div>
                </div>
              ) : (
                <div className="rounded-[1.2rem] border border-dashed border-[var(--line)] bg-[var(--surface-strong)] px-4 py-5 text-sm text-[var(--muted)]">
                  선택한 회차가 없습니다.
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </main>
  );
}
