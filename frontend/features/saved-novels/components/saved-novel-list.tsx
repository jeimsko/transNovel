"use client";

import Link from "next/link";
import { useState } from "react";

import { notifyLibraryNovelsUpdated } from "../lib/library-novels-events";
import {
  downloadLibraryNovelRawBatch,
  downloadNextLibraryNovelEpisode,
  refreshLibraryNovelInfo,
  startLibraryNovelTranslationJob,
  stopLibraryNovelTranslationJob,
  translateNextLibraryNovelEpisode,
} from "../lib/request-library-novels";
import { useSavedNovels } from "../hooks/use-saved-novels";
import type { SavedNovelEntry } from "../types";

export function SavedNovelList() {
  const { novels, loading, error } = useSavedNovels();
  const [activeAction, setActiveAction] = useState<{
    ncode: string;
    kind:
      | "next"
      | "raw-10"
      | "raw-30"
      | "translate-next"
      | "translate-start"
      | "translate-stop"
      | "refresh";
  } | null>(null);
  const [actionMessage, setActionMessage] = useState<{
    ncode: string;
    text: string;
    tone: "normal" | "error";
  } | null>(null);
  const isAnyBusy = activeAction !== null;

  function describeActiveAction() {
    if (!activeAction) {
      return null;
    }

    switch (activeAction.kind) {
      case "refresh":
        return "소설 정보 업데이트 중입니다.";
      case "next":
        return "다음 회차를 다운로드하고 번역 중입니다.";
      case "raw-10":
      case "raw-30":
        return "원문을 다운로드 중입니다.";
      case "translate-next":
        return "다음 회차를 번역 중입니다.";
      case "translate-start":
        return "자동 번역 작업을 시작하는 중입니다.";
      case "translate-stop":
        return "자동 번역 중지 요청을 보내는 중입니다.";
      default:
        return "작업을 처리 중입니다.";
    }
  }

  const activeNovel = activeAction
    ? novels.find((novel) => novel.ncode === activeAction.ncode) ?? null
    : null;
  const activeActionDescription = describeActiveAction();
  const activeTranslationJobNovel =
    novels.find((novel) =>
      novel.translation_job
        ? ["running", "stopping"].includes(novel.translation_job.status)
        : false
    ) ?? null;
  const isTranslationJobRunning = activeTranslationJobNovel !== null;

  function isNovelComplete(novel: SavedNovelEntry) {
    return (
      novel.total_episode_count !== null &&
      novel.raw_downloaded_episode_count >= novel.total_episode_count
    );
  }

  function hasUntranslatedEpisodes(novel: SavedNovelEntry) {
    return novel.raw_downloaded_episode_count > novel.translated_episode_count;
  }

  async function refreshNovelAndNotify(ncode: string) {
    const response = await refreshLibraryNovelInfo(ncode);
    notifyLibraryNovelsUpdated();
    return response;
  }

  async function refreshIfNeededBeforeDownload(novel: SavedNovelEntry) {
    if (!isNovelComplete(novel)) {
      return novel;
    }

    const response = await refreshNovelAndNotify(novel.ncode);
    if (isNovelComplete(response.novel)) {
      setActionMessage({
        ncode: novel.ncode,
        tone: "normal",
        text: `정보 업데이트 완료 · 원문 ${response.novel.raw_downloaded_episode_count}/${response.novel.total_episode_count ?? "?"}편`,
      });
      return null;
    }

    return response.novel;
  }

  async function handleRefreshInfo(ncode: string) {
    setActiveAction({
      ncode,
      kind: "refresh",
    });
    setActionMessage(null);

    try {
      const response = await refreshNovelAndNotify(ncode);
      setActionMessage({
        ncode,
        tone: "normal",
        text: `정보 업데이트 완료 · 총 ${response.novel.total_episode_count ?? "?"}편`,
      });
    } catch (caughtError) {
      setActionMessage({
        ncode,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "소설 정보 업데이트에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleDownloadNext(novel: SavedNovelEntry) {
    setActiveAction({
      ncode: novel.ncode,
      kind: "next",
    });
    setActionMessage(null);

    try {
      const readyNovel = await refreshIfNeededBeforeDownload(novel);
      if (!readyNovel) {
        return;
      }

      const response = await downloadNextLibraryNovelEpisode(readyNovel.ncode);
      notifyLibraryNovelsUpdated();
      setActionMessage({
        ncode: readyNovel.ncode,
        tone: "normal",
        text: `${response.episode.episode_no}편 다운로드 완료`,
      });
    } catch (caughtError) {
      setActionMessage({
        ncode: novel.ncode,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "다음 회차 다운로드에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleDownloadRawBatch(novel: SavedNovelEntry, episodeCount: number) {
    setActiveAction({
      ncode: novel.ncode,
      kind: episodeCount === 30 ? "raw-30" : "raw-10",
    });
    setActionMessage(null);

    try {
      const readyNovel = await refreshIfNeededBeforeDownload(novel);
      if (!readyNovel) {
        return;
      }

      const response = await downloadLibraryNovelRawBatch(readyNovel.ncode, episodeCount);
      const firstEpisode = response.episodes[0];
      const lastEpisode = response.episodes[response.episodes.length - 1];
      const rangeText =
        firstEpisode && lastEpisode
          ? ` (${firstEpisode.episode_no}~${lastEpisode.episode_no}편)`
          : "";
      const stoppedReason = response.stopped_reason
        ? ` · 중단: ${response.stopped_reason}`
        : "";

      notifyLibraryNovelsUpdated();
      setActionMessage({
        ncode: readyNovel.ncode,
        tone: "normal",
        text:
          response.downloaded_episode_count > 0
            ? `원문 ${response.downloaded_episode_count}편 다운로드 완료${rangeText}${stoppedReason}`
            : response.stopped_reason || "원문을 다운로드하지 못했습니다.",
      });
    } catch (caughtError) {
      setActionMessage({
        ncode: novel.ncode,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "원문 일괄 다운로드에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleTranslateNext(novel: SavedNovelEntry) {
    setActiveAction({
      ncode: novel.ncode,
      kind: "translate-next",
    });
    setActionMessage(null);

    try {
      const response = await translateNextLibraryNovelEpisode(novel.ncode);
      notifyLibraryNovelsUpdated();
      setActionMessage({
        ncode: novel.ncode,
        tone: "normal",
        text: `${response.episode.episode_no}편 번역 완료`,
      });
    } catch (caughtError) {
      setActionMessage({
        ncode: novel.ncode,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "다음 회차 번역에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleStartTranslateJob(novel: SavedNovelEntry) {
    setActiveAction({
      ncode: novel.ncode,
      kind: "translate-start",
    });
    setActionMessage(null);

    try {
      const response = await startLibraryNovelTranslationJob(novel.ncode);
      notifyLibraryNovelsUpdated();
      setActionMessage({
        ncode: novel.ncode,
        tone: "normal",
        text: `자동 번역 시작 · ${response.planned_episode_count}편 대상`,
      });
    } catch (caughtError) {
      setActionMessage({
        ncode: novel.ncode,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "자동 번역 시작에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleStopTranslateJob(novel: SavedNovelEntry) {
    setActiveAction({
      ncode: novel.ncode,
      kind: "translate-stop",
    });
    setActionMessage(null);

    try {
      const response = await stopLibraryNovelTranslationJob(novel.ncode);
      notifyLibraryNovelsUpdated();
      setActionMessage({
        ncode: novel.ncode,
        tone: "normal",
        text: response.stopped_reason || "자동 번역 중지 요청을 보냈습니다.",
      });
    } catch (caughtError) {
      setActionMessage({
        ncode: novel.ncode,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "자동 번역 중지에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  if (loading) {
    return (
      <section className="mt-6 w-full max-w-5xl rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-5 shadow-[0_24px_70px_rgba(44,31,22,0.08)] backdrop-blur">
        <p className="text-sm text-[var(--muted)]">소설 리스트를 불러오는 중입니다.</p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="mt-6 w-full max-w-5xl rounded-[1.8rem] border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] p-5 shadow-[0_24px_70px_rgba(44,31,22,0.08)] backdrop-blur">
        <p className="text-sm text-[rgb(116,40,17)]">{error}</p>
      </section>
    );
  }

  if (!novels.length) {
    return null;
  }

  return (
    <>
      <section className="mt-6 w-full max-w-5xl rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-5 shadow-[0_24px_70px_rgba(44,31,22,0.08)] backdrop-blur">
      <div className="space-y-2">
        <p className="text-xs font-semibold tracking-[0.22em] text-[var(--accent-strong)] uppercase">
          Novel List
        </p>
        <h2 className="text-xl font-semibold text-[var(--foreground)]">
          선택한 소설 리스트
        </h2>
        <p className="text-sm leading-6 text-[var(--muted)]">
          MariaDB의 소설 정보 테이블 기준으로 저장된 작품 목록입니다.
        </p>
        {activeTranslationJobNovel?.translation_job ? (
          <p className="text-sm font-semibold text-[var(--accent-strong)]">
            자동 번역 진행 중 ·{" "}
            {activeTranslationJobNovel.translated_title_ko ||
              activeTranslationJobNovel.selected_candidate ||
              activeTranslationJobNovel.title}
            {activeTranslationJobNovel.translation_job.current_episode_no
              ? ` · 현재 ${activeTranslationJobNovel.translation_job.current_episode_no}편`
              : ""}
          </p>
        ) : null}
      </div>

      <div className="mt-4 grid gap-3">
        {novels.map((novel) => {
          const isComplete = isNovelComplete(novel);
          const canTranslate = hasUntranslatedEpisodes(novel);
          const isCurrentJobRunning =
            novel.translation_job !== null &&
            ["running", "stopping"].includes(novel.translation_job.status);
          const disableMutationButtons =
            activeAction !== null ||
            isTranslationJobRunning ||
            isCurrentJobRunning;

          return (
            <article
              key={novel.ncode}
              className="rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4"
            >
              <div className="space-y-2">
                <p className="text-2xl font-semibold leading-8 text-[var(--foreground)]">
                  {novel.translated_title_ko || novel.selected_candidate || novel.title}
                </p>
                <p className="text-sm text-[var(--muted)]">{novel.title}</p>
                <p className="text-sm text-[var(--muted)]">
                  {novel.ncode} · {novel.writer_ko || novel.writer || "작가 미상"}
                </p>
                <div className="flex flex-wrap items-center gap-3">
                  <p className="text-sm text-[var(--muted)]">
                    원문 {novel.raw_downloaded_episode_count}/
                    {novel.total_episode_count ?? "?"}편 · 번역{" "}
                    {novel.translated_episode_count}/{novel.raw_downloaded_episode_count}편
                    {novel.latest_downloaded_episode_no
                      ? ` · 최근 ${novel.latest_downloaded_episode_no}편`
                      : ""}
                  </p>
                  <Link
                    href={`/novels/${novel.ncode}`}
                    aria-disabled={isAnyBusy}
                    className={`rounded-full border border-[var(--line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] ${
                      isAnyBusy ? "pointer-events-none opacity-60" : ""
                    }`}
                  >
                    소설 보기
                  </Link>
                  <button
                    type="button"
                    onClick={() => void handleRefreshInfo(novel.ncode)}
                    disabled={disableMutationButtons}
                    className="rounded-full border border-[var(--line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {activeAction?.ncode === novel.ncode && activeAction.kind === "refresh"
                      ? "업데이트 중..."
                      : "정보 업데이트"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDownloadNext(novel)}
                    disabled={disableMutationButtons}
                    className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {activeAction?.ncode === novel.ncode && activeAction.kind === "next"
                      ? "다운로드/번역 중..."
                      : isComplete
                        ? "최신 확인 후 다운로드"
                        : "다음 1편 다운로드"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDownloadRawBatch(novel, 10)}
                    disabled={disableMutationButtons}
                    className="rounded-full border border-[var(--line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {activeAction?.ncode === novel.ncode && activeAction.kind === "raw-10"
                      ? "원문 받는 중..."
                      : "원문 10편 받기"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDownloadRawBatch(novel, 30)}
                    disabled={disableMutationButtons}
                    className="rounded-full border border-[var(--line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {activeAction?.ncode === novel.ncode && activeAction.kind === "raw-30"
                      ? "원문 받는 중..."
                      : "원문 30편 받기"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleTranslateNext(novel)}
                    disabled={disableMutationButtons || !canTranslate}
                    className="rounded-full border border-[var(--line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {activeAction?.ncode === novel.ncode &&
                    activeAction.kind === "translate-next"
                      ? "번역 중..."
                      : canTranslate
                        ? "다음 1편 번역"
                        : novel.raw_downloaded_episode_count > 0
                          ? "번역 완료"
                          : "번역할 원문 없음"}
                  </button>
                  {isCurrentJobRunning ? (
                    <button
                      type="button"
                      onClick={() => void handleStopTranslateJob(novel)}
                      disabled={activeAction !== null}
                      className="rounded-full border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] px-4 py-2 text-xs font-semibold text-[rgb(116,40,17)] transition hover:bg-[rgba(179,64,31,0.14)] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {activeAction?.ncode === novel.ncode &&
                      activeAction.kind === "translate-stop"
                        ? "중지 요청 중..."
                        : "자동 번역 중지"}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => void handleStartTranslateJob(novel)}
                      disabled={activeAction !== null || isTranslationJobRunning || !canTranslate}
                      className="rounded-full border border-[var(--line)] bg-white px-4 py-2 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {activeAction?.ncode === novel.ncode &&
                      activeAction.kind === "translate-start"
                        ? "자동 번역 시작 중..."
                        : canTranslate
                          ? "자동 번역 시작"
                          : "번역할 원문 없음"}
                    </button>
                  )}
                </div>
              </div>

              {novel.translation_job ? (
                <p className="mt-3 text-sm text-[var(--muted)]">
                  자동 번역 {novel.translation_job.status} · 완료{" "}
                  {novel.translation_job.translated_episode_count}/
                  {novel.translation_job.planned_episode_count}편
                  {novel.translation_job.failed_episode_count > 0
                    ? ` · 실패 ${novel.translation_job.failed_episode_count}편`
                    : ""}
                  {novel.translation_job.current_episode_no
                    ? ` · 현재 ${novel.translation_job.current_episode_no}편`
                    : ""}
                  {novel.translation_job.last_error
                    ? ` · 최근 오류 ${novel.translation_job.last_error}`
                    : ""}
                </p>
              ) : null}

              {actionMessage?.ncode === novel.ncode ? (
                <p
                  className={`mt-3 text-sm ${
                    actionMessage.tone === "error"
                      ? "text-[rgb(116,40,17)]"
                      : "text-[var(--accent-strong)]"
                  }`}
                >
                  {actionMessage.text}
                </p>
              ) : null}

              <div className="mt-3 flex flex-wrap gap-2 text-xs text-[var(--muted)]">
                {novel.selected_candidate ? (
                  <span className="rounded-full border border-[var(--line)] px-3 py-1">
                    한글 후보 {novel.selected_candidate}
                  </span>
                ) : null}
                {novel.selected_jp_candidate ? (
                  <span className="rounded-full border border-[var(--line)] px-3 py-1">
                    일본어 검색어 {novel.selected_jp_candidate}
                  </span>
                ) : null}
                {novel.selected_jp_candidate_kind ? (
                  <span className="rounded-full border border-[var(--line)] px-3 py-1">
                    {novel.selected_jp_candidate_kind === "title"
                      ? "제목 후보"
                      : novel.selected_jp_candidate_kind === "romaji"
                        ? "로마지 후보"
                        : "키워드 후보"}
                  </span>
                ) : null}
              </div>
            </article>
          );
        })}
      </div>
      </section>

      {activeAction ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[rgba(34,26,20,0.36)] backdrop-blur-sm">
          <div className="mx-4 w-full max-w-md rounded-[1.6rem] border border-[var(--line)] bg-white px-6 py-6 text-center shadow-[0_24px_70px_rgba(44,31,22,0.18)]">
            <div className="mx-auto h-12 w-12 animate-spin rounded-full border-[3px] border-[rgba(197,116,43,0.2)] border-t-[var(--accent-strong)]" />
            <p className="mt-4 text-lg font-semibold text-[var(--foreground)]">
              작업 진행 중
            </p>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              {activeActionDescription}
            </p>
            {activeNovel ? (
              <p className="mt-2 text-sm font-semibold text-[var(--accent-strong)]">
                {activeNovel.translated_title_ko ||
                  activeNovel.selected_candidate ||
                  activeNovel.title}
              </p>
            ) : null}
            <p className="mt-3 text-xs text-[var(--muted)]">
              작업이 끝날 때까지 다른 버튼은 잠시 막아둡니다.
            </p>
          </div>
        </div>
      ) : null}
    </>
  );
}
