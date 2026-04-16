import type { RawHit } from "@/features/title-search/types";
import type { NarouSearchResponse } from "@/features/narou-search/types";
import type { MangaSiteSearchResponse } from "@/features/manga-search/types";

export type SearchTarget = "novel" | "manga";

export type JpCandidateRequest = {
  normalized_ko: string;
  raw_hits?: RawHit[];
};

export type JpCandidateResponse = {
  normalized_ko: string;
  candidates_jp: string[];
  keyword_candidates_jp: string[];
  romaji_candidates_jp: string[];
};

export type JpCandidateErrorResponse = {
  detail?: string;
};

export type SavedTitleSelection = {
  search_target: SearchTarget;
  source_title_input: string | null;
  corrected_query: string | null;
  estimated_title: string | null;
  selected_candidate: string | null;
  jp_candidate_response: JpCandidateResponse | null;
  jp_candidate_modal_open: boolean;
  selected_jp_candidate: string | null;
  selected_jp_candidate_kind: "title" | "keyword" | "romaji" | null;
  narou_search_response: NarouSearchResponse | null;
  narou_search_history: NarouSearchResponse[];
  manga_search_response: MangaSiteSearchResponse | null;
  manga_search_history: MangaSiteSearchResponse[];
  selected_narou_ncode: string | null;
  saved_at: string;
};
