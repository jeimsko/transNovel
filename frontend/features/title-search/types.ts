export type RawHit = {
  query_used: string;
  title: string;
  snippet: string;
  url: string;
};

export type TitleSearchResponse = {
  title_input: string;
  corrected_query: string | null;
  estimated_title: string | null;
  title_candidates: string[];
  raw_hits: RawHit[];
};

export type TitleSearchPayload = {
  title_input: string;
};

export type TitleSearchErrorResponse = {
  detail?: string;
};
