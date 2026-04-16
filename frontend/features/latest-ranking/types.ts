export type LatestRankingPeriod = "monthly" | "yearly";
export type LatestRankingGenre = 201 | 202;

export type LatestRankingItem = {
  rank: number;
  ranking_point: number | null;
  ncode: string;
  title: string;
  writer: string;
  story: string;
  keyword: string;
  genre: number | null;
  biggenre: number | null;
  general_firstup: string | null;
  general_lastup: string | null;
  total_episode_count: number | null;
  global_point: number | null;
  fav_novel_cnt: number | null;
  narou_url: string;
};

export type LatestRankingResponse = {
  period: LatestRankingPeriod;
  genre: LatestRankingGenre;
  genre_label: string;
  month: string | null;
  item_count: number;
  items: LatestRankingItem[];
  fetched_at: string;
};
