import type { NarouNovelSummary } from "@/features/narou-search/types";

export type LibraryNovelUpsertRequest = NarouNovelSummary & {
  source_title_input: string | null;
  corrected_query: string | null;
  selected_candidate: string | null;
  selected_jp_candidate: string | null;
  selected_jp_candidate_kind: "title" | "keyword" | "romaji" | null;
};

export type TranslationJobStatus = {
  ncode: string;
  status: "running" | "stopping" | "stopped" | "completed" | "failed";
  requested_episode_count: number | null;
  planned_episode_count: number;
  translated_episode_count: number;
  failed_episode_count: number;
  current_episode_no: number | null;
  last_completed_episode_no: number | null;
  last_error: string | null;
  stopped_reason: string | null;
  started_at: string | null;
  updated_at: string | null;
  finished_at: string | null;
};

export type SavedNovelEntry = LibraryNovelUpsertRequest & {
  total_episode_count: number | null;
  raw_downloaded_episode_count: number;
  translated_episode_count: number;
  downloaded_episode_count: number;
  latest_downloaded_episode_no: number | null;
  translation_job: TranslationJobStatus | null;
  added_at: string;
  created_at: string | null;
  updated_at: string | null;
};

export type TranslationTermEntry = {
  id: number;
  scope_ncode: string;
  source_jp: string;
  target_ko: string;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type SavedNovelDetail = SavedNovelEntry & {
  translation_terms: TranslationTermEntry[];
};

export type DownloadedEpisodeInfo = {
  ncode: string;
  episode_no: number;
  episode_title: string;
  episode_title_ko: string | null;
  episode_url: string;
  chunk_count: number;
};

export type DownloadNextEpisodeResponse = {
  novel: SavedNovelEntry;
  episode: DownloadedEpisodeInfo;
};

export type TranslateNextEpisodeResponse = {
  novel: SavedNovelEntry;
  episode: DownloadedEpisodeInfo;
};

export type RawBatchDownloadResponse = {
  novel: SavedNovelEntry;
  episodes: DownloadedEpisodeInfo[];
  requested_episode_count: number;
  downloaded_episode_count: number;
  throttle_seconds: number;
  stopped_reason: string | null;
};

export type TranslateBatchResponse = {
  novel: SavedNovelEntry;
  episodes: DownloadedEpisodeInfo[];
  requested_episode_count: number;
  translated_episode_count: number;
  stopped_reason: string | null;
};

export type TranslationJobStartRequest = {
  episode_count?: number | null;
};

export type RefreshLibraryNovelInfoResponse = {
  novel: SavedNovelEntry;
  refreshed_at: string;
};

export type SavedNovelEpisode = {
  ncode: string;
  episode_no: number;
  episode_title: string;
  episode_title_ko: string | null;
  episode_url: string | null;
  body: string;
  body_translated: string | null;
  downloaded_at: string | null;
  updated_at: string | null;
};

export function toLibraryNovelUpsertRequest(
  novel: NarouNovelSummary,
  metadata: {
    source_title_input: string | null;
    corrected_query: string | null;
    selected_candidate: string | null;
    selected_jp_candidate: string | null;
    selected_jp_candidate_kind: "title" | "keyword" | "romaji" | null;
  }
): LibraryNovelUpsertRequest {
  return {
    ...novel,
    source_title_input: metadata.source_title_input,
    corrected_query: metadata.corrected_query,
    selected_candidate: metadata.selected_candidate,
    selected_jp_candidate: metadata.selected_jp_candidate,
    selected_jp_candidate_kind: metadata.selected_jp_candidate_kind,
  };
}
