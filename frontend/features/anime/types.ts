export type AnimeLibraryEpisodeEntry = {
  id: number;
  anime_id: number;
  episode_no: number;
  episode_title: string;
  episode_url: string;
  m3u8_url: string;
  subtitle_url: string | null;
  thumbnail: string | null;
  is_watched: boolean;
  reg_date: string | null;
  updated_at: string | null;
};

export type AnimeLibraryEntry = {
  id: number;
  title: string;
  m3u8_url: string;
  subtitle_url: string | null;
  original_url: string;
  thumbnail: string | null;
  is_watched: boolean;
  episode_count: number;
  latest_episode_no: number | null;
  latest_episode_title: string | null;
  latest_episode_url: string | null;
  reg_date: string | null;
  updated_at: string | null;
  episodes: AnimeLibraryEpisodeEntry[];
};

export type AnimeLibraryListResponse = {
  items: AnimeLibraryEntry[];
};

export type AnimeLibraryEntryResponse = AnimeLibraryEntry & {
  message?: string | null;
};

export type AnimeLibraryDeleteResponse = {
  id: number;
  deleted: boolean;
};

export type AnimeLibraryMacMiniSyncResponse = {
  anime: AnimeLibraryEntry;
  anime_id: number;
  db_synced: boolean;
  db_exit_code: number;
  db_summary: string | null;
  progress?: {
    stage?: "db" | "storage";
    status?: "running" | "completed" | "failed";
    updated_at?: string;
    current_table?: string | null;
    total_tables?: number | null;
    done_tables?: number | null;
    substage?: string | null;
    substage_total_files?: number | null;
    substage_transferred_files?: number | null;
    overall_total_files?: number | null;
    overall_transferred_files?: number | null;
    last_file?: string | null;
    anime_id?: number | null;
    manga_id?: string | null;
  } | null;
};

export type AddAnimeLibraryRequest = {
  url: string;
  episode_no?: number | null;
  prefer_sd_m3u8?: boolean;
  dry_run?: boolean;
};
