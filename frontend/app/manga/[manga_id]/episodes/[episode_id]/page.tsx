"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import {
  fetchLibraryMangaEpisodeViewer,
  skipLibraryMangaEpisodeById,
  unskipLibraryMangaEpisodeById,
} from "@/features/saved-mangas/lib/request-library-mangas";
import type { SavedMangaEpisodeViewer } from "@/features/saved-mangas/types";

export default function MangaEpisodeViewerPage() {
  const params = useParams<{ manga_id: string; episode_id: string }>();
  const router = useRouter();
  const mangaId = String(params.manga_id || "");
  const episodeId = Number(params.episode_id || 0);

  const [viewer, setViewer] = useState<SavedMangaEpisodeViewer | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [requestedMode, setRequestedMode] = useState<string | null>(null);
  const [skipBusy, setSkipBusy] = useState(false);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;

    console.error("[episode viewer] mount", {
      mangaId,
      episodeId,
      requestedMode,
    });

    async function loadViewer() {
      setLoading(true);
      setError(null);

      try {
        const response = await fetchLibraryMangaEpisodeViewer(
          mangaId,
          episodeId,
          requestedMode
        );
        if (cancelled) {
          return;
        }

        setViewer(response);
        console.error("[episode viewer] loaded viewer", {
          mangaId,
          episodeId,
          requestedMode,
          status: response.episode.status,
          pageCount: response.page_count,
          skipButtonVisible: true,
        });
        setCurrentIndex((current) => {
          if (response.items.length <= 0) {
            return 0;
          }
          return Math.min(current, response.items.length - 1);
        });
      } catch (caughtError) {
        if (cancelled) {
          return;
        }
        setError(
          caughtError instanceof Error
            ? caughtError.message
            : "만화 뷰어를 불러오지 못했습니다."
        );
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    if (mangaId && episodeId > 0) {
      void loadViewer();
    }

    return () => {
      cancelled = true;
    };
  }, [episodeId, mangaId, requestedMode, reloadNonce]);

  useEffect(() => {
    function handleKeydown(event: KeyboardEvent) {
      if (!viewer || viewer.items.length <= 0) {
        return;
      }

      if (event.key === "ArrowRight") {
        event.preventDefault();
        setCurrentIndex((current) => Math.min(current + 1, viewer.items.length - 1));
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        setCurrentIndex((current) => Math.max(current - 1, 0));
      }
    }

    window.addEventListener("keydown", handleKeydown);
    return () => {
      window.removeEventListener("keydown", handleKeydown);
    };
  }, [viewer]);

  useEffect(() => {
    if (!viewer) {
      return;
    }

    console.error("[episode viewer] render skip button area", {
      mangaId,
      episodeId,
      status: viewer.episode.status,
      pageCount: viewer.page_count,
      skipBusy,
      currentIndex,
      requestedMode,
    });
  }, [currentIndex, episodeId, mangaId, requestedMode, skipBusy, viewer]);

  const currentPage = viewer?.items[currentIndex] ?? null;
  const displayTitle = useMemo(() => {
    if (!viewer) {
      return "";
    }
    return viewer.manga_title_ko || viewer.manga_title;
  }, [viewer]);

  async function handleToggleSkip() {
    if (!viewer || skipBusy) {
      return;
    }

    setSkipBusy(true);
    setError(null);

    console.error("[episode viewer] toggle skip clicked", {
      mangaId,
      episodeId,
      currentStatus: viewer.episode.status,
    });

    try {
      const response =
        viewer.episode.status === "skipped"
          ? await unskipLibraryMangaEpisodeById(mangaId, episodeId)
          : await skipLibraryMangaEpisodeById(mangaId, episodeId);

        console.error("[episode viewer] toggle skip success", {
          mangaId,
          episodeId,
          nextStatus: response.episode.status,
        skipped: response.skipped,
      });

      setReloadNonce((current) => current + 1);
      setCurrentIndex(0);

      // Keep the latest status visible immediately, then re-fetch the viewer.
      setViewer((current) =>
        current
          ? {
              ...current,
              episode: response.episode,
            }
          : current
      );
    } catch (caughtError) {
      setError(
        caughtError instanceof Error ? caughtError.message : "회차 스킵 처리에 실패했습니다."
      );
    } finally {
      setSkipBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-gray-950 text-white">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col px-4 py-4 sm:px-6">
        <header className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-white/5 px-4 py-3">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-[0.22em] text-white/45">
              Local Viewer
            </p>
            <h1 className="line-clamp-2 text-lg font-semibold text-white sm:text-xl">
              {displayTitle || "만화 뷰어"}
            </h1>
            {viewer ? (
              <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-white/60">
                <p>
                  {viewer.episode.episode_no}화 · {viewer.episode.episode_title || "제목 없음"} ·{" "}
                  {viewer.page_count}페이지
                </p>
                {viewer.episode.status === "skipped" ? (
                  <span className="rounded-full border border-[rgba(122,153,204,0.35)] bg-[rgba(122,153,204,0.15)] px-2 py-0.5 text-[11px] font-semibold text-[rgb(182,206,255)]">
                    스킵됨
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {viewer ? (
              <button
                type="button"
                onClick={() => void handleToggleSkip()}
                disabled={skipBusy}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40 ${
                  viewer.episode.status === "skipped"
                    ? "border border-[rgba(122,153,204,0.35)] bg-[rgba(122,153,204,0.15)] text-[rgb(182,206,255)] hover:bg-[rgba(122,153,204,0.22)]"
                    : "border border-[rgba(255,118,118,0.35)] bg-[rgba(255,118,118,0.12)] text-[rgb(255,190,190)] hover:bg-[rgba(255,118,118,0.2)]"
                }`}
              >
                {skipBusy
                  ? viewer.episode.status === "skipped"
                    ? "해제 중..."
                    : "스킵 중..."
                  : viewer.episode.status === "skipped"
                    ? "스킵 해제"
                    : "회차 스킵"}
              </button>
            ) : null}
            <Link
              href="/manga"
              className="rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/15"
            >
              리스트로
            </Link>
            <button
              type="button"
              onClick={() => router.back()}
              className="rounded-full border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/15"
            >
              뒤로
            </button>
          </div>
        </header>

        {loading ? (
          <div className="flex flex-1 items-center justify-center rounded-2xl border border-white/10 bg-white/5 text-white/60">
            뷰어를 불러오는 중입니다...
          </div>
        ) : error ? (
          <div className="rounded-2xl border border-[rgba(255,132,104,0.35)] bg-[rgba(108,29,18,0.28)] px-4 py-4 text-sm text-[rgb(255,191,177)]">
            {error}
          </div>
        ) : viewer && currentPage ? (
          <div className="grid flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
            <section className="rounded-2xl border border-white/10 bg-black/35 p-3">
              {viewer.episode.status === "skipped" ? (
                <div className="mb-3 rounded-2xl border border-[rgba(122,153,204,0.24)] bg-[rgba(122,153,204,0.12)] px-4 py-3 text-sm text-[rgb(198,216,255)]">
                  이 회차는 스킵 상태입니다. 자동 다운로드와 일괄 처리에서 제외됩니다.
                </div>
              ) : null}
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {viewer.available_modes.map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => setRequestedMode(mode)}
                      className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                        viewer.view_mode === mode
                          ? "bg-[#fff2d8] text-[rgb(120,70,18)]"
                          : "border border-white/10 bg-white/8 text-white/70 hover:bg-white/12"
                      }`}
                    >
                      {mode === "rendered" ? "번역 이미지" : "원본 이미지"}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-sm text-white/70">
                  <button
                    type="button"
                    onClick={() => setCurrentIndex((current) => Math.max(current - 1, 0))}
                    disabled={currentIndex <= 0}
                    className="rounded-full border border-white/10 bg-white/8 px-3 py-1.5 font-semibold transition hover:bg-white/12 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    이전
                  </button>
                  <span>
                    {currentIndex + 1} / {viewer.items.length}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setCurrentIndex((current) => Math.min(current + 1, viewer.items.length - 1))
                    }
                    disabled={currentIndex >= viewer.items.length - 1}
                    className="rounded-full border border-white/10 bg-white/8 px-3 py-1.5 font-semibold transition hover:bg-white/12 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    다음
                  </button>
                </div>
              </div>

              <div className="flex items-center justify-center overflow-hidden rounded-2xl border border-white/8 bg-black/50 p-2">
                <img
                  src={currentPage.image_src}
                  alt={`${viewer.episode.episode_no}화 ${currentPage.page_no}페이지`}
                  className="max-h-[calc(100vh-14rem)] w-auto max-w-full rounded-xl object-contain"
                />
              </div>
            </section>

            <aside className="rounded-2xl border border-white/10 bg-white/5 p-3">
              <div className="mb-3 flex items-center justify-between">
                <p className="text-sm font-semibold text-white">페이지 목록</p>
                <p className="text-xs text-white/45">
                  {viewer.view_mode === "rendered" ? "번역 이미지" : "원본 이미지"}
                </p>
              </div>
              <div className="grid max-h-[calc(100vh-14rem)] grid-cols-4 gap-2 overflow-y-auto pr-1">
                {viewer.items.map((page, index) => (
                  <button
                    key={`${page.mode}-${page.page_no}`}
                    type="button"
                    onClick={() => setCurrentIndex(index)}
                    className={`rounded-xl border px-2 py-3 text-sm font-semibold transition ${
                      index === currentIndex
                        ? "border-[#f2d19a] bg-[#fff2d8] text-[rgb(120,70,18)]"
                        : "border-white/10 bg-white/8 text-white/75 hover:bg-white/12"
                    }`}
                  >
                    {page.page_no}
                  </button>
                ))}
              </div>
            </aside>
          </div>
        ) : (
          <div className="flex flex-1 items-center justify-center rounded-2xl border border-white/10 bg-white/5 text-white/60">
            표시할 이미지가 없습니다.
          </div>
        )}
      </div>
    </main>
  );
}
