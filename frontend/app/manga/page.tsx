"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { JpTitleCandidateSelector } from "@/features/jp-title-candidates";
import { LIBRARY_MANGAS_UPDATED_EVENT } from "@/features/saved-mangas/lib/library-mangas-events";
import {
  deleteLibraryManga,
  downloadLibraryMangaEpisodeById,
  downloadNextLibraryMangaEpisode,
  fetchLibraryMangaMacMiniSyncStatus,
  fetchLibraryMangaHealthCheck,
  fetchLibraryMangaEpisodeOcrTranslationStatus,
  fetchLibraryMangaEpisodes,
  fetchLibraryMangaOcrJobs,
  fetchLibraryMangas,
  prepareLibraryMangaEpisodeOcr,
  refreshLibraryMangaEpisodes,
  renderLibraryMangaEpisodeTranslated,
  runLibraryMangaEpisodeOcr,
  skipLibraryMangaEpisodeById,
  startLibraryMangaOcrJob,
  stopLibraryMangaOcrJob,
  syncLibraryMangaMacMini,
  syncLibraryMangaStorage,
  translateLibraryMangaEpisodeOcr,
  translateLibraryMangaEpisodeOcrWithDeepSeekWeb,
  translateLibraryMangaEpisodeOcrWithDeepSeekWeb2,
  translateLibraryMangaEpisodeOcrWithFreeLlm,
  unskipLibraryMangaEpisodeById,
  updateLibraryMangaTitle,
} from "@/features/saved-mangas/lib/request-library-mangas";
import type {
  LibraryMangaCheckEpisodeItem,
  LibraryMangaHealthCheck,
  LibraryMangaEpisodeOcrTranslationStatus,
  MangaOcrBatchJobStage,
  MangaOcrBatchJobStatus,
  MacMiniSyncProgress,
  SavedMangaEntry,
  SavedMangaEpisode,
} from "@/features/saved-mangas/types";

type ActiveAction = {
  mangaId: string;
  kind:
    | "title"
    | "delete"
    | "sync"
    | "macmini-sync"
    | "refresh"
    | "next"
    | "all"
    | "ocr-all"
    | "ocr-run-all"
    | "render-all";
} | null;

type OcrLane = 1 | 2;

type ActionMessage = {
  mangaId: string;
  text: string;
  tone: "normal" | "error";
} | null;

type DownloadProgress = {
  mangaId: string;
  total: number;
  completed: number;
  currentEpisodeNo: number | null;
} | null;

type OcrPrepareProgress = {
  jobKey: string;
  mangaId: string;
  lane: OcrLane;
  status: string;
  total: number;
  completed: number;
  currentEpisodeNo: number | null;
} | null;

type OcrRunProgress = {
  jobKey: string;
  mangaId: string;
  lane: OcrLane;
  status: string;
  total: number;
  completed: number;
  currentEpisodeNo: number | null;
} | null;

type TranslationMode = "local" | "free-llm" | "deepseek-web" | "deepseek-web-2";

type TranslationBatchJob = {
  jobKey: string;
  mangaId: string;
  mode: TranslationMode;
  total: number;
  completed: number;
  currentEpisodeNo: number | null;
  currentBlockCompleted: number | null;
  currentBlockTotal: number | null;
  currentChunkIndex: number | null;
  currentChunkTotal: number | null;
  currentChunkBlockCount: number | null;
  passthroughBlockCount: number;
  retryCount: number;
  lastRetryMessage: string | null;
  lastError: string | null;
};

type RenderProgress = {
  mangaId: string;
  total: number;
  completed: number;
  currentEpisodeNo: number | null;
} | null;

const OCR_LANES: OcrLane[] = [1, 2];
const MANGA_PAGE_SIZE_OPTIONS = [12, 24, 48] as const;
const DEFAULT_MANGA_PAGE_SIZE = MANGA_PAGE_SIZE_OPTIONS[0];

type MangaPipelineStageSummary = {
  label: string;
  shortLabel: string;
  completed: number;
  total: number;
};

type MangaTranslationProgressSummary = {
  startedEpisodes: number;
  partialEpisodes: number;
  completedEpisodes: number;
  remainingEpisodes: number;
  latestEpisodeNo: number | null;
  latestTranslatedCount: number;
  latestRecognizedCount: number;
};

type PaginationItem = number | string;

function isSkippedEpisode(episode: SavedMangaEpisode) {
  return episode.status === "skipped";
}

function isEpisodeOcrPrepareComplete(episode: SavedMangaEpisode) {
  return (
    episode.status === "downloaded" &&
    episode.ocr_page_count > 0 &&
    episode.ocr_status !== "error"
  );
}

function buildMangaPipelineStageSummaries(
  manga: SavedMangaEntry,
  episodes: SavedMangaEpisode[] | undefined
): MangaPipelineStageSummary[] {
  const activeEpisodes = episodes?.filter((episode) => !isSkippedEpisode(episode));
  const total = activeEpisodes?.length ?? Math.max((manga.total_episodes ?? 0) - (manga.skipped_episodes ?? 0), 0);
  const downloaded = activeEpisodes
    ? activeEpisodes.filter((episode) => episode.status === "downloaded").length
    : manga.downloaded_episodes;
  const prepared = activeEpisodes
    ? activeEpisodes.filter((episode) => isEpisodeOcrPrepareComplete(episode)).length
    : 0;
  const recognized = activeEpisodes
    ? activeEpisodes.filter((episode) => episode.ocr_status === "recognized").length
    : 0;
  const translated = activeEpisodes
    ? activeEpisodes.filter(
        (episode) =>
          episode.translation_status === "translated" ||
          (episode.ocr_status === "recognized" && episode.recognized_block_count <= 0)
      ).length
    : 0;
  const rendered = activeEpisodes
    ? activeEpisodes.filter((episode) => episode.render_status === "rendered").length
    : 0;

  return [
    { label: "이미지", shortLabel: "다운", completed: downloaded, total },
    { label: "OCR 준비", shortLabel: "준비", completed: prepared, total },
    { label: "OCR 판독", shortLabel: "판독", completed: recognized, total },
    { label: "번역", shortLabel: "번역", completed: translated, total },
    { label: "최종 이미지", shortLabel: "최종", completed: rendered, total },
  ];
}

function getPipelineStageClassName(completed: number, total: number) {
  if (total > 0 && completed >= total) {
    return "border-[rgba(53,108,77,0.32)] bg-[rgb(237,247,241)] text-[rgb(37,86,60)]";
  }

  if (completed > 0) {
    return "border-[rgba(191,135,35,0.28)] bg-[rgb(255,247,224)] text-[rgb(128,85,14)]";
  }

  return "border-[var(--line)] bg-white text-[var(--muted)]";
}

function buildMangaTranslationProgressSummary(
  episodes: SavedMangaEpisode[] | undefined
): MangaTranslationProgressSummary | null {
  const activeEpisodes = episodes?.filter((episode) => !isSkippedEpisode(episode)) ?? [];
  if (!activeEpisodes.length) {
    return null;
  }

  const startedEpisodes = activeEpisodes.filter((episode) => episode.translated_block_count > 0);
  if (!startedEpisodes.length) {
    return null;
  }

  const partialEpisodes = startedEpisodes.filter(
    (episode) => episode.translated_block_count < episode.recognized_block_count
  );
  const latestEpisode =
    [...(partialEpisodes.length ? partialEpisodes : startedEpisodes)].sort(
      (left, right) => right.episode_no - left.episode_no
    )[0] ?? null;

  return {
    startedEpisodes: startedEpisodes.length,
    partialEpisodes: partialEpisodes.length,
    completedEpisodes: startedEpisodes.length - partialEpisodes.length,
    remainingEpisodes: activeEpisodes.filter(
      (episode) =>
        episode.recognized_block_count > 0 &&
        episode.translated_block_count < episode.recognized_block_count
    ).length,
    latestEpisodeNo: latestEpisode?.episode_no ?? null,
    latestTranslatedCount: latestEpisode?.translated_block_count ?? 0,
    latestRecognizedCount: latestEpisode?.recognized_block_count ?? 0,
  };
}

const FORCED_KOREAN_TITLE_BY_PREFIX: Array<[prefix: string, title: string]> = [
  [
    "Yuusha Party wo Oidasareta Kiyoubinbou",
    "용사 파티에서 쫓겨난 다재무능",
  ],
];

function resolveForcedKoreanTitle(title: string) {
  return (
    FORCED_KOREAN_TITLE_BY_PREFIX.find(([prefix]) => title.startsWith(prefix))?.[1] ??
    null
  );
}

function formatEpisodeRanges(items: LibraryMangaCheckEpisodeItem[]) {
  const episodeNos = Array.from(new Set(items.map((item) => item.episode_no))).sort(
    (left, right) => left - right
  );
  if (!episodeNos.length) {
    return "없음";
  }

  const parts: string[] = [];
  let start = episodeNos[0];
  let end = episodeNos[0];

  for (let index = 1; index < episodeNos.length; index += 1) {
    const current = episodeNos[index];
    if (current === end + 1) {
      end = current;
      continue;
    }

    parts.push(start === end ? `${start}` : `${start}-${end}`);
    start = end = current;
  }

  parts.push(start === end ? `${start}` : `${start}-${end}`);
  return parts.join(", ");
}

function formatCheckDetailItems(items: LibraryMangaCheckEpisodeItem[]) {
  if (!items.length) {
    return "문제 없음";
  }

  const preview = items
    .slice(0, 8)
    .map((item) => `${item.episode_no}화(${item.actual_count}/${item.expected_count})`)
    .join(", ");

  if (items.length <= 8) {
    return preview;
  }

  return `${preview} 외 ${items.length - 8}화`;
}

function hasEpisodeOcrPageMismatch(episode: SavedMangaEpisode) {
  return (
    episode.image_count > 0 &&
    episode.ocr_page_count > 0 &&
    episode.ocr_page_count !== episode.image_count
  );
}

function getTranslationJobKey(mangaId: string, mode: TranslationMode) {
  return `${mangaId}:${mode}`;
}

function getTranslationModeLabel(mode: TranslationMode) {
  switch (mode) {
    case "free-llm":
      return "무료 LLM 번역";
    case "deepseek-web":
      return "딥시크1 번역";
    case "deepseek-web-2":
      return "딥시크2 번역";
    default:
      return "전체 번역";
  }
}

function getTranslationModeShortLabel(mode: TranslationMode) {
  switch (mode) {
    case "free-llm":
      return "무료LLM";
    case "deepseek-web":
      return "딥시크1";
    case "deepseek-web-2":
      return "딥시크2";
    default:
      return "번역";
  }
}

function getTranslationJobProgressPercent(job: TranslationBatchJob) {
  return job.total > 0 ? Math.min((job.completed / job.total) * 100, 100) : 0;
}

function formatMacMiniSyncProgress(progress: MacMiniSyncProgress | null): string | null {
  if (!progress || !progress.status) {
    return null;
  }

  if (progress.stage === "db") {
    const total = progress.total_tables ?? 0;
    const done = progress.done_tables ?? 0;
    const tableText = progress.current_table ? ` · ${progress.current_table}` : "";
    const stateText =
      progress.status === "completed"
        ? "완료"
        : progress.status === "failed"
          ? "실패"
          : `${done}/${total}`;
    return `맥미니 DB ${stateText}${tableText}`;
  }

  if (progress.stage === "storage") {
    const total = progress.overall_total_files ?? 0;
    const done = progress.overall_transferred_files ?? 0;
    const substage =
      progress.substage === "rendered"
        ? "렌더"
        : progress.substage === "manga"
          ? "원본"
          : null;
    const subText = substage ? ` · ${substage}` : "";
    const stateText =
      progress.status === "completed"
        ? "완료"
        : progress.status === "failed"
          ? "실패"
          : `${done}/${total}`;
    return `맥미니 스토리지 ${stateText}${subText}`;
  }

  return null;
}

function formatTranslationJobButtonLabel(job: TranslationBatchJob | null, mode: TranslationMode) {
  const baseLabel = getTranslationModeShortLabel(mode);
  if (!job) {
    return mode === "local" ? "번역 남은 전체" : `${baseLabel} 번역`;
  }

  const episodeText = job.currentEpisodeNo !== null ? ` · ${job.currentEpisodeNo}화` : "";
  return `${baseLabel} ${job.completed}/${job.total}${episodeText}`;
}

function getOcrStageLabel(stage: MangaOcrBatchJobStage) {
  return stage === "prepare" ? "준비" : "판독";
}

function buildOcrBatchStartFeedback(
  stage: MangaOcrBatchJobStage,
  caughtError: unknown
): { tone: "normal" | "error"; text: string } {
  const fallbackText =
    stage === "prepare"
      ? "만화 OCR 준비 job 시작에 실패했습니다."
      : "만화 OCR 판독 job 시작에 실패했습니다.";
  const message = caughtError instanceof Error ? caughtError.message : fallbackText;

  if (message.includes("OCR 준비가 필요한 다운로드 회차가 없습니다.")) {
    return {
      tone: "normal",
      text: "이미 최신 상태입니다. 남은 OCR 준비 회차가 없습니다.",
    };
  }

  if (message.includes("OCR 판독이 필요한 준비 완료 회차가 없습니다.")) {
    return {
      tone: "normal",
      text: "이미 최신 상태입니다. 남은 OCR 판독 회차가 없습니다.",
    };
  }

  if (
    message.includes("이미 실행 중입니다.") ||
    message.includes("이미 진행 중입니다.") ||
    message.includes("lane이 이미")
  ) {
    return {
      tone: "normal",
      text: message,
    };
  }

  return {
    tone: "error",
    text: message,
  };
}

function buildPaginationItems(totalPages: number, currentPage: number): PaginationItem[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  const pages = new Set<number>([1, totalPages, currentPage, currentPage - 1, currentPage + 1]);

  if (currentPage <= 3) {
    pages.add(2);
    pages.add(3);
    pages.add(4);
  }

  if (currentPage >= totalPages - 2) {
    pages.add(totalPages - 1);
    pages.add(totalPages - 2);
    pages.add(totalPages - 3);
  }

  const sortedPages = Array.from(pages)
    .filter((page) => page >= 1 && page <= totalPages)
    .sort((left, right) => left - right);

  const items: PaginationItem[] = [];
  for (let index = 0; index < sortedPages.length; index += 1) {
    const page = sortedPages[index];
    const previousPage = index > 0 ? sortedPages[index - 1] : null;
    if (previousPage !== null && page - previousPage > 1) {
      items.push(`ellipsis-${previousPage}-${page}`);
    }
    items.push(page);
  }

  return items;
}

export default function MangaPage() {
  const router = useRouter();
  const [mangas, setMangas] = useState<SavedMangaEntry[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(DEFAULT_MANGA_PAGE_SIZE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeAction, setActiveAction] = useState<ActiveAction>(null);
  const [actionMessage, setActionMessage] = useState<ActionMessage>(null);
  const [downloadProgress, setDownloadProgress] = useState<DownloadProgress>(null);
  const [expandedMangaIds, setExpandedMangaIds] = useState<string[]>([]);
  const [episodesByMangaId, setEpisodesByMangaId] = useState<Record<string, SavedMangaEpisode[]>>(
    {}
  );
  const [episodeLoadingByMangaId, setEpisodeLoadingByMangaId] = useState<
    Record<string, boolean>
  >({});
  const [episodeErrorByMangaId, setEpisodeErrorByMangaId] = useState<
    Record<string, string | null>
  >({});
  const [helpOpenMangaIds, setHelpOpenMangaIds] = useState<string[]>([]);
  const [healthByMangaId, setHealthByMangaId] = useState<
    Record<string, LibraryMangaHealthCheck | undefined>
  >({});
  const [healthLoadingByMangaId, setHealthLoadingByMangaId] = useState<
    Record<string, boolean>
  >({});
  const [healthErrorByMangaId, setHealthErrorByMangaId] = useState<
    Record<string, string | null>
  >({});
  const [editingTitleMangaId, setEditingTitleMangaId] = useState<string | null>(null);
  const [editingTitleValue, setEditingTitleValue] = useState("");
  const [editingTitleKoValue, setEditingTitleKoValue] = useState("");
  const [preparingEpisodeId, setPreparingEpisodeId] = useState<number | null>(null);
  const [runningEpisodeId, setRunningEpisodeId] = useState<number | null>(null);
  const [translatingEpisodeId, setTranslatingEpisodeId] = useState<number | null>(null);
  const [renderingEpisodeId, setRenderingEpisodeId] = useState<number | null>(null);
  const [downloadingEpisodeId, setDownloadingEpisodeId] = useState<number | null>(null);
  const [skippingEpisodeId, setSkippingEpisodeId] = useState<number | null>(null);
  const [ocrPrepareProgress, setOcrPrepareProgress] = useState<OcrPrepareProgress>(null);
  const [ocrRunProgress, setOcrRunProgress] = useState<OcrRunProgress>(null);
  const [ocrPrepareProgressByLane, setOcrPrepareProgressByLane] = useState<
    Record<OcrLane, OcrPrepareProgress>
  >({
    1: null,
    2: null,
  });
  const [ocrRunProgressByLane, setOcrRunProgressByLane] = useState<
    Record<OcrLane, OcrRunProgress>
  >({
    1: null,
    2: null,
  });
  const [translationJobsByKey, setTranslationJobsByKey] = useState<
    Record<string, TranslationBatchJob>
  >({});
  const [renderProgress, setRenderProgress] = useState<RenderProgress>(null);
  const [ocrBatchJobsByKey, setOcrBatchJobsByKey] = useState<Record<string, MangaOcrBatchJobStatus>>(
    {}
  );
  const [ocrBatchJobsLoaded, setOcrBatchJobsLoaded] = useState(false);
  const ocrBatchJobsRef = useRef<Record<string, MangaOcrBatchJobStatus>>({});
  const [macMiniSyncStatusByMangaId, setMacMiniSyncStatusByMangaId] = useState<
    Record<string, MacMiniSyncProgress | null>
  >({});
  const episodesByMangaIdRef = useRef<Record<string, SavedMangaEpisode[]>>({});
  const episodeLoadingByMangaIdRef = useRef<Record<string, boolean>>({});
  const totalPages = Math.max(1, Math.ceil(mangas.length / pageSize));
  const safeCurrentPage = Math.min(currentPage, totalPages);
  const pageStartIndex = (safeCurrentPage - 1) * pageSize;
  const pagedMangas = mangas.slice(pageStartIndex, pageStartIndex + pageSize);
  const pagedMangaIds = pagedMangas.map((manga) => manga.manga_id);
  const pagedMangaIdsKey = pagedMangaIds.join(",");
  const paginationItems = buildPaginationItems(totalPages, safeCurrentPage);

  async function loadMangas(showLoading = true) {
    if (showLoading) {
      setLoading(true);
    }

    try {
      const items = await fetchLibraryMangas();
      setMangas(items);
      setError(null);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "만화 리스트를 불러오지 못했습니다."
      );
    } finally {
      if (showLoading) {
        setLoading(false);
      }
    }
  }

  function clearMangaLocalState(mangaId: string) {
    setExpandedMangaIds((current) => current.filter((item) => item !== mangaId));
    setHelpOpenMangaIds((current) => current.filter((item) => item !== mangaId));
    setEpisodesByMangaId((current) => {
      const next = { ...current };
      delete next[mangaId];
      return next;
    });
    setEpisodeLoadingByMangaId((current) => {
      const next = { ...current };
      delete next[mangaId];
      return next;
    });
    setEpisodeErrorByMangaId((current) => {
      const next = { ...current };
      delete next[mangaId];
      return next;
    });
    setHealthByMangaId((current) => {
      const next = { ...current };
      delete next[mangaId];
      return next;
    });
    setHealthLoadingByMangaId((current) => {
      const next = { ...current };
      delete next[mangaId];
      return next;
    });
    setHealthErrorByMangaId((current) => {
      const next = { ...current };
      delete next[mangaId];
      return next;
    });
  }

  function startTitleEdit(manga: SavedMangaEntry, displayTitle: string) {
    setEditingTitleMangaId(manga.manga_id);
    setEditingTitleValue(manga.title || "");
    setEditingTitleKoValue(manga.title_ko || displayTitle || "");
    setActionMessage(null);
  }

  function cancelTitleEdit() {
    setEditingTitleMangaId(null);
    setEditingTitleValue("");
    setEditingTitleKoValue("");
  }

  function moveToPage(page: number) {
    const nextPage = Math.max(1, Math.min(page, totalPages));
    setCurrentPage(nextPage);
    if (typeof window !== "undefined") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function handlePageSizeChange(nextPageSize: number) {
    const currentFirstItemIndex = (safeCurrentPage - 1) * pageSize;
    const normalizedPageSize = MANGA_PAGE_SIZE_OPTIONS.some(
      (option) => option === nextPageSize
    )
      ? nextPageSize
      : DEFAULT_MANGA_PAGE_SIZE;
    setPageSize(normalizedPageSize);
    setCurrentPage(Math.floor(currentFirstItemIndex / normalizedPageSize) + 1);
  }

  async function ensureEpisodesLoaded(
    mangaId: string,
    forceRefresh = false,
    showLoading = true
  ) {
    const existing = episodesByMangaId[mangaId];
    if (!forceRefresh && existing) {
      return existing;
    }

    if (showLoading) {
      setEpisodeLoadingByMangaId((current) => ({
        ...current,
        [mangaId]: true,
      }));
      setEpisodeErrorByMangaId((current) => ({
        ...current,
        [mangaId]: null,
      }));
    }

    try {
      const items = await fetchLibraryMangaEpisodes(mangaId);
      setEpisodesByMangaId((current) => ({
        ...current,
        [mangaId]: items,
      }));
      return items;
    } catch (caughtError) {
      const message =
        caughtError instanceof Error
          ? caughtError.message
          : "회차 목록을 불러오지 못했습니다.";
      if (showLoading) {
        setEpisodeErrorByMangaId((current) => ({
          ...current,
          [mangaId]: message,
        }));
      }
      throw new Error(message);
    } finally {
      if (showLoading) {
        setEpisodeLoadingByMangaId((current) => ({
          ...current,
          [mangaId]: false,
        }));
      }
    }
  }

  async function loadEpisodes(mangaId: string, showLoading = true) {
    try {
      return await ensureEpisodesLoaded(mangaId, true, showLoading);
    } catch (caughtError) {
      return [];
    }
  }

  async function loadMangaHealthCheck(mangaId: string) {
    setHealthLoadingByMangaId((current) => ({
      ...current,
      [mangaId]: true,
    }));
    setHealthErrorByMangaId((current) => ({
      ...current,
      [mangaId]: null,
    }));

    try {
      const summary = await fetchLibraryMangaHealthCheck(mangaId);
      setHealthByMangaId((current) => ({
        ...current,
        [mangaId]: summary,
      }));
    } catch (caughtError) {
      setHealthErrorByMangaId((current) => ({
        ...current,
        [mangaId]:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 HELP 점검에 실패했습니다.",
      }));
    } finally {
      setHealthLoadingByMangaId((current) => ({
        ...current,
        [mangaId]: false,
      }));
    }
  }

  async function handleToggleHelp(mangaId: string) {
    const isOpen = helpOpenMangaIds.includes(mangaId);
    if (isOpen) {
      setHelpOpenMangaIds((current) => current.filter((item) => item !== mangaId));
      return;
    }

    setHelpOpenMangaIds((current) => [...current, mangaId]);
    if (!healthByMangaId[mangaId] && !healthLoadingByMangaId[mangaId]) {
      await loadMangaHealthCheck(mangaId);
    }
  }

  function updateTranslationJob(
    jobKey: string,
    updates: Partial<TranslationBatchJob>
  ) {
    setTranslationJobsByKey((current) => {
      const job = current[jobKey];
      if (!job) {
        return current;
      }

      return {
        ...current,
        [jobKey]: {
          ...job,
          ...updates,
        },
      };
    });
  }

  function updateMacMiniSyncStatus(mangaId: string, progress: MacMiniSyncProgress | null) {
    setMacMiniSyncStatusByMangaId((current) => ({
      ...current,
      [mangaId]: progress,
    }));
  }

  function startMacMiniSyncStatusPolling(
    mangaId: string,
    onProgress?: (progress: MacMiniSyncProgress | null) => void
  ) {
    let cancelled = false;

    async function pollOnce() {
      if (cancelled) {
        return;
      }
      try {
        const response = await fetchLibraryMangaMacMiniSyncStatus(mangaId);
        if (cancelled) {
          return;
        }
        const progress = response.progress ?? null;
        updateMacMiniSyncStatus(mangaId, progress);
        if (onProgress) {
          onProgress(progress);
        }
      } catch {
        // 상태 폴링 실패는 작업 자체를 막지 않도록 조용히 넘깁니다.
      }
    }

    void pollOnce();
    const intervalId = window.setInterval(() => void pollOnce(), 1500);
    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }

  function removeTranslationJob(jobKey: string) {
    setTranslationJobsByKey((current) => {
      if (!(jobKey in current)) {
        return current;
      }

      const next = { ...current };
      delete next[jobKey];
      return next;
    });
  }

  function syncOcrBatchJobs(items: MangaOcrBatchJobStatus[]) {
    const nextByKey = items.reduce<Record<string, MangaOcrBatchJobStatus>>((current, job) => {
      current[job.job_key] = job;
      return current;
    }, {});
    const nextPrepareByLane: Record<OcrLane, OcrPrepareProgress> = {
      1: null,
      2: null,
    };
    const nextRunByLane: Record<OcrLane, OcrRunProgress> = {
      1: null,
      2: null,
    };

    for (const job of items) {
      const lane: OcrLane = job.lane === 2 ? 2 : 1;
      const progress = {
        jobKey: job.job_key,
        mangaId: job.manga_id,
        lane,
        status: job.status,
        total: job.planned_episode_count,
        completed: job.completed_episode_count,
        currentEpisodeNo: job.current_episode_no,
      };

      if (job.stage === "prepare") {
        nextPrepareByLane[lane] = progress;
      } else if (job.stage === "run") {
        nextRunByLane[lane] = progress;
      }
    }

    ocrBatchJobsRef.current = nextByKey;
    setOcrBatchJobsByKey(nextByKey);
    setOcrPrepareProgressByLane(nextPrepareByLane);
    setOcrRunProgressByLane(nextRunByLane);
  }

  function upsertOcrBatchJob(job: MangaOcrBatchJobStatus) {
    const nextJobs = [
      ...Object.values(ocrBatchJobsRef.current).filter((current) => current.job_key !== job.job_key),
      job,
    ];
    syncOcrBatchJobs(nextJobs);
  }

  function applyTranslationStatusToProgress(
    jobKey: string,
    mangaId: string,
    overallTotal: number,
    overallCompleted: number,
    episodeNo: number,
    status: LibraryMangaEpisodeOcrTranslationStatus
  ) {
    updateTranslationJob(jobKey, {
      mangaId,
      total: overallTotal,
      completed: overallCompleted,
      currentEpisodeNo: episodeNo,
      currentBlockCompleted: status.completed_blocks,
      currentBlockTotal: status.total_blocks,
      currentChunkIndex: status.current_chunk_index || null,
      currentChunkTotal: status.total_chunks || null,
      currentChunkBlockCount: status.current_chunk_block_count || null,
      passthroughBlockCount: status.passthrough_block_count,
      retryCount: status.retry_count,
      lastRetryMessage: status.last_retry_message,
      lastError: status.last_error,
    });
  }

  function startTranslationStatusPolling(
    jobKey: string,
    mangaId: string,
    episodeId: number,
    episodeNo: number,
    overallTotal: number,
    overallCompleted: number
  ) {
    let cancelled = false;

    async function pollOnce() {
      if (cancelled) {
        return;
      }

      try {
        const status = await fetchLibraryMangaEpisodeOcrTranslationStatus(mangaId, episodeId);
        if (cancelled) {
          return;
        }

        applyTranslationStatusToProgress(
          jobKey,
          mangaId,
          overallTotal,
          overallCompleted,
          episodeNo,
          status
        );
      } catch {
        // 상태 폴링은 본 번역 요청을 막지 않도록 조용히 넘깁니다.
      }
    }

    void pollOnce();
    const intervalId = window.setInterval(() => {
      void pollOnce();
    }, 1200);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }

  useEffect(() => {
    void loadMangas();

    function handleLibraryMangasUpdated() {
      void loadMangas(false);
    }

    window.addEventListener(LIBRARY_MANGAS_UPDATED_EVENT, handleLibraryMangasUpdated);

    return () => {
      window.removeEventListener(
        LIBRARY_MANGAS_UPDATED_EVENT,
        handleLibraryMangasUpdated
      );
    };
  }, []);

  useEffect(() => {
    episodesByMangaIdRef.current = episodesByMangaId;
  }, [episodesByMangaId]);

  useEffect(() => {
    episodeLoadingByMangaIdRef.current = episodeLoadingByMangaId;
  }, [episodeLoadingByMangaId]);

  useEffect(() => {
    let cancelled = false;

    async function pollOcrBatchJobs() {
      try {
        const items = await fetchLibraryMangaOcrJobs();
        if (cancelled) {
          return;
        }

        const previousJobs = ocrBatchJobsRef.current;
        const nextByKey = items.reduce<Record<string, MangaOcrBatchJobStatus>>((current, job) => {
          current[job.job_key] = job;
          return current;
        }, {});
        const finishedMangaIds = Array.from(
          new Set(
            Object.values(previousJobs)
              .filter((job) => !(job.job_key in nextByKey))
              .map((job) => job.manga_id)
          )
        );

        syncOcrBatchJobs(items);
        setOcrBatchJobsLoaded(true);

        if (finishedMangaIds.length > 0) {
          void loadMangas(false);
          for (const mangaId of finishedMangaIds) {
            void loadEpisodes(mangaId, false);
          }
        }
      } catch {
        // OCR batch 상태 폴링 실패는 개별 작업을 막지 않도록 조용히 넘깁니다.
      }
    }

    void pollOcrBatchJobs();
    const intervalId = window.setInterval(() => {
      void pollOcrBatchJobs();
    }, 1500);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, []);

  useEffect(() => {
    if (currentPage !== safeCurrentPage) {
      setCurrentPage(safeCurrentPage);
    }
  }, [currentPage, safeCurrentPage]);

  useEffect(() => {
    const visibleMangaIds = pagedMangaIdsKey ? pagedMangaIdsKey.split(",") : [];
    if (!visibleMangaIds.length) {
      return;
    }

    let cancelled = false;
    const pendingMangaIds = visibleMangaIds.filter(
      (mangaId) => !episodesByMangaId[mangaId] && !episodeLoadingByMangaId[mangaId]
    );

    if (!pendingMangaIds.length) {
      return;
    }

    const workerCount = Math.min(3, pendingMangaIds.length);
    let nextIndex = 0;

    async function preloadWorker() {
      while (!cancelled) {
        const currentIndex = nextIndex;
        nextIndex += 1;
        if (currentIndex >= pendingMangaIds.length) {
          return;
        }

        try {
          await loadEpisodes(pendingMangaIds[currentIndex]);
        } catch {
          // 카드 상태 프리로드 실패는 개별 에피소드 로딩 시 다시 시도합니다.
        }
      }
    }

    for (let index = 0; index < workerCount; index += 1) {
      void preloadWorker();
    }

    return () => {
      cancelled = true;
    };
  }, [episodeLoadingByMangaId, episodesByMangaId, pagedMangaIdsKey]);

  useEffect(() => {
    const visibleMangaIds = pagedMangaIdsKey ? pagedMangaIdsKey.split(",") : [];
    if (!visibleMangaIds.length) {
      return;
    }

    const activeVisibleMangaIds = visibleMangaIds.filter((mangaId) =>
      Object.values(ocrBatchJobsByKey).some((job) => job.manga_id === mangaId)
    );
    if (!activeVisibleMangaIds.length) {
      return;
    }

    let cancelled = false;

    async function refreshVisibleActiveEpisodes() {
      for (const mangaId of activeVisibleMangaIds) {
        if (cancelled || episodeLoadingByMangaId[mangaId]) {
          continue;
        }

        try {
          await loadEpisodes(mangaId);
        } catch {
          // 진행 중 상태 리프레시는 실패해도 다음 주기에 다시 시도합니다.
        }
      }
    }

    void refreshVisibleActiveEpisodes();
    const intervalId = window.setInterval(() => {
      void refreshVisibleActiveEpisodes();
    }, 5000);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [episodeLoadingByMangaId, ocrBatchJobsByKey, pagedMangaIdsKey]);

  useEffect(() => {
    const visibleMangaIds = pagedMangaIdsKey ? pagedMangaIdsKey.split(",") : [];
    if (!visibleMangaIds.length) {
      return;
    }

    let cancelled = false;

    async function refreshVisibleTranslatingEpisodes() {
      const latestEpisodesByMangaId = episodesByMangaIdRef.current;
      const latestEpisodeLoadingByMangaId = episodeLoadingByMangaIdRef.current;
      const activeVisibleMangaIds = visibleMangaIds.filter((mangaId) => {
        const episodes = latestEpisodesByMangaId[mangaId] ?? [];
        return episodes.some(
          (episode) =>
            episode.recognized_block_count > 0 &&
            episode.translated_block_count > 0 &&
            episode.translated_block_count < episode.recognized_block_count
        );
      });

      if (!activeVisibleMangaIds.length) {
        return;
      }

      for (const mangaId of activeVisibleMangaIds) {
        if (cancelled || latestEpisodeLoadingByMangaId[mangaId]) {
          continue;
        }

        try {
          await loadEpisodes(mangaId, false);
        } catch {
          // 번역 진행 상태 리프레시는 실패해도 다음 주기에 다시 시도합니다.
        }
      }
    }

    void refreshVisibleTranslatingEpisodes();
    const intervalId = window.setInterval(() => {
      void refreshVisibleTranslatingEpisodes();
    }, 5000);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [pagedMangaIdsKey]);

  async function refreshIfNeededBeforeDownload(manga: SavedMangaEntry) {
    if (manga.pending_episodes > 0) {
      return manga;
    }

    const response = await refreshLibraryMangaEpisodes(manga.manga_id);
    const refreshedManga = response.manga;
    await loadMangas(false);

    if (expandedMangaIds.includes(manga.manga_id)) {
      await loadEpisodes(manga.manga_id);
    }

    return refreshedManga;
  }

  async function handleRefreshEpisodes(manga: SavedMangaEntry) {
    setActiveAction({
      mangaId: manga.manga_id,
      kind: "refresh",
    });
    setActionMessage(null);

    try {
      const response = await refreshLibraryMangaEpisodes(manga.manga_id);
      await loadMangas(false);

      if (expandedMangaIds.includes(manga.manga_id)) {
        await loadEpisodes(manga.manga_id);
      }

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `회차 목록 업데이트 완료 · 총 ${response.fetched_count}화 확인`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "회차 목록 업데이트에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleDeleteManga(manga: SavedMangaEntry, displayTitle: string) {
    const confirmed = window.confirm(
      `${displayTitle} 작품을 삭제할까요?\n로컬 DB와 원본/최종 이미지 폴더가 함께 삭제됩니다.`
    );
    if (!confirmed) {
      return;
    }

    setActiveAction({
      mangaId: manga.manga_id,
      kind: "delete",
    });
    setActionMessage(null);

    try {
      await deleteLibraryManga(manga.manga_id);
      clearMangaLocalState(manga.manga_id);
      await loadMangas(false);
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 삭제에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleSaveMangaTitle(manga: SavedMangaEntry) {
    const normalizedTitle = editingTitleValue.trim();
    const normalizedTitleKo = editingTitleKoValue.trim();

    if (!normalizedTitle) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text: "원제는 비울 수 없습니다.",
      });
      return;
    }

    setActiveAction({
      mangaId: manga.manga_id,
      kind: "title",
    });
    setActionMessage(null);

    try {
      await updateLibraryMangaTitle(manga.manga_id, {
        title: normalizedTitle,
        title_ko: normalizedTitleKo || null,
      });
      await loadMangas(false);
      cancelTitleEdit();
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: "제목 수정 완료",
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 제목 수정에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleSyncMangaStorage(manga: SavedMangaEntry) {
    setActiveAction({
      mangaId: manga.manga_id,
      kind: "sync",
    });
    setActionMessage(null);

    try {
      const response = await syncLibraryMangaStorage(manga.manga_id);
      await loadMangas(false);

      if (expandedMangaIds.includes(manga.manga_id)) {
        await loadEpisodes(manga.manga_id);
      }

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text:
          `로컬 DB 싱크 완료 · ${response.synced_episode_count}화 · 이미지 ${response.image_upsert_count}장 업서트` +
          (response.updated_ocr_page_count > 0
            ? ` · OCR 페이지 ${response.updated_ocr_page_count}개 경로 갱신`
            : "") +
          (response.missing_storage_episode_count > 0
            ? ` · 폴더 없음 ${response.missing_storage_episode_count}화`
            : ""),
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 로컬 DB 싱크에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleSyncMangaMacMini(manga: SavedMangaEntry) {
    setActiveAction({
      mangaId: manga.manga_id,
      kind: "macmini-sync",
    });
    setActionMessage(null);
    updateMacMiniSyncStatus(manga.manga_id, macMiniSyncStatusByMangaId[manga.manga_id] ?? null);
    const stopPolling = startMacMiniSyncStatusPolling(manga.manga_id, (progress) => {
      const progressText = formatMacMiniSyncProgress(progress);
      if (!progressText) {
        return;
      }
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `맥미니 싱크 진행중 · ${progressText}`,
      });
    });

    try {
      const response = await syncLibraryMangaMacMini(manga.manga_id);
      const succeeded = response.db_synced && response.storage_synced;
      const dbText = response.db_synced
        ? "DB 업서트 성공"
        : `DB 실패(${response.db_exit_code})${response.db_summary ? ` · ${response.db_summary}` : ""}`;
      const storageText = response.storage_synced
        ? "스토리지 전송 성공"
        : `스토리지 실패(${response.storage_exit_code})${response.storage_summary ? ` · ${response.storage_summary}` : ""}`;
      const progressText = formatMacMiniSyncProgress(response.progress ?? null);

      setActionMessage({
        mangaId: manga.manga_id,
        tone: succeeded ? "normal" : "error",
        text: `맥미니 싱크 ${succeeded ? "완료" : "부분 실패"} · ${dbText} · ${storageText}${
          progressText ? ` · ${progressText}` : ""
        }`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 맥미니 싱크에 실패했습니다.",
      });
    } finally {
      stopPolling();
      setActiveAction(null);
    }
  }

  async function handleDownloadNext(manga: SavedMangaEntry) {
    setActiveAction({
      mangaId: manga.manga_id,
      kind: "next",
    });
    setActionMessage(null);

    try {
      const readyManga = await refreshIfNeededBeforeDownload(manga);
      if (readyManga.pending_episodes <= 0) {
        setActionMessage({
          mangaId: manga.manga_id,
          tone: "normal",
          text: "다운로드할 다음 화가 없습니다.",
        });
        return;
      }

      const response = await downloadNextLibraryMangaEpisode(manga.manga_id);
      await loadMangas(false);

      if (expandedMangaIds.includes(manga.manga_id)) {
        await loadEpisodes(manga.manga_id);
      }

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `${response.episode.episode_no}화 (${response.episode.image_count}장) 다운로드 완료`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "다음 화 다운로드에 실패했습니다.",
      });
    } finally {
      setActiveAction(null);
    }
  }

  async function handleDownloadEpisode(manga: SavedMangaEntry, episode: SavedMangaEpisode) {
    setDownloadingEpisodeId(episode.id);
    setActionMessage(null);

    try {
      const response = await downloadLibraryMangaEpisodeById(manga.manga_id, episode.id);
      await loadMangas(false);
      await loadEpisodes(manga.manga_id);

      const needsRedo =
        episode.ocr_page_count > 0 ||
        episode.recognized_block_count > 0 ||
        episode.translated_block_count > 0 ||
        episode.rendered_page_count > 0;

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `${response.episode.episode_no}화 (${response.episode.image_count}장) 다운로드 완료${
          needsRedo ? " · OCR부터 다시 진행하세요." : ""
        }`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 회차 다운로드에 실패했습니다.",
      });
    } finally {
      setDownloadingEpisodeId(null);
    }
  }

  async function handleToggleEpisodeSkip(manga: SavedMangaEntry, episode: SavedMangaEpisode) {
    const shouldSkip = episode.status !== "skipped";
    setSkippingEpisodeId(episode.id);
    setActionMessage(null);

    try {
      const response = shouldSkip
        ? await skipLibraryMangaEpisodeById(manga.manga_id, episode.id)
        : await unskipLibraryMangaEpisodeById(manga.manga_id, episode.id);
      await loadMangas(false);
      await loadEpisodes(manga.manga_id);

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: response.skipped
          ? `${response.episode.episode_no}화 스킵 처리 완료 · 자동 진행에서 제외됩니다.`
          : `${response.episode.episode_no}화 스킵 해제 완료 · 다시 다운로드 대상에 포함됩니다.`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : shouldSkip
              ? "회차 스킵 처리에 실패했습니다."
              : "회차 스킵 해제에 실패했습니다.",
      });
    } finally {
      setSkippingEpisodeId(null);
    }
  }

  async function handleDownloadAll(manga: SavedMangaEntry) {
    setActiveAction({
      mangaId: manga.manga_id,
      kind: "all",
    });
    setActionMessage(null);
    setDownloadProgress(null);
    let totalToDownload = 0;
    let completedCount = 0;
    let lastEpisodeNo: number | null = null;

    try {
      const readyManga = await refreshIfNeededBeforeDownload(manga);
      if (readyManga.pending_episodes <= 0) {
        setActionMessage({
          mangaId: manga.manga_id,
          tone: "normal",
          text: "다운로드할 회차가 없습니다.",
        });
        return;
      }

      totalToDownload = readyManga.pending_episodes;

      setDownloadProgress({
        mangaId: manga.manga_id,
        total: totalToDownload,
        completed: 0,
        currentEpisodeNo: null,
      });

      for (let index = 0; index < totalToDownload; index += 1) {
        const response = await downloadNextLibraryMangaEpisode(manga.manga_id);
        completedCount += 1;
        lastEpisodeNo = response.episode.episode_no;
        setDownloadProgress({
          mangaId: manga.manga_id,
          total: totalToDownload,
          completed: completedCount,
          currentEpisodeNo: response.episode.episode_no,
        });
      }

      await loadMangas(false);

      if (expandedMangaIds.includes(manga.manga_id)) {
        await loadEpisodes(manga.manga_id);
      }

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text:
          completedCount > 0
            ? `${completedCount}/${totalToDownload}화 다운로드 완료${
                lastEpisodeNo !== null ? ` · 마지막 ${lastEpisodeNo}화` : ""
              }`
            : "다운로드할 회차가 없습니다.",
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text: `${
          totalToDownload > 0
            ? `${completedCount}/${totalToDownload}화 진행 후 중단 · `
            : ""
        }${
          caughtError instanceof Error
            ? caughtError.message
            : "만화 일괄 다운로드에 실패했습니다."
        }`,
      });
    } finally {
      setActiveAction(null);
      setDownloadProgress(null);
    }
  }

  async function handlePrepareEpisodeOcr(
    manga: SavedMangaEntry,
    episode: SavedMangaEpisode
  ) {
    setPreparingEpisodeId(episode.id);
    setActionMessage(null);

    try {
      const response = await prepareLibraryMangaEpisodeOcr(manga.manga_id, episode.id);
      await loadEpisodes(manga.manga_id);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `${episode.episode_no}화 OCR 준비 완료 · ${response.page_count}페이지 · 후보 블럭 ${response.block_count}개`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 OCR 준비에 실패했습니다.",
      });
    } finally {
      setPreparingEpisodeId(null);
    }
  }

  async function handlePrepareAllEpisodeOcr(manga: SavedMangaEntry, lane: OcrLane) {
    setActionMessage(null);

    try {
      const job = await startLibraryMangaOcrJob(manga.manga_id, {
        stage: "prepare",
        lane,
      });
      upsertOcrBatchJob(job);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `OCR ${lane}번 준비 시작 · ${job.planned_episode_count}화`,
      });
    } catch (caughtError) {
      try {
        const items = await fetchLibraryMangaOcrJobs();
        syncOcrBatchJobs(items);
        await loadMangas(false);
        await loadEpisodes(manga.manga_id);
      } catch {
        // 시작 실패 직후 상태 재동기화가 실패해도 원래 에러 메시지는 보여줍니다.
      }

      const feedback = buildOcrBatchStartFeedback("prepare", caughtError);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: feedback.tone,
        text: feedback.text,
      });
    }
  }

  async function handleRunEpisodeOcr(manga: SavedMangaEntry, episode: SavedMangaEpisode) {
    setRunningEpisodeId(episode.id);
    setActionMessage(null);

    try {
      const response = await runLibraryMangaEpisodeOcr(manga.manga_id, episode.id);
      await loadEpisodes(manga.manga_id);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `${episode.episode_no}화 OCR 판독 완료 · 인식 ${response.recognized_block_count}/${response.block_count}블럭`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 OCR 실행에 실패했습니다.",
      });
    } finally {
      setRunningEpisodeId(null);
    }
  }

  async function handleRunAllEpisodeOcr(manga: SavedMangaEntry, lane: OcrLane) {
    setActionMessage(null);

    try {
      const job = await startLibraryMangaOcrJob(manga.manga_id, {
        stage: "run",
        lane,
      });
      upsertOcrBatchJob(job);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `OCR ${lane}번 판독 시작 · ${job.planned_episode_count}화`,
      });
    } catch (caughtError) {
      try {
        const items = await fetchLibraryMangaOcrJobs();
        syncOcrBatchJobs(items);
        await loadMangas(false);
        await loadEpisodes(manga.manga_id);
      } catch {
        // 시작 실패 직후 상태 재동기화가 실패해도 원래 에러 메시지는 보여줍니다.
      }

      const feedback = buildOcrBatchStartFeedback("run", caughtError);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: feedback.tone,
        text: feedback.text,
      });
    }
  }

  async function handleStopOcrBatchJob(
    manga: SavedMangaEntry,
    stage: MangaOcrBatchJobStage,
    lane: OcrLane
  ) {
    setActionMessage(null);

    try {
      const job = await stopLibraryMangaOcrJob(manga.manga_id, {
        stage,
        lane,
      });
      upsertOcrBatchJob(job);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `OCR ${lane}번 ${getOcrStageLabel(stage)} 중지 요청`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : `OCR ${lane}번 ${getOcrStageLabel(stage)} 중지에 실패했습니다.`,
      });
    }
  }

  async function requestEpisodeTranslation(
    mangaId: string,
    episodeId: number,
    mode: TranslationMode
  ) {
    switch (mode) {
      case "free-llm":
        return translateLibraryMangaEpisodeOcrWithFreeLlm(mangaId, episodeId);
      case "deepseek-web":
        return translateLibraryMangaEpisodeOcrWithDeepSeekWeb(mangaId, episodeId);
      case "deepseek-web-2":
        return translateLibraryMangaEpisodeOcrWithDeepSeekWeb2(mangaId, episodeId);
      default:
        return translateLibraryMangaEpisodeOcr(mangaId, episodeId);
    }
  }

  async function handleTranslateEpisodeOcr(
    manga: SavedMangaEntry,
    episode: SavedMangaEpisode,
    mode: TranslationMode = "local"
  ) {
    setTranslatingEpisodeId(episode.id);
    setActionMessage(null);

    try {
      const response = await requestEpisodeTranslation(manga.manga_id, episode.id, mode);
      await loadEpisodes(manga.manga_id);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text: `${episode.episode_no}화 ${getTranslationModeLabel(mode)} 완료 · ${response.translated_block_count}/${response.recognized_block_count}블럭`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : `${getTranslationModeLabel(mode)}에 실패했습니다.`,
      });
    } finally {
      setTranslatingEpisodeId(null);
    }
  }

  async function handleRenderTranslatedEpisode(
    manga: SavedMangaEntry,
    episode: SavedMangaEpisode
  ) {
    setRenderingEpisodeId(episode.id);
    setActionMessage(null);

    try {
      const response = await renderLibraryMangaEpisodeTranslated(manga.manga_id, episode.id);
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text:
          `${episode.episode_no}화 최종 이미지 ${response.rendered_page_count}장 생성 완료` +
          ` · 박스 ${response.overlay_block_count} · 캡션 ${response.footer_block_count}` +
          ` · 저장 ${response.output_dir}`,
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text:
          caughtError instanceof Error
            ? caughtError.message
            : "만화 최종 이미지 생성에 실패했습니다.",
      });
    } finally {
      setRenderingEpisodeId(null);
    }
  }

  async function handleRenderAllTranslatedEpisodes(manga: SavedMangaEntry) {
    setActiveAction({
      mangaId: manga.manga_id,
      kind: "render-all",
    });
    setActionMessage(null);
    setRenderProgress(null);

    let totalToRender = 0;
    let completedCount = 0;
    let lastEpisodeNo: number | null = null;

    try {
      const episodes = await ensureEpisodesLoaded(manga.manga_id);
      const targetEpisodes = episodes.filter(
        (episode) =>
          episode.status === "downloaded" &&
          episode.translation_status === "translated" &&
          episode.render_status !== "rendered"
      );

      if (!targetEpisodes.length) {
        setActionMessage({
          mangaId: manga.manga_id,
          tone: "normal",
          text: "최종 이미지 생성이 필요한 번역 완료 회차가 없습니다.",
        });
        return;
      }

      totalToRender = targetEpisodes.length;
      setRenderProgress({
        mangaId: manga.manga_id,
        total: totalToRender,
        completed: 0,
        currentEpisodeNo: null,
      });

      for (const episode of targetEpisodes) {
        setRenderProgress({
          mangaId: manga.manga_id,
          total: totalToRender,
          completed: completedCount,
          currentEpisodeNo: episode.episode_no,
        });
        await renderLibraryMangaEpisodeTranslated(manga.manga_id, episode.id);
        completedCount += 1;
        lastEpisodeNo = episode.episode_no;
        setRenderProgress({
          mangaId: manga.manga_id,
          total: totalToRender,
          completed: completedCount,
          currentEpisodeNo: episode.episode_no,
        });
      }

      await loadEpisodes(manga.manga_id);

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text:
          completedCount > 0
            ? `${completedCount}/${totalToRender}화 최종 이미지 생성 완료${
                lastEpisodeNo !== null ? ` · 마지막 ${lastEpisodeNo}화` : ""
              }`
            : "최종 이미지 생성이 필요한 회차가 없습니다.",
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text: `${
          totalToRender > 0
            ? `${completedCount}/${totalToRender}화 진행 후 중단 · `
            : ""
        }${
          caughtError instanceof Error
            ? caughtError.message
            : "만화 최종 이미지 일괄 생성에 실패했습니다."
        }`,
      });
    } finally {
      setActiveAction(null);
      setRenderProgress(null);
    }
  }

  async function runBatchTranslation(manga: SavedMangaEntry, mode: TranslationMode) {
    const jobKey = getTranslationJobKey(manga.manga_id, mode);
    if (
      translationJobsByKey[jobKey] ||
      Object.values(translationJobsByKey).some(
        (job) => job.mangaId === manga.manga_id || job.mode === mode
      )
    ) {
      return;
    }

    setActionMessage(null);

    let totalToTranslate = 0;
    let completedCount = 0;
    let lastEpisodeNo: number | null = null;

    try {
      const episodes = await ensureEpisodesLoaded(manga.manga_id);
      const targetEpisodes = episodes.filter(
        (episode) =>
          episode.status === "downloaded" &&
          episode.recognized_block_count > 0 &&
          episode.translated_block_count < episode.recognized_block_count
      );

      if (!targetEpisodes.length) {
        setActionMessage({
          mangaId: manga.manga_id,
          tone: "normal",
          text: "번역이 필요한 OCR 완료 회차가 없습니다.",
        });
        return;
      }

      totalToTranslate = targetEpisodes.length;
      setTranslationJobsByKey((current) => ({
        ...current,
        [jobKey]: {
          jobKey,
          mangaId: manga.manga_id,
          mode,
          total: totalToTranslate,
          completed: 0,
          currentEpisodeNo: null,
          currentBlockCompleted: null,
          currentBlockTotal: null,
          currentChunkIndex: null,
          currentChunkTotal: null,
          currentChunkBlockCount: null,
          passthroughBlockCount: 0,
          retryCount: 0,
          lastRetryMessage: null,
          lastError: null,
        },
      }));

      for (const episode of targetEpisodes) {
        updateTranslationJob(jobKey, {
          total: totalToTranslate,
          completed: completedCount,
          currentEpisodeNo: episode.episode_no,
          currentBlockCompleted: episode.translated_block_count,
          currentBlockTotal: episode.recognized_block_count,
          currentChunkIndex: null,
          currentChunkTotal: null,
          currentChunkBlockCount: null,
          passthroughBlockCount: 0,
          retryCount: 0,
          lastRetryMessage: null,
          lastError: null,
        });

        const stopPolling = startTranslationStatusPolling(
          jobKey,
          manga.manga_id,
          episode.id,
          episode.episode_no,
          totalToTranslate,
          completedCount
        );
        let response;
        try {
          response = await requestEpisodeTranslation(manga.manga_id, episode.id, mode);
        } finally {
          stopPolling();
        }
        completedCount += 1;
        lastEpisodeNo = response.episode.episode_no;
        updateTranslationJob(jobKey, {
          total: totalToTranslate,
          completed: completedCount,
          currentEpisodeNo: response.episode.episode_no,
          currentBlockCompleted: response.translated_block_count,
          currentBlockTotal: response.recognized_block_count,
          currentChunkIndex: null,
          currentChunkTotal: null,
          currentChunkBlockCount: null,
          passthroughBlockCount: 0,
          retryCount: 0,
          lastRetryMessage: null,
          lastError: null,
        });
      }

      await loadEpisodes(manga.manga_id);

      setActionMessage({
        mangaId: manga.manga_id,
        tone: "normal",
        text:
          completedCount > 0
            ? `${getTranslationModeLabel(mode)} ${completedCount}/${totalToTranslate}화 완료${
                lastEpisodeNo !== null ? ` · 마지막 ${lastEpisodeNo}화` : ""
              }`
            : "번역이 필요한 회차가 없습니다.",
      });
    } catch (caughtError) {
      setActionMessage({
        mangaId: manga.manga_id,
        tone: "error",
        text: `${
          totalToTranslate > 0
            ? `${completedCount}/${totalToTranslate}화 진행 후 중단 · `
            : ""
        }${
          caughtError instanceof Error
            ? caughtError.message
            : `${getTranslationModeLabel(mode)} 실행에 실패했습니다.`
        }`,
      });
    } finally {
      removeTranslationJob(jobKey);
    }
  }

  async function handleTranslateAllEpisodeOcr(manga: SavedMangaEntry) {
    await runBatchTranslation(manga, "local");
  }

  async function handleTranslateAllEpisodeOcrWithFreeLlm(manga: SavedMangaEntry) {
    await runBatchTranslation(manga, "free-llm");
  }

  async function handleTranslateAllEpisodeOcrWithDeepSeekWeb(manga: SavedMangaEntry) {
    await runBatchTranslation(manga, "deepseek-web");
  }

  async function handleTranslateAllEpisodeOcrWithDeepSeekWeb2(manga: SavedMangaEntry) {
    await runBatchTranslation(manga, "deepseek-web-2");
  }

  async function toggleEpisodes(mangaId: string) {
    const isExpanded = expandedMangaIds.includes(mangaId);

    if (isExpanded) {
      setExpandedMangaIds((current) => current.filter((item) => item !== mangaId));
      return;
    }

    setExpandedMangaIds((current) => [...current, mangaId]);
    if (!episodesByMangaId[mangaId]) {
      await loadEpisodes(mangaId);
    }
  }

  function describeActiveAction() {
    if (!activeAction) {
      return null;
    }

    switch (activeAction.kind) {
      case "title":
        return "작품 제목을 저장 중입니다.";
      case "delete":
        return "선택한 작품과 로컬 파일을 삭제 중입니다.";
      case "sync":
        return "작품 폴더를 스캔해 DB와 이미지 경로를 동기화 중입니다.";
      case "macmini-sync":
        return "맥미니 DB 업서트와 이미지 전송을 처리 중입니다.";
      case "refresh":
        return "만화 회차 목록을 업데이트 중입니다.";
      case "next":
        return "다음 화 이미지를 다운로드 중입니다.";
      case "all":
        return "남은 회차 이미지를 순서대로 다운로드 중입니다.";
      case "ocr-all":
        return "다운로드된 회차를 순서대로 OCR 준비 중입니다.";
      case "ocr-run-all":
        return "준비된 회차를 순서대로 OCR 판독 중입니다.";
      case "render-all":
        return "번역 완료 회차의 최종 이미지를 순서대로 생성 중입니다.";
      default:
        return "작업을 처리 중입니다.";
    }
  }

  const activeManga = activeAction
    ? mangas.find((manga) => manga.manga_id === activeAction.mangaId) ?? null
    : null;
  const activeActionDescription = describeActiveAction();
  const activeProgress =
    activeManga && activeAction?.kind === "all" && downloadProgress
      ? downloadProgress.mangaId === activeManga.manga_id
        ? downloadProgress
        : null
      : activeManga && activeAction?.kind === "ocr-all" && ocrPrepareProgress
        ? ocrPrepareProgress.mangaId === activeManga.manga_id
          ? ocrPrepareProgress
          : null
      : activeManga && activeAction?.kind === "ocr-run-all" && ocrRunProgress
          ? ocrRunProgress.mangaId === activeManga.manga_id
            ? ocrRunProgress
            : null
          : activeManga && activeAction?.kind === "render-all" && renderProgress
            ? renderProgress.mangaId === activeManga.manga_id
              ? renderProgress
              : null
        : null;
  const progressPercent =
    activeProgress && activeProgress.total > 0
      ? Math.min((activeProgress.completed / activeProgress.total) * 100, 100)
      : 0;
  const translationJobCards = Object.values(translationJobsByKey);

  function renderPaginationControls(position: "top" | "bottom") {
    if (mangas.length <= pageSize) {
      return null;
    }

    return (
      <div
        className={`rounded-2xl border border-[var(--line)] bg-[rgb(252,248,241)] px-4 py-3 ${
          position === "top" ? "mb-4" : "mt-4"
        }`}
      >
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="text-sm text-[var(--muted)]">
            총 <span className="font-semibold text-[var(--foreground)]">{mangas.length}</span>작품
            · {safeCurrentPage}/{totalPages}페이지 · 현재 {pagedMangas.length}작품 표시
          </div>
          <label className="flex items-center gap-2 text-sm text-[var(--muted)]">
            <span>페이지당</span>
            <select
              value={pageSize}
              onChange={(event) => handlePageSizeChange(Number(event.target.value))}
              className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-sm font-semibold text-[var(--foreground)] outline-none transition focus:border-[var(--accent-strong)]"
            >
              {MANGA_PAGE_SIZE_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option}개
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => moveToPage(safeCurrentPage - 1)}
            disabled={safeCurrentPage <= 1}
            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
          >
            이전
          </button>
          {paginationItems.map((item, index) =>
            typeof item === "number" ? (
              <button
                key={`page-${item}`}
                type="button"
                onClick={() => moveToPage(item)}
                aria-current={item === safeCurrentPage ? "page" : undefined}
                className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  item === safeCurrentPage
                    ? "border-[var(--accent-strong)] bg-[#fff2d8] text-[rgb(120,70,18)]"
                    : "border-[var(--line)] bg-white text-[var(--foreground)] hover:bg-[#f8ebcb]"
                }`}
              >
                {item}
              </button>
            ) : (
              <span
                key={`${item}-${index}`}
                className="px-1 text-xs font-semibold text-[var(--muted)]"
              >
                ...
              </span>
            )
          )}
          <button
            type="button"
            onClick={() => moveToPage(safeCurrentPage + 1)}
            disabled={safeCurrentPage >= totalPages}
            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
          >
            다음
          </button>
        </div>
      </div>
    );
  }

  return (
    <main className="min-h-screen bg-gray-50 px-4 py-6 sm:px-6 lg:px-8">
      <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-6xl flex-col rounded-xl bg-white p-6 shadow-sm">
        <header className="mb-6 flex items-start justify-between border-b pb-4 sm:items-center">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">만화 리스트 / 검색</h1>
            <p className="mt-1 text-sm text-gray-500">
              저장한 만화의 전체 회차 목록을 관리하고, 한 화씩 또는 남은 전체를
              다운로드할 수 있습니다.
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <Link
              href="/search?mode=manga"
              className="rounded-lg bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
            >
              만화 검색하기
            </Link>
            <button
              type="button"
              onClick={() => router.push("/")}
              className="rounded-lg bg-gray-100 px-4 py-2 text-sm font-semibold text-gray-700 transition hover:bg-gray-200"
            >
              홈으로
            </button>
          </div>
        </header>

        {loading ? (
          <div className="flex flex-1 items-center justify-center rounded-lg border border-gray-200 bg-gray-50 p-8 text-gray-400">
            만화 리스트를 불러오는 중입니다...
          </div>
        ) : error ? (
          <div className="rounded-lg border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] p-4 text-sm text-[rgb(116,40,17)]">
            {error}
          </div>
        ) : mangas.length > 0 ? (
          <>
            {renderPaginationControls("top")}
            <div className="grid gap-4">
            {pagedMangas.map((manga) => {
              const isExpanded = expandedMangaIds.includes(manga.manga_id);
              const episodes = episodesByMangaId[manga.manga_id] ?? [];
              const hasEpisodeSummaries = Boolean(episodesByMangaId[manga.manga_id]);
              const isEpisodeLoading = Boolean(episodeLoadingByMangaId[manga.manga_id]);
              const episodeError = episodeErrorByMangaId[manga.manga_id];
              const pipelineStages = buildMangaPipelineStageSummaries(
                manga,
                episodesByMangaId[manga.manga_id]
              );
              const forcedKoreanTitle = resolveForcedKoreanTitle(manga.title);
              const displayTitle =
                manga.title_ko ||
                manga.selected_candidate ||
                manga.source_title_input ||
                forcedKoreanTitle ||
                manga.title;
              const displaySummary = manga.summary_ko || manga.summary;
              const isHelpOpen = helpOpenMangaIds.includes(manga.manga_id);
              const healthSummary = healthByMangaId[manga.manga_id];
              const healthLoading = Boolean(healthLoadingByMangaId[manga.manga_id]);
              const healthError = healthErrorByMangaId[manga.manga_id];
              const translationProgressSummary = buildMangaTranslationProgressSummary(
                episodesByMangaId[manga.manga_id]
              );
              const isBusy =
                activeAction !== null ||
                downloadingEpisodeId !== null ||
                skippingEpisodeId !== null ||
                preparingEpisodeId !== null ||
                runningEpisodeId !== null ||
                translatingEpisodeId !== null ||
                renderingEpisodeId !== null;
              const localTranslationJob =
                translationJobsByKey[getTranslationJobKey(manga.manga_id, "local")] ?? null;
              const freeTranslationJob =
                translationJobsByKey[getTranslationJobKey(manga.manga_id, "free-llm")] ?? null;
              const deepseekTranslationJob =
                translationJobsByKey[getTranslationJobKey(manga.manga_id, "deepseek-web")] ??
                null;
              const deepseek2TranslationJob =
                translationJobsByKey[getTranslationJobKey(manga.manga_id, "deepseek-web-2")] ??
                null;
              const activeTranslationJobsForManga = [
                localTranslationJob,
                freeTranslationJob,
                deepseekTranslationJob,
                deepseek2TranslationJob,
              ].filter((job): job is TranslationBatchJob => Boolean(job));
              const activeOcrBatchJobsForManga = Object.values(ocrBatchJobsByKey).filter(
                (job) => job.manga_id === manga.manga_id
              );
              const hasRunningTranslationJobForManga = Boolean(
                localTranslationJob ||
                  freeTranslationJob ||
                  deepseekTranslationJob ||
                  deepseek2TranslationJob
              );
              const hasRunningOcrBatchJobForManga = activeOcrBatchJobsForManga.length > 0;
              const isDeepseek1BusyElsewhere = Object.values(translationJobsByKey).some(
                (job) => job.mode === "deepseek-web" && job.mangaId !== manga.manga_id
              );
              const isDeepseek2BusyElsewhere = Object.values(translationJobsByKey).some(
                (job) => job.mode === "deepseek-web-2" && job.mangaId !== manga.manga_id
              );
              const isMangaBusy =
                isBusy || hasRunningTranslationJobForManga || hasRunningOcrBatchJobForManga;
              const isBatchTranslationDisabled =
                isBusy ||
                manga.downloaded_episodes <= 0 ||
                hasRunningTranslationJobForManga ||
                hasRunningOcrBatchJobForManga;

              return (
                <article
                  key={manga.manga_id}
                  className="rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-3"
                >
                  <div className="grid gap-3 lg:grid-cols-[5rem_minmax(0,1fr)]">
                    <div className="w-20 shrink-0">
                      <div className="h-28 w-20 overflow-hidden rounded-lg border border-gray-200 bg-gray-100">
                        {manga.thumbnail ? (
                          <img
                            src={manga.thumbnail}
                            alt={manga.title}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <div className="flex h-full items-center justify-center text-xs text-gray-400">
                            No Image
                          </div>
                        )}
                      </div>
                      <div className="mt-2 space-y-1">
                        {pipelineStages.map((stage) => (
                          <div
                            key={`${manga.manga_id}-${stage.label}`}
                            className={`rounded-md border px-1.5 py-1 text-[10px] font-semibold leading-tight ${getPipelineStageClassName(
                              stage.completed,
                              stage.total
                            )}`}
                            title={`${stage.label} ${stage.completed}/${stage.total}`}
                          >
                            <div className="flex items-center justify-between gap-1">
                              <span>{stage.shortLabel}</span>
                              <span>
                                {stage.completed}/{stage.total}
                              </span>
                            </div>
                          </div>
                        ))}
                        {!hasEpisodeSummaries && isEpisodeLoading ? (
                          <p className="px-1 text-[10px] text-[var(--muted)]">
                            상태 불러오는 중
                          </p>
                        ) : !hasEpisodeSummaries && episodeError ? (
                          <p className="px-1 text-[10px] text-[rgb(116,40,17)]">
                            상태 확인 실패
                          </p>
                        ) : null}
                      </div>
                    </div>

                    <div className="min-w-0">
                      <div className="flex flex-col gap-2 lg:flex-row lg:items-start lg:justify-between">
                        <div className="min-w-0 space-y-1">
                          <p className="line-clamp-2 text-lg font-semibold leading-7 text-[var(--foreground)]">
                            {displayTitle}
                          </p>
                          {displayTitle !== manga.title ? (
                            <p className="line-clamp-1 text-xs text-[var(--muted)]">
                              {manga.title}
                            </p>
                          ) : null}
                          <p className="text-sm text-[var(--muted)]">
                            총 {manga.total_episodes}화 · 다운로드 {manga.downloaded_episodes}화
                            · 남음 {manga.pending_episodes}화
                            {manga.skipped_episodes > 0
                              ? ` · 스킵 ${manga.skipped_episodes}화`
                              : ""}
                          </p>
                          {(manga.author || manga.artist || manga.serialization || manga.status) ? (
                            <p className="line-clamp-1 text-xs text-[var(--muted)]">
                              {manga.author ? `작가 ${manga.author}` : ""}
                              {manga.author && manga.artist ? " · " : ""}
                              {manga.artist ? `작화 ${manga.artist}` : ""}
                              {(manga.author || manga.artist) &&
                              (manga.serialization || manga.status)
                                ? " · "
                                : ""}
                              {manga.serialization || ""}
                              {manga.serialization && manga.status ? " · " : ""}
                              {manga.status || ""}
                            </p>
                          ) : null}
                        </div>

                        <div className="flex flex-wrap gap-2 lg:max-w-[28rem] lg:justify-end">
                          <a
                            href={manga.url}
                            target="_blank"
                            rel="noreferrer"
                            className={`rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] ${
                              isMangaBusy ? "pointer-events-none opacity-60" : ""
                            }`}
                          >
                            작품 열기
                          </a>
                          <button
                            type="button"
                            onClick={() => void handleSyncMangaStorage(manga)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "sync"
                              ? "로컬 DB 싱크 중..."
                              : "로컬 DB 싱크"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleSyncMangaMacMini(manga)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[var(--line)] bg-[#fff2d8] px-3 py-1.5 text-xs font-semibold text-[rgb(120,70,18)] transition hover:bg-[#ffe8b3] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "macmini-sync"
                              ? "맥미니 싱크 중..."
                              : "맥미니 싱크"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleRefreshEpisodes(manga)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "refresh"
                              ? "업데이트 중..."
                              : "목록 업데이트"}
                          </button>
                          <button
                            type="button"
                            onClick={() => startTitleEdit(manga, displayTitle)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {editingTitleMangaId === manga.manga_id
                              ? "제목 수정 중"
                              : "제목 수정"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDeleteManga(manga, displayTitle)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] px-3 py-1.5 text-xs font-semibold text-[rgb(116,40,17)] transition hover:bg-[rgba(179,64,31,0.14)] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "delete"
                              ? "삭제 중..."
                              : "삭제"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDownloadNext(manga)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-3 py-1.5 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "next"
                              ? "다음 화..."
                              : "다음 1화"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDownloadAll(manga)}
                            disabled={isMangaBusy}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "all" &&
                            activeProgress
                              ? `전체 ${activeProgress.completed}/${activeProgress.total}`
                              : activeAction?.mangaId === manga.manga_id &&
                                  activeAction.kind === "all"
                                ? "전체 받는 중..."
                              : "남은 전체"}
                          </button>
                          {OCR_LANES.map((lane) => {
                            const prepareLaneProgress = ocrPrepareProgressByLane[lane];
                            const runLaneProgress = ocrRunProgressByLane[lane];
                            const laneProgress = prepareLaneProgress || runLaneProgress;
                            const isLaneBusy = Boolean(laneProgress);
                            const isPrepareLaneOnThisManga =
                              prepareLaneProgress?.mangaId === manga.manga_id;
                            const isStopping = prepareLaneProgress?.status === "stopping";
                            const prepareEpisodeSuffix =
                              prepareLaneProgress?.currentEpisodeNo !== null &&
                              prepareLaneProgress?.currentEpisodeNo !== undefined
                                ? ` · ${prepareLaneProgress.currentEpisodeNo}화`
                                : "";
                            const laneEpisodeSuffix =
                              laneProgress?.currentEpisodeNo !== null &&
                              laneProgress?.currentEpisodeNo !== undefined
                                ? ` · ${laneProgress.currentEpisodeNo}화`
                                : "";
                            const canStop =
                              isPrepareLaneOnThisManga && Boolean(prepareLaneProgress) && !isStopping;

                            return (
                              <button
                                key={`prepare-${lane}`}
                                type="button"
                                onClick={() =>
                                  void (
                                    canStop
                                      ? handleStopOcrBatchJob(manga, "prepare", lane)
                                      : handlePrepareAllEpisodeOcr(manga, lane)
                                  )
                                }
                                disabled={
                                  !ocrBatchJobsLoaded ||
                                  (canStop
                                    ? isStopping
                                    : isMangaBusy || manga.downloaded_episodes <= 0 || isLaneBusy)
                                }
                                className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-60 ${
                                  canStop
                                    ? "border-[#d64545] bg-[#fff2f2] text-[#b42323] hover:bg-[#ffe4e4]"
                                    : "border-[var(--line)] bg-white text-[var(--foreground)] hover:bg-[#f8ebcb]"
                                }`}
                              >
                                {!ocrBatchJobsLoaded
                                  ? `OCR${lane} 상태 확인중`
                                  : isPrepareLaneOnThisManga && prepareLaneProgress
                                  ? isStopping
                                    ? `OCR${lane} 준비 중지중 ${prepareLaneProgress.completed}/${prepareLaneProgress.total}${prepareEpisodeSuffix}`
                                    : `OCR${lane} 준비중 ${prepareLaneProgress.completed}/${prepareLaneProgress.total}${prepareEpisodeSuffix} · 중지`
                                  : isLaneBusy
                                    ? laneProgress?.status === "stopping"
                                      ? `OCR${lane} 다른 작업 중지중${laneEpisodeSuffix}`
                                      : `OCR${lane} 다른 작업중${laneEpisodeSuffix}`
                                    : `OCR${lane} 남은 전체`}
                              </button>
                            );
                          })}
                          {OCR_LANES.map((lane) => {
                            const prepareLaneProgress = ocrPrepareProgressByLane[lane];
                            const runLaneProgress = ocrRunProgressByLane[lane];
                            const laneProgress = prepareLaneProgress || runLaneProgress;
                            const isLaneBusy = Boolean(laneProgress);
                            const isRunLaneOnThisManga = runLaneProgress?.mangaId === manga.manga_id;
                            const isStopping = runLaneProgress?.status === "stopping";
                            const runEpisodeSuffix =
                              runLaneProgress?.currentEpisodeNo !== null &&
                              runLaneProgress?.currentEpisodeNo !== undefined
                                ? ` · ${runLaneProgress.currentEpisodeNo}화`
                                : "";
                            const laneEpisodeSuffix =
                              laneProgress?.currentEpisodeNo !== null &&
                              laneProgress?.currentEpisodeNo !== undefined
                                ? ` · ${laneProgress.currentEpisodeNo}화`
                                : "";
                            const canStop =
                              isRunLaneOnThisManga && Boolean(runLaneProgress) && !isStopping;

                            return (
                              <button
                                key={`run-${lane}`}
                                type="button"
                                onClick={() =>
                                  void (
                                    canStop
                                      ? handleStopOcrBatchJob(manga, "run", lane)
                                      : handleRunAllEpisodeOcr(manga, lane)
                                  )
                                }
                                disabled={
                                  !ocrBatchJobsLoaded ||
                                  (canStop
                                    ? isStopping
                                    : isMangaBusy || manga.downloaded_episodes <= 0 || isLaneBusy)
                                }
                                className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-60 ${
                                  canStop
                                    ? "border-[#d64545] bg-[#fff2f2] text-[#b42323] hover:bg-[#ffe4e4]"
                                    : "border-[var(--line)] bg-white text-[var(--foreground)] hover:bg-[#f8ebcb]"
                                }`}
                              >
                                {!ocrBatchJobsLoaded
                                  ? `판독${lane} 상태 확인중`
                                  : isRunLaneOnThisManga && runLaneProgress
                                  ? isStopping
                                    ? `판독${lane} 중지중 ${runLaneProgress.completed}/${runLaneProgress.total}${runEpisodeSuffix}`
                                    : `판독${lane} 진행중 ${runLaneProgress.completed}/${runLaneProgress.total}${runEpisodeSuffix} · 중지`
                                  : isLaneBusy
                                    ? laneProgress?.status === "stopping"
                                      ? `판독${lane} 다른 작업 중지중${laneEpisodeSuffix}`
                                      : `판독${lane} 다른 작업중${laneEpisodeSuffix}`
                                    : `판독${lane} 남은 전체`}
                              </button>
                            );
                          })}
                          <button
                            type="button"
                            onClick={() => void handleTranslateAllEpisodeOcr(manga)}
                            disabled={isBatchTranslationDisabled}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {formatTranslationJobButtonLabel(localTranslationJob, "local")}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleTranslateAllEpisodeOcrWithFreeLlm(manga)}
                            disabled={isBatchTranslationDisabled}
                            className="rounded-full border border-[rgb(53,108,77)] bg-[rgb(237,247,241)] px-3 py-1.5 text-xs font-semibold text-[rgb(37,86,60)] transition hover:bg-[rgb(224,241,231)] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {formatTranslationJobButtonLabel(freeTranslationJob, "free-llm")}
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              void handleTranslateAllEpisodeOcrWithDeepSeekWeb(manga)
                            }
                            disabled={isBatchTranslationDisabled || isDeepseek1BusyElsewhere}
                            className="rounded-full border border-[rgb(41,72,125)] bg-[rgb(239,245,255)] px-3 py-1.5 text-xs font-semibold text-[rgb(32,61,112)] transition hover:bg-[rgb(226,236,255)] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {deepseekTranslationJob
                              ? formatTranslationJobButtonLabel(
                                  deepseekTranslationJob,
                                  "deepseek-web"
                                )
                              : translationProgressSummary &&
                                  translationProgressSummary.remainingEpisodes > 0
                                ? "딥시크1 이어서 번역"
                                : isDeepseek1BusyElsewhere
                                  ? "딥시크1 사용중"
                                  : "딥시크1 번역"}
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              void handleTranslateAllEpisodeOcrWithDeepSeekWeb2(manga)
                            }
                            disabled={isBatchTranslationDisabled || isDeepseek2BusyElsewhere}
                            className="rounded-full border border-[rgb(80,51,126)] bg-[rgb(247,241,255)] px-3 py-1.5 text-xs font-semibold text-[rgb(71,39,117)] transition hover:bg-[rgb(239,230,255)] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {deepseek2TranslationJob
                              ? formatTranslationJobButtonLabel(
                                  deepseek2TranslationJob,
                                  "deepseek-web-2"
                                )
                              : translationProgressSummary &&
                                  translationProgressSummary.remainingEpisodes > 0
                                ? "딥시크2 이어서 번역"
                                : isDeepseek2BusyElsewhere
                                  ? "딥시크2 사용중"
                                  : "딥시크2 번역"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleRenderAllTranslatedEpisodes(manga)}
                            disabled={isMangaBusy || manga.downloaded_episodes <= 0}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {activeAction?.mangaId === manga.manga_id &&
                            activeAction.kind === "render-all" &&
                            activeProgress
                              ? `렌더 ${activeProgress.completed}/${activeProgress.total}`
                              : activeAction?.mangaId === manga.manga_id &&
                                  activeAction.kind === "render-all"
                                ? "이미지 생성 중..."
                                : "최종 이미지 남은 전체"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void toggleEpisodes(manga.manga_id)}
                            className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {isExpanded
                              ? "회차 접기"
                              : `회차 목록 (${manga.total_episodes})`}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleToggleHelp(manga.manga_id)}
                            disabled={isMangaBusy || healthLoading}
                            className="rounded-full border border-[rgb(57,68,95)] bg-[rgb(57,68,95)] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[rgb(44,53,75)] disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {healthLoading && isHelpOpen
                              ? "HELP 확인 중..."
                              : isHelpOpen
                                ? "HELP 닫기"
                                : "HELP"}
                          </button>
                        </div>
                      </div>

                      <p className="mt-2 line-clamp-2 text-sm leading-6 text-[var(--foreground)]">
                        {displaySummary || "작품 개요를 아직 가져오지 못했습니다."}
                      </p>

                      {translationProgressSummary ? (
                        <div className="mt-3 rounded-xl border border-[rgba(41,72,125,0.24)] bg-[rgb(244,248,255)] px-3 py-2">
                          <p className="text-xs font-semibold text-[rgb(32,61,112)]">
                            번역 진행 {translationProgressSummary.startedEpisodes}화
                            {translationProgressSummary.partialEpisodes > 0
                              ? ` · 미완료 ${translationProgressSummary.partialEpisodes}화`
                              : ""}
                            {translationProgressSummary.completedEpisodes > 0
                              ? ` · 완료 ${translationProgressSummary.completedEpisodes}화`
                              : ""}
                          </p>
                          <p className="mt-1 text-xs text-[rgb(57,68,95)]">
                            {translationProgressSummary.latestEpisodeNo !== null
                              ? `최근 ${translationProgressSummary.latestEpisodeNo}화 ${translationProgressSummary.latestTranslatedCount}/${translationProgressSummary.latestRecognizedCount}블럭`
                              : "최근 진행 회차 없음"}
                            {translationProgressSummary.remainingEpisodes > 0
                              ? ` · 남은 회차 ${translationProgressSummary.remainingEpisodes}화`
                              : ""}
                          </p>
                        </div>
                      ) : null}

                      {activeTranslationJobsForManga.length ? (
                        <div className="mt-3 grid gap-2">
                          {activeTranslationJobsForManga.map((job) => {
                            const jobProgressPercent = getTranslationJobProgressPercent(job);
                            return (
                              <div
                                key={`${manga.manga_id}-${job.jobKey}-inline`}
                                className="rounded-xl border border-[rgba(197,116,43,0.22)] bg-[rgb(255,251,245)] px-3 py-3"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <p className="text-sm font-semibold text-[rgb(120,70,18)]">
                                    {getTranslationModeLabel(job.mode)}
                                  </p>
                                  <p className="text-xs font-semibold text-[var(--muted)]">
                                    {job.completed}/{job.total}화
                                  </p>
                                </div>
                                <div className="mt-2 h-2 overflow-hidden rounded-full bg-[rgba(197,116,43,0.12)]">
                                  <div
                                    className="h-full rounded-full bg-[var(--accent-strong)] transition-[width] duration-300"
                                    style={{ width: `${jobProgressPercent}%` }}
                                  />
                                </div>
                                <div className="mt-2 grid gap-1 text-xs text-[var(--muted)]">
                                  <p>
                                    {job.currentEpisodeNo !== null
                                      ? `${job.currentEpisodeNo}화 진행 중`
                                      : "회차 준비 중"}
                                  </p>
                                  <p>
                                    블럭{" "}
                                    {job.currentBlockTotal !== null
                                      ? `${job.currentBlockCompleted ?? 0}/${job.currentBlockTotal}`
                                      : "집계 중"}
                                    {job.currentChunkTotal !== null &&
                                    job.currentChunkIndex !== null
                                      ? ` · 청크 ${job.currentChunkIndex}/${job.currentChunkTotal}`
                                      : ""}
                                    {job.currentChunkBlockCount
                                      ? ` · 이번 ${job.currentChunkBlockCount}블럭`
                                      : ""}
                                  </p>
                                  <p>
                                    자동 처리 {job.passthroughBlockCount}블럭
                                    {job.retryCount > 0 ? ` · 재시도 ${job.retryCount}회` : ""}
                                  </p>
                                  {job.lastRetryMessage ? <p>{job.lastRetryMessage}</p> : null}
                                  {job.lastError ? (
                                    <p className="font-semibold text-[rgb(116,40,17)]">
                                      최근 오류 {job.lastError}
                                    </p>
                                  ) : null}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      ) : null}

                      {editingTitleMangaId === manga.manga_id ? (
                        <div className="mt-3 rounded-xl border border-[rgb(214,221,235)] bg-[rgb(248,250,255)] p-4">
                          <p className="text-sm font-semibold text-[rgb(57,68,95)]">
                            제목 수정
                          </p>
                          <div className="mt-3 grid gap-3 lg:grid-cols-2">
                            <label className="grid gap-1 text-sm">
                              <span className="text-xs font-semibold text-[var(--muted)]">
                                표시 제목
                              </span>
                              <input
                                value={editingTitleKoValue}
                                onChange={(event) => setEditingTitleKoValue(event.target.value)}
                                placeholder="리스트에 우선 표시할 제목"
                                className="rounded-lg border border-[var(--line)] bg-white px-3 py-2 text-sm text-[var(--foreground)] outline-none transition focus:border-[var(--accent-strong)]"
                                disabled={isMangaBusy}
                              />
                            </label>
                            <label className="grid gap-1 text-sm">
                              <span className="text-xs font-semibold text-[var(--muted)]">
                                원제
                              </span>
                              <input
                                value={editingTitleValue}
                                onChange={(event) => setEditingTitleValue(event.target.value)}
                                placeholder="원본 제목"
                                className="rounded-lg border border-[var(--line)] bg-white px-3 py-2 text-sm text-[var(--foreground)] outline-none transition focus:border-[var(--accent-strong)]"
                                disabled={isMangaBusy}
                              />
                            </label>
                          </div>
                          <div className="mt-3 flex flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => void handleSaveMangaTitle(manga)}
                              disabled={isMangaBusy}
                              className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-3 py-1.5 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {activeAction?.mangaId === manga.manga_id &&
                              activeAction.kind === "title"
                                ? "저장 중..."
                                : "저장"}
                            </button>
                            <button
                              type="button"
                              onClick={cancelTitleEdit}
                              disabled={isMangaBusy}
                              className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              취소
                            </button>
                          </div>
                        </div>
                      ) : null}

                      {isHelpOpen ? (
                        <div className="mt-3 rounded-xl border border-[rgb(214,221,235)] bg-[rgb(248,250,255)] p-4">
                          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <p className="text-sm font-semibold text-[rgb(57,68,95)]">
                                HELP 점검
                              </p>
                              <p className="text-xs text-[var(--muted)]">
                                원본 누락, 번역 미완료, 최종 이미지 미생성을 한 번에 확인합니다.
                              </p>
                            </div>
                            <button
                              type="button"
                              onClick={() => void loadMangaHealthCheck(manga.manga_id)}
                              disabled={healthLoading}
                              className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {healthLoading ? "다시 확인 중..." : "다시 확인"}
                            </button>
                          </div>

                          {healthError ? (
                            <p className="text-sm text-[rgb(116,40,17)]">{healthError}</p>
                          ) : !healthSummary ? (
                            <p className="text-sm text-[var(--muted)]">
                              점검 데이터를 불러오는 중입니다...
                            </p>
                          ) : (
                            <div className="grid gap-3 lg:grid-cols-3">
                              <div className="rounded-lg border border-[rgb(214,221,235)] bg-white p-3">
                                <p className="text-sm font-semibold text-[var(--foreground)]">
                                  원본 이미지
                                </p>
                                <p className="mt-1 text-xs text-[var(--muted)]">
                                  정상 {healthSummary.source_ok_count}/
                                  {healthSummary.source_ok_count +
                                    healthSummary.source_missing_count}
                                  화
                                </p>
                                <p
                                  className={`mt-2 text-sm font-semibold ${
                                    healthSummary.source_missing_count > 0
                                      ? "text-[rgb(116,40,17)]"
                                      : "text-[rgb(33,94,47)]"
                                  }`}
                                >
                                  {healthSummary.source_missing_count > 0
                                    ? `누락 ${healthSummary.source_missing_count}화`
                                    : "누락 없음"}
                                </p>
                                <p className="mt-2 text-xs text-[var(--muted)]">
                                  회차 {formatEpisodeRanges(healthSummary.source_missing_episodes)}
                                </p>
                                {healthSummary.source_missing_count > 0 ? (
                                  <p className="mt-1 text-xs text-[var(--muted)]">
                                    상세{" "}
                                    {formatCheckDetailItems(
                                      healthSummary.source_missing_episodes
                                    )}
                                  </p>
                                ) : null}
                              </div>

                              <div className="rounded-lg border border-[rgb(214,221,235)] bg-white p-3">
                                <p className="text-sm font-semibold text-[var(--foreground)]">
                                  번역 상태
                                </p>
                                <p className="mt-1 text-xs text-[var(--muted)]">
                                  완료 {healthSummary.translation_complete_count}/
                                  {healthSummary.translation_complete_count +
                                    healthSummary.translation_incomplete_count}
                                  화
                                </p>
                                <p
                                  className={`mt-2 text-sm font-semibold ${
                                    healthSummary.translation_incomplete_count > 0
                                      ? "text-[rgb(116,40,17)]"
                                      : "text-[rgb(33,94,47)]"
                                  }`}
                                >
                                  {healthSummary.translation_incomplete_count > 0
                                    ? `미완료 ${healthSummary.translation_incomplete_count}화`
                                    : "전부 완료"}
                                </p>
                                <p className="mt-2 text-xs text-[var(--muted)]">
                                  회차{" "}
                                  {formatEpisodeRanges(
                                    healthSummary.translation_incomplete_episodes
                                  )}
                                </p>
                                {healthSummary.translation_incomplete_count > 0 ? (
                                  <p className="mt-1 text-xs text-[var(--muted)]">
                                    상세{" "}
                                    {formatCheckDetailItems(
                                      healthSummary.translation_incomplete_episodes
                                    )}
                                  </p>
                                ) : null}
                              </div>

                              <div className="rounded-lg border border-[rgb(214,221,235)] bg-white p-3">
                                <p className="text-sm font-semibold text-[var(--foreground)]">
                                  최종 이미지
                                </p>
                                <p className="mt-1 text-xs text-[var(--muted)]">
                                  완료 {healthSummary.render_complete_count}/
                                  {healthSummary.render_complete_count +
                                    healthSummary.render_missing_count}
                                  화
                                </p>
                                <p
                                  className={`mt-2 text-sm font-semibold ${
                                    healthSummary.render_missing_count > 0
                                      ? "text-[rgb(116,40,17)]"
                                      : "text-[rgb(33,94,47)]"
                                  }`}
                                >
                                  {healthSummary.render_missing_count > 0
                                    ? `미생성 ${healthSummary.render_missing_count}화`
                                    : "전부 생성"}
                                </p>
                                <p className="mt-2 text-xs text-[var(--muted)]">
                                  회차{" "}
                                  {formatEpisodeRanges(healthSummary.render_missing_episodes)}
                                </p>
                                {healthSummary.render_missing_count > 0 ? (
                                  <p className="mt-1 text-xs text-[var(--muted)]">
                                    상세{" "}
                                    {formatCheckDetailItems(
                                      healthSummary.render_missing_episodes
                                    )}
                                  </p>
                                ) : null}
                              </div>
                            </div>
                          )}
                        </div>
                      ) : null}

                      <div className="mt-2 flex flex-wrap gap-2 text-xs text-[var(--muted)]">
                        {manga.genres ? (
                          <span className="rounded-full border border-[var(--line)] px-3 py-1">
                            {manga.genres}
                          </span>
                        ) : null}
                        {manga.selected_candidate ? (
                          <span className="rounded-full border border-[var(--line)] px-3 py-1">
                            한글 후보 {manga.selected_candidate}
                          </span>
                        ) : null}
                        {manga.selected_jp_candidate ? (
                          <span className="rounded-full border border-[var(--line)] px-3 py-1">
                            일본어 검색어 {manga.selected_jp_candidate}
                          </span>
                        ) : null}
                        {manga.selected_jp_candidate_kind ? (
                          <span className="rounded-full border border-[var(--line)] px-3 py-1">
                            {manga.selected_jp_candidate_kind === "title"
                              ? "제목 후보"
                              : manga.selected_jp_candidate_kind === "romaji"
                                ? "로마지 후보"
                                : "키워드 후보"}
                          </span>
                        ) : null}
                        {manga.alternative_title ? (
                          <span className="rounded-full border border-[var(--line)] px-3 py-1">
                            대체 제목 있음
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </div>

                  {actionMessage?.mangaId === manga.manga_id ? (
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
                  {(() => {
                    const progressText = formatMacMiniSyncProgress(
                      macMiniSyncStatusByMangaId[manga.manga_id] ?? null
                    );
                    if (!progressText) {
                      return null;
                    }
                    return (
                      <p className="mt-2 text-xs text-[var(--muted)]">{progressText}</p>
                    );
                  })()}

                  {isExpanded ? (
                    <div className="mt-4 rounded-xl border border-gray-200 bg-white p-4">
                      <div className="mb-3 flex items-center justify-between gap-3">
                        <p className="text-sm font-semibold text-[var(--foreground)]">
                          회차 목록
                        </p>
                        <p className="text-xs text-[var(--muted)]">
                          총 {manga.total_episodes}화 · 다운로드 {manga.downloaded_episodes}화
                          {manga.skipped_episodes > 0
                            ? ` · 스킵 ${manga.skipped_episodes}화`
                            : ""}
                        </p>
                      </div>

                      {isEpisodeLoading ? (
                        <p className="text-sm text-[var(--muted)]">
                          회차 목록을 불러오는 중입니다...
                        </p>
                      ) : episodeError ? (
                        <p className="text-sm text-[rgb(116,40,17)]">{episodeError}</p>
                      ) : episodes.length ? (
                        <div className="grid gap-2">
                          {episodes.map((episode) => {
                            const hasOcrPageMismatch = hasEpisodeOcrPageMismatch(episode);
                            const isSkippedEpisodeItem = isSkippedEpisode(episode);

                            console.error("[manga list] render episode action row", {
                              mangaId: manga.manga_id,
                              episodeId: episode.id,
                              episodeNo: episode.episode_no,
                              status: episode.status,
                              skipped: isSkippedEpisodeItem,
                              downloadButtonVisible: !isSkippedEpisodeItem,
                              skipButtonVisible: true,
                            });

                            return (
                              <div
                                key={episode.id}
                                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-gray-200 px-3 py-2 text-sm"
                              >
                                <div className="space-y-1">
                                  <p className="font-semibold text-[var(--foreground)]">
                                    {episode.episode_no}화 ·{" "}
                                    {episode.episode_title || "제목 없음"}
                                  </p>
                                  <p className="text-xs text-[var(--muted)]">
                                    {isSkippedEpisodeItem
                                      ? "스킵됨 · 자동 다운로드/일괄 처리에서 제외"
                                      : episode.status === "downloaded"
                                        ? `다운로드 완료 · ${episode.image_count}장`
                                        : "다운로드 대기"}
                                  </p>
                                  <p className="text-xs text-[var(--muted)]">
                                    {isSkippedEpisodeItem
                                      ? "스킵됨 · 필요하면 스킵 해제 후 OCR부터 다시 진행"
                                      : episode.ocr_page_count > 0
                                        ? hasOcrPageMismatch
                                          ? `OCR 페이지 불일치 · ${episode.ocr_page_count}/${episode.image_count}페이지 · OCR 다시 준비 필요`
                                          : episode.ocr_status === "recognized"
                                            ? `OCR 판독 완료 · 블럭 ${episode.ocr_block_count}개`
                                            : episode.ocr_status === "error"
                                              ? `OCR 준비/판독 중 오류 있음 · ${episode.ocr_page_count}페이지 · 블럭 ${episode.ocr_block_count}개`
                                              : `OCR 준비 완료 · ${episode.ocr_page_count}페이지 · 블럭 ${episode.ocr_block_count}개`
                                        : episode.status === "downloaded"
                                          ? "OCR 미준비 · 다운로드된 페이지로 블럭 감지를 시작할 수 있습니다."
                                          : "이미지 다운로드 후 OCR 준비 가능"}
                                  </p>
                                  <p className="text-xs text-[var(--muted)]">
                                    {isSkippedEpisodeItem
                                      ? "번역 보류 · 스킵 해제 전에는 실행되지 않음"
                                      : hasOcrPageMismatch
                                        ? `번역 보류 · OCR 페이지가 ${episode.ocr_page_count}/${episode.image_count}라 다시 준비 필요`
                                        : episode.recognized_block_count > 0
                                          ? episode.translation_status === "translated"
                                            ? `번역 완료 · ${episode.translated_block_count}/${episode.recognized_block_count}블럭`
                                            : episode.translated_block_count > 0
                                              ? `번역 진행 중 · ${episode.translated_block_count}/${episode.recognized_block_count}블럭`
                                              : "번역 미실행 · OCR 판독 후 한국어 번역 가능"
                                          : "원문 인식 후 번역 가능"}
                                  </p>
                                  <p className="text-xs text-[var(--muted)]">
                                    {isSkippedEpisodeItem
                                      ? "최종 이미지 미생성 · 스킵 해제 후 생성 가능"
                                      : episode.render_status === "rendered"
                                        ? `최종 이미지 완료 · ${episode.rendered_page_count}/${episode.image_count}장`
                                        : episode.rendered_page_count > 0
                                          ? `최종 이미지 일부 생성 · ${episode.rendered_page_count}/${episode.image_count}장`
                                          : "최종 이미지 미생성"}
                                  </p>
                                </div>
                                <div className="flex flex-wrap items-center gap-2">
                                  {!isSkippedEpisodeItem ? (
                                    <button
                                      type="button"
                                      onClick={() => void handleDownloadEpisode(manga, episode)}
                                      disabled={isMangaBusy}
                                      className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                                    >
                                      {downloadingEpisodeId === episode.id
                                        ? "다운로드 중..."
                                        : episode.image_count > 0
                                          ? "회차 다시 다운로드"
                                          : "회차 다운로드"}
                                    </button>
                                  ) : null}
                                  <button
                                    type="button"
                                    onClick={() => void handleToggleEpisodeSkip(manga, episode)}
                                    disabled={isMangaBusy}
                                    className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-60 ${
                                      isSkippedEpisodeItem
                                        ? "border-[rgb(57,68,95)] bg-[rgb(244,248,255)] text-[rgb(57,68,95)] hover:bg-[rgb(230,239,255)]"
                                        : "border-[rgb(178,72,72)] bg-[rgb(255,241,241)] text-[rgb(145,46,46)] hover:bg-[rgb(255,229,229)]"
                                    }`}
                                  >
                                    {skippingEpisodeId === episode.id
                                      ? isSkippedEpisodeItem
                                        ? "해제 중..."
                                        : "스킵 중..."
                                      : isSkippedEpisodeItem
                                        ? "스킵 해제"
                                        : "회차 스킵"}
                                  </button>
                                {episode.status === "downloaded" ? (
                                  <button
                                    type="button"
                                    onClick={() => void handlePrepareEpisodeOcr(manga, episode)}
                                    disabled={isMangaBusy}
                                    className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-3 py-1.5 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                                  >
                                    {preparingEpisodeId === episode.id
                                      ? "OCR 준비 중..."
                                      : episode.ocr_page_count > 0
                                        ? "OCR 다시 준비"
                                        : "OCR 준비"}
                                  </button>
                                ) : null}
                                {episode.status === "downloaded" &&
                                episode.ocr_page_count > 0 &&
                                !hasOcrPageMismatch ? (
                                  <button
                                    type="button"
                                    onClick={() => void handleRunEpisodeOcr(manga, episode)}
                                    disabled={isMangaBusy}
                                    className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                                  >
                                    {runningEpisodeId === episode.id
                                      ? "OCR 판독 중..."
                                      : episode.ocr_status === "recognized"
                                        ? "OCR 다시 판독"
                                        : "OCR 판독"}
                                  </button>
                                ) : null}
                                {episode.status === "downloaded" &&
                                episode.recognized_block_count > 0 &&
                                !hasOcrPageMismatch ? (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        void handleTranslateEpisodeOcr(manga, episode, "local")
                                      }
                                      disabled={isMangaBusy}
                                      className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                                    >
                                      {translatingEpisodeId === episode.id
                                        ? "번역 중..."
                                        : episode.translation_status === "translated"
                                          ? "번역 다시"
                                          : "번역"}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        void handleTranslateEpisodeOcr(
                                          manga,
                                          episode,
                                          "deepseek-web"
                                        )
                                      }
                                      disabled={isMangaBusy || isDeepseek1BusyElsewhere}
                                      className="rounded-full border border-[rgb(41,72,125)] bg-[rgb(239,245,255)] px-3 py-1.5 text-xs font-semibold text-[rgb(32,61,112)] transition hover:bg-[rgb(226,236,255)] disabled:cursor-not-allowed disabled:opacity-60"
                                    >
                                      {translatingEpisodeId === episode.id
                                        ? "딥시크1 번역 중..."
                                        : "딥시크1 번역"}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        void handleTranslateEpisodeOcr(
                                          manga,
                                          episode,
                                          "deepseek-web-2"
                                        )
                                      }
                                      disabled={isMangaBusy || isDeepseek2BusyElsewhere}
                                      className="rounded-full border border-[rgb(80,51,126)] bg-[rgb(247,241,255)] px-3 py-1.5 text-xs font-semibold text-[rgb(71,39,117)] transition hover:bg-[rgb(239,230,255)] disabled:cursor-not-allowed disabled:opacity-60"
                                    >
                                      {translatingEpisodeId === episode.id
                                        ? "딥시크2 번역 중..."
                                        : "딥시크2 번역"}
                                    </button>
                                  </>
                                ) : null}
                                {!isSkippedEpisodeItem &&
                                episode.translation_status === "translated" &&
                                !hasOcrPageMismatch ? (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      void handleRenderTranslatedEpisode(manga, episode)
                                    }
                                    disabled={isMangaBusy}
                                    className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                                  >
                                    {renderingEpisodeId === episode.id
                                      ? "최종 이미지 생성 중..."
                                      : episode.render_status === "rendered"
                                        ? "최종 이미지 다시 생성"
                                        : "최종 이미지 생성"}
                                  </button>
                                ) : null}
                                {episode.image_count > 0 ? (
                                  <Link
                                    href={`/manga/${manga.manga_id}/episodes/${episode.id}`}
                                    className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb]"
                                  >
                                    로컬 뷰
                                  </Link>
                                ) : null}
                                <a
                                  href={episode.episode_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[#f8ebcb]"
                                >
                                  원본 보기
                                </a>
                              </div>
                            </div>
                            );
                          })}
                        </div>
                      ) : (
                        <p className="text-sm text-[var(--muted)]">
                          아직 회차 목록이 없습니다. 먼저 목록 업데이트를 눌러주세요.
                        </p>
                      )}
                    </div>
                  ) : null}
                </article>
              );
            })}
            </div>
            {renderPaginationControls("bottom")}
          </>
        ) : (
          <div className="flex flex-1 items-center justify-center rounded-lg border-2 border-dashed border-gray-200 p-8 text-gray-400">
            <p>저장된 만화가 없습니다. 검색을 통해 만화를 추가해 보세요.</p>
          </div>
        )}
      </div>

      {translationJobCards.length ? (
        <div className="pointer-events-none fixed bottom-4 right-4 z-40 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-3">
          {translationJobCards.map((job) => {
            const jobManga = mangas.find((manga) => manga.manga_id === job.mangaId) ?? null;
            const jobTitle =
              jobManga?.title_ko ||
              jobManga?.selected_candidate ||
              jobManga?.source_title_input ||
              jobManga?.title ||
              "제목 확인 중";
            const jobProgressPercent =
              job.total > 0 ? Math.min((job.completed / job.total) * 100, 100) : 0;

            return (
              <section
                key={job.jobKey}
                className="pointer-events-auto rounded-2xl border border-[rgba(197,116,43,0.22)] bg-white/95 p-4 shadow-[0_18px_45px_rgba(18,31,54,0.18)] backdrop-blur"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--accent-strong)]">
                      {getTranslationModeLabel(job.mode)}
                    </p>
                    <p className="mt-1 line-clamp-2 text-sm font-semibold text-[var(--foreground)]">
                      {jobTitle}
                    </p>
                  </div>
                  <p className="shrink-0 text-xs font-semibold text-[var(--muted)]">
                    {job.completed}/{job.total}
                  </p>
                </div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-[rgba(197,116,43,0.12)]">
                  <div
                    className="h-full rounded-full bg-[var(--accent-strong)] transition-[width] duration-300"
                    style={{ width: `${jobProgressPercent}%` }}
                  />
                </div>
                <p className="mt-3 text-xs text-[var(--muted)]">
                  {job.currentEpisodeNo !== null
                    ? `${job.currentEpisodeNo}화 진행 중`
                    : "번역 대상을 준비 중입니다."}
                </p>
                <div className="mt-2 grid gap-1 text-xs text-[var(--muted)]">
                  <p>
                    블럭{" "}
                    {job.currentBlockTotal !== null
                      ? `${job.currentBlockCompleted ?? 0}/${job.currentBlockTotal}`
                      : "집계 중"}
                  </p>
                  <p>
                    청크{" "}
                    {job.currentChunkTotal !== null && job.currentChunkIndex !== null
                      ? `${job.currentChunkIndex}/${job.currentChunkTotal}`
                      : "대기 중"}
                    {job.currentChunkBlockCount
                      ? ` · 이번 ${job.currentChunkBlockCount}블럭`
                      : ""}
                  </p>
                  <p>
                    자동 처리 {job.passthroughBlockCount}블럭
                    {job.retryCount > 0 ? ` · 재시도 ${job.retryCount}회` : ""}
                  </p>
                  {job.lastRetryMessage ? <p>{job.lastRetryMessage}</p> : null}
                  {job.lastError ? (
                    <p className="text-[rgb(116,40,17)]">최근 오류 {job.lastError}</p>
                  ) : null}
                </div>
              </section>
            );
          })}
        </div>
      ) : null}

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
            {activeManga ? (
              <p className="mt-2 text-sm font-semibold text-[var(--accent-strong)]">
                {activeManga.title_ko ||
                  activeManga.selected_candidate ||
                  activeManga.source_title_input ||
                  activeManga.title}
              </p>
            ) : null}
            {activeProgress ? (
              <div className="mt-4 text-left">
                <div className="mb-2 flex items-center justify-between text-xs font-semibold text-[var(--muted)]">
                  <span>
                    진행 상황 {activeProgress.completed}/{activeProgress.total}
                  </span>
                  <span>{Math.round(progressPercent)}%</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-[rgba(197,116,43,0.14)]">
                  <div
                    className="h-full rounded-full bg-[var(--accent-strong)] transition-[width] duration-300"
                    style={{ width: `${progressPercent}%` }}
                  />
                </div>
                <p className="mt-2 text-xs text-[var(--muted)]">
                  {activeAction?.kind === "ocr-all"
                    ? activeProgress.currentEpisodeNo !== null
                      ? `${activeProgress.currentEpisodeNo}화까지 OCR 준비를 마쳤습니다.`
                      : "곧 첫 회차 OCR 준비를 시작합니다."
                    : activeAction?.kind === "ocr-run-all"
                      ? activeProgress.currentEpisodeNo !== null
                        ? `${activeProgress.currentEpisodeNo}화까지 OCR 판독을 마쳤습니다.`
                        : "곧 첫 회차 OCR 판독을 시작합니다."
                    : activeAction?.kind === "render-all"
                      ? activeProgress.currentEpisodeNo !== null
                        ? `${activeProgress.currentEpisodeNo}화까지 최종 이미지를 만들었습니다.`
                        : "곧 첫 회차 최종 이미지 생성을 시작합니다."
                    : activeProgress.currentEpisodeNo !== null
                      ? `${activeProgress.currentEpisodeNo}화까지 다운로드했습니다.`
                      : "곧 첫 회차 다운로드를 시작합니다."}
                </p>
              </div>
            ) : null}
            {activeAction?.kind === "macmini-sync" ? (
              (() => {
                const progressText = formatMacMiniSyncProgress(
                  activeAction.mangaId
                    ? macMiniSyncStatusByMangaId[activeAction.mangaId] ?? null
                    : null
                );
                if (!progressText) {
                  return null;
                }
                return (
                  <p className="mt-4 text-xs text-[var(--muted)]">{progressText}</p>
                );
              })()
            ) : null}
            <p className="mt-3 text-xs text-[var(--muted)]">
              작업이 끝날 때까지 다른 버튼은 잠시 막아둡니다.
            </p>
          </div>
        </div>
      ) : null}

      <JpTitleCandidateSelector />
    </main>
  );
}
