export type JpTitleTranslationRequest = {
  titles: string[];
};

export type JpTitleTranslationItem = {
  title_jp: string;
  title_ko: string | null;
};

export type JpTitleTranslationResponse = {
  items: JpTitleTranslationItem[];
};

export type CachedJpTitleTranslationItem = {
  title_jp: string;
  title_ko: string | null;
  status: string;
  updated_at: string | null;
};

export type CachedJpTitleTranslationResponse = {
  items: CachedJpTitleTranslationItem[];
};
