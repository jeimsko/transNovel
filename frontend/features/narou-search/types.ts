export type NarouSearchRequest = {
  query: string;
};

export type NarouNovelSummary = {
  title: string;
  translated_title_ko?: string | null;
  ncode: string;
  writer: string;
  writer_ko?: string | null;
  story: string;
  story_ko?: string | null;
  keyword: string;
  genre: number | null;
  biggenre: number | null;
  general_firstup: string | null;
  general_lastup: string | null;
  general_all_no: number | null;
  global_point: number | null;
  fav_novel_cnt: number | null;
};

export type NarouSearchResponse = {
  query: string;
  strategy: "title" | "all" | "ncode";
  allcount: number;
  items: NarouNovelSummary[];
};

export type NarouSearchErrorResponse = {
  detail?: string;
};
