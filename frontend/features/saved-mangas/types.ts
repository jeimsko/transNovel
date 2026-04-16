export type LibraryMangaUpsertRequest = {
  title: string;
  title_ko?: string | null;
  url: string;
  thumbnail?: string | null;
  provider?: string;
  summary?: string | null;
  summary_ko?: string | null;
  alternative_title?: string | null;
  author?: string | null;
  artist?: string | null;
  genres?: string | null;
  status?: string | null;
  serialization?: string | null;
  source_title_input?: string | null;
  corrected_query?: string | null;
  selected_candidate?: string | null;
  selected_jp_candidate?: string | null;
  selected_jp_candidate_kind?: "title" | "keyword" | "romaji" | null;
};

export type LibraryMangaTitleUpdateRequest = {
  title: string;
  title_ko?: string | null;
};

export type SavedMangaEntry = {
  manga_id: string;
  title: string;
  title_ko: string | null;
  url: string;
  thumbnail: string | null;
  provider: string;
  summary: string | null;
  summary_ko: string | null;
  alternative_title: string | null;
  author: string | null;
  artist: string | null;
  genres: string | null;
  status: string | null;
  serialization: string | null;
  source_title_input: string | null;
  corrected_query: string | null;
  selected_candidate: string | null;
  selected_jp_candidate: string | null;
  selected_jp_candidate_kind: "title" | "keyword" | "romaji" | null;
  total_episodes: number;
  downloaded_episodes: number;
  pending_episodes: number;
  skipped_episodes: number;
  created_at: string | null;
  updated_at: string | null;
};

export type SavedMangaEpisode = {
  id: number;
  manga_id: string;
  episode_no: number;
  episode_title: string;
  episode_url: string;
  status: "pending" | "downloaded" | "skipped" | string;
  image_count: number;
  ocr_page_count: number;
  ocr_block_count: number;
  recognized_block_count: number;
  translated_block_count: number;
  rendered_page_count: number;
  ocr_status: "not_started" | "ready" | "prepared" | "error" | string;
  ocr_detection_source: string | null;
  translation_status: "not_started" | "partial" | "translated" | string;
  render_status: "not_started" | "partial" | "rendered" | string;
  created_at: string | null;
  updated_at: string | null;
};

export type SavedMangaOcrBlock = {
  id: number;
  page_id: number;
  block_no: number;
  bbox_x: number;
  bbox_y: number;
  bbox_width: number;
  bbox_height: number;
  text_original: string | null;
  text_translated: string | null;
  confidence: number | null;
  detection_source: string;
  created_at: string | null;
  updated_at: string | null;
};

export type SavedMangaOcrPage = {
  id: number;
  episode_id: number;
  manga_id: string;
  page_no: number;
  image_url: string | null;
  image_path: string;
  width: number | null;
  height: number | null;
  status: string;
  last_error: string | null;
  block_count: number;
  blocks: SavedMangaOcrBlock[];
  created_at: string | null;
  updated_at: string | null;
};

export type PrepareLibraryMangaEpisodeOcrResponse = {
  manga_id: string;
  episode: SavedMangaEpisode;
  page_count: number;
  block_count: number;
  lane?: number | null;
};

export type RunLibraryMangaEpisodeOcrResponse = {
  manga_id: string;
  episode: SavedMangaEpisode;
  page_count: number;
  block_count: number;
  recognized_block_count: number;
  lane?: number | null;
};

export type TranslateLibraryMangaEpisodeOcrResponse = {
  manga_id: string;
  episode: SavedMangaEpisode;
  recognized_block_count: number;
  translated_block_count: number;
};

export type LibraryMangaEpisodeOcrTranslationStatus = {
  manga_id: string;
  episode_id: number;
  episode_no: number | null;
  state: "idle" | "running" | "partial" | "completed" | "error" | string;
  total_blocks: number;
  completed_blocks: number;
  passthrough_block_count: number;
  current_chunk_index: number;
  total_chunks: number;
  current_chunk_block_count: number;
  retry_count: number;
  last_retry_message: string | null;
  last_error: string | null;
  updated_at: string | null;
};

export type MangaOcrBatchJobStage = "prepare" | "run";

export type MangaOcrBatchJobStatus = {
  job_key: string;
  manga_id: string;
  stage: MangaOcrBatchJobStage | string;
  lane: number;
  status: "running" | "stopping" | "stopped" | "completed" | "completed_with_failures" | "failed" | "interrupted" | string;
  planned_episode_count: number;
  completed_episode_count: number;
  failed_episode_count: number;
  current_episode_no: number | null;
  last_completed_episode_no: number | null;
  last_error: string | null;
  stopped_reason: string | null;
  started_at: string | null;
  updated_at: string | null;
  finished_at: string | null;
};

export type MangaOcrBatchJobListResponse = {
  items: MangaOcrBatchJobStatus[];
};

export type MangaOcrBatchJobStartRequest = {
  stage: MangaOcrBatchJobStage;
  lane?: number | null;
};

export type MangaOcrBatchJobStopRequest = {
  stage: MangaOcrBatchJobStage;
  lane?: number | null;
};

export type RenderLibraryMangaEpisodeResponse = {
  manga_id: string;
  episode: SavedMangaEpisode;
  rendered_page_count: number;
  output_dir: string;
  sample_paths: string[];
  overlay_block_count: number;
  footer_block_count: number;
  skipped_block_count: number;
};

export type SavedMangaEpisodeOcrDetail = {
  manga_id: string;
  episode: SavedMangaEpisode;
  page_count: number;
  block_count: number;
  items: SavedMangaOcrPage[];
};

export type SavedMangaViewerPage = {
  page_no: number;
  image_src: string;
  mode: string;
};

export type SavedMangaEpisodeViewer = {
  manga_id: string;
  episode: SavedMangaEpisode;
  manga_title: string;
  manga_title_ko: string | null;
  view_mode: string;
  available_modes: string[];
  page_count: number;
  items: SavedMangaViewerPage[];
};

export type RefreshLibraryMangaResponse = {
  manga: SavedMangaEntry;
  fetched_count: number;
};

export type SyncLibraryMangaStorageResponse = {
  manga: SavedMangaEntry;
  synced_episode_count: number;
  image_upsert_count: number;
  updated_ocr_page_count: number;
  missing_storage_episode_count: number;
};

export type SyncLibraryMangaMacMiniResponse = {
  manga: SavedMangaEntry;
  manga_id: string;
  db_synced: boolean;
  storage_synced: boolean;
  db_exit_code: number;
  storage_exit_code: number;
  db_summary: string | null;
  storage_summary: string | null;
  progress?: MacMiniSyncProgress | null;
};

export type MacMiniSyncProgress = {
  stage?: "db" | "storage";
  status?: "running" | "completed" | "failed";
  updated_at?: string;
  current_table?: string | null;
  total_tables?: number | null;
  done_tables?: number | null;
  substage?: "manga" | "rendered" | null;
  substage_total_files?: number | null;
  substage_transferred_files?: number | null;
  overall_total_files?: number | null;
  overall_transferred_files?: number | null;
  last_file?: string | null;
};

export type MacMiniSyncStatusResponse = {
  manga_id: string;
  progress: MacMiniSyncProgress;
};

export type DeleteLibraryMangaResponse = {
  manga_id: string;
  deleted: boolean;
  removed_source_dir: boolean;
  removed_rendered_dir: boolean;
  source_dir: string;
  rendered_dir: string;
};

export type LibraryMangaCheckEpisodeItem = {
  episode_id: number;
  episode_no: number;
  episode_title: string;
  expected_count: number;
  actual_count: number;
};

export type LibraryMangaHealthCheck = {
  manga_id: string;
  source_ok_count: number;
  source_missing_count: number;
  source_missing_episodes: LibraryMangaCheckEpisodeItem[];
  translation_complete_count: number;
  translation_incomplete_count: number;
  translation_incomplete_episodes: LibraryMangaCheckEpisodeItem[];
  render_complete_count: number;
  render_missing_count: number;
  render_missing_episodes: LibraryMangaCheckEpisodeItem[];
};

export type MangaEpisodeDownloadInfo = {
  episode_id: number;
  episode_no: number;
  episode_title: string;
  image_count: number;
};

export type DownloadNextLibraryMangaResponse = {
  manga: SavedMangaEntry;
  episode: MangaEpisodeDownloadInfo;
};

export type MangaEpisodeSkipResponse = {
  manga: SavedMangaEntry;
  episode: SavedMangaEpisode;
  skipped: boolean;
};

export type DownloadLibraryMangaBatchResponse = {
  manga: SavedMangaEntry;
  episodes: MangaEpisodeDownloadInfo[];
  requested_episode_count: number | null;
  downloaded_episode_count: number;
  stopped_reason: string | null;
};
