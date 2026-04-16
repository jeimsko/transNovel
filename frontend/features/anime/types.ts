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

export type AddAnimeLibraryRequest = {
  url: string;
  episode_no?: number | null;
  prefer_sd_m3u8?: boolean;
  dry_run?: boolean;
};
