export type MangaSiteSearchRequest = {
  query: string;
};

export type MangaSiteSearchItem = {
  title: string;
  url: string;
  source: string;
  thumbnail?: string | null;
  summary?: string | null;
};

export type MangaSiteSearchResponse = {
  query: string;
  provider: "placeholder" | "backend" | "crawled-site";
  allcount: number;
  items: MangaSiteSearchItem[];
  message: string;
};

export type MangaSiteSearchErrorResponse = {
  detail?: string;
};
