import type { SavedTitleSelection } from "../types";
import type { NarouSearchResponse } from "@/features/narou-search/types";
import type { MangaSiteSearchResponse } from "@/features/manga-search/types";

import {
  TITLE_SELECTION_STORAGE_KEY,
} from "./save-title-selection";

function normalizeNarouSearchResponse(
  rawNarouSearchResponse: unknown
): NarouSearchResponse | null {
  if (
    !rawNarouSearchResponse ||
    typeof rawNarouSearchResponse !== "object" ||
    Array.isArray(rawNarouSearchResponse)
  ) {
    return null;
  }

  const source = rawNarouSearchResponse as Record<string, unknown>;

  return {
    query: typeof source.query === "string" ? source.query : "",
    strategy:
      source.strategy === "title" ||
      source.strategy === "all" ||
      source.strategy === "ncode"
        ? source.strategy
        : "title",
    allcount: typeof source.allcount === "number" ? source.allcount : 0,
    items: Array.isArray(source.items)
      ? source.items
          .flatMap((item) => {
            if (!item || typeof item !== "object" || Array.isArray(item)) {
              return [];
            }

            const objectItem = item as Record<string, unknown>;
            const normalizedItem = {
              title:
                typeof objectItem.title === "string" ? objectItem.title : "",
              translated_title_ko:
                typeof objectItem.translated_title_ko === "string"
                  ? objectItem.translated_title_ko
                  : null,
              ncode:
                typeof objectItem.ncode === "string" ? objectItem.ncode : "",
              writer:
                typeof objectItem.writer === "string" ? objectItem.writer : "",
              story:
                typeof objectItem.story === "string" ? objectItem.story : "",
              keyword:
                typeof objectItem.keyword === "string" ? objectItem.keyword : "",
              genre:
                typeof objectItem.genre === "number" ? objectItem.genre : null,
              biggenre:
                typeof objectItem.biggenre === "number" ? objectItem.biggenre : null,
              general_firstup:
                typeof objectItem.general_firstup === "string"
                  ? objectItem.general_firstup
                  : null,
              general_lastup:
                typeof objectItem.general_lastup === "string"
                  ? objectItem.general_lastup
                  : null,
              general_all_no:
                typeof objectItem.general_all_no === "number"
                  ? objectItem.general_all_no
                  : null,
              global_point:
                typeof objectItem.global_point === "number"
                  ? objectItem.global_point
                  : null,
              fav_novel_cnt:
                typeof objectItem.fav_novel_cnt === "number"
                  ? objectItem.fav_novel_cnt
                  : null,
            };

            return normalizedItem.title && normalizedItem.ncode
              ? [normalizedItem]
              : [];
          })
      : [],
  };
}

function normalizeMangaSearchResponse(
  rawMangaSearchResponse: unknown
): MangaSiteSearchResponse | null {
  if (
    !rawMangaSearchResponse ||
    typeof rawMangaSearchResponse !== "object" ||
    Array.isArray(rawMangaSearchResponse)
  ) {
    return null;
  }

  const source = rawMangaSearchResponse as Record<string, unknown>;

  return {
    query: typeof source.query === "string" ? source.query : "",
    provider:
      source.provider === "backend" ||
      source.provider === "crawled-site" ||
      source.provider === "placeholder"
        ? source.provider
        : "placeholder",
    allcount: typeof source.allcount === "number" ? source.allcount : 0,
    items: Array.isArray(source.items)
      ? source.items.flatMap((item) => {
          if (!item || typeof item !== "object" || Array.isArray(item)) {
            return [];
          }

          const objectItem = item as Record<string, unknown>;
          const normalizedItem = {
            title:
              typeof objectItem.title === "string" ? objectItem.title : "",
            url: typeof objectItem.url === "string" ? objectItem.url : "",
            source:
              typeof objectItem.source === "string"
                ? objectItem.source
                : "placeholder",
            thumbnail:
              typeof objectItem.thumbnail === "string"
                ? objectItem.thumbnail
                : null,
            summary:
              typeof objectItem.summary === "string"
                ? objectItem.summary
                : null,
          };

          return normalizedItem.title && normalizedItem.url ? [normalizedItem] : [];
        })
      : [],
    message:
      typeof source.message === "string"
        ? source.message
        : "만화 사이트 검색 결과가 없습니다.",
  };
}

export function readTitleSelectionSnapshot(): string | null {
  if (typeof window === "undefined") {
    return null;
  }

  return window.sessionStorage.getItem(TITLE_SELECTION_STORAGE_KEY);
}

export function parseTitleSelectionSnapshot(
  rawValue: string | null
): SavedTitleSelection | null {
  if (!rawValue) {
    return null;
  }

  try {
    const parsed = JSON.parse(rawValue) as Partial<SavedTitleSelection>;
    const rawJpCandidateResponse = parsed.jp_candidate_response;
    const normalizedJpCandidateResponse =
      rawJpCandidateResponse &&
      typeof rawJpCandidateResponse === "object" &&
      !Array.isArray(rawJpCandidateResponse)
        ? {
            normalized_ko:
              typeof rawJpCandidateResponse.normalized_ko === "string"
                ? rawJpCandidateResponse.normalized_ko
                : "",
            candidates_jp: Array.isArray(rawJpCandidateResponse.candidates_jp)
              ? rawJpCandidateResponse.candidates_jp
                  .map((item) => String(item))
                  .filter(Boolean)
              : [],
            keyword_candidates_jp: Array.isArray(rawJpCandidateResponse.keyword_candidates_jp)
              ? rawJpCandidateResponse.keyword_candidates_jp
                  .map((item) => String(item))
                  .filter(Boolean)
              : [],
            romaji_candidates_jp: Array.isArray(rawJpCandidateResponse.romaji_candidates_jp)
              ? rawJpCandidateResponse.romaji_candidates_jp
                  .map((item) => String(item))
                  .filter(Boolean)
              : [],
          }
        : null;
    const normalizedNarouSearchResponse = normalizeNarouSearchResponse(
      parsed.narou_search_response
    );
    const normalizedNarouSearchHistory = Array.isArray(parsed.narou_search_history)
      ? parsed.narou_search_history
          .map((item) => normalizeNarouSearchResponse(item))
          .filter((item): item is NarouSearchResponse => Boolean(item))
      : normalizedNarouSearchResponse
        ? [normalizedNarouSearchResponse]
        : [];
    const normalizedMangaSearchResponse = normalizeMangaSearchResponse(
      parsed.manga_search_response
    );
    const normalizedMangaSearchHistory = Array.isArray(parsed.manga_search_history)
      ? parsed.manga_search_history
          .map((item) => normalizeMangaSearchResponse(item))
          .filter((item): item is MangaSiteSearchResponse => Boolean(item))
      : normalizedMangaSearchResponse
        ? [normalizedMangaSearchResponse]
        : [];

    return {
      search_target: parsed.search_target === "manga" ? "manga" : "novel",
      source_title_input: parsed.source_title_input ?? null,
      corrected_query: parsed.corrected_query ?? null,
      estimated_title: parsed.estimated_title ?? null,
      selected_candidate: parsed.selected_candidate ?? null,
      jp_candidate_response: normalizedJpCandidateResponse,
      jp_candidate_modal_open: parsed.jp_candidate_modal_open ?? false,
      selected_jp_candidate: parsed.selected_jp_candidate ?? null,
      selected_jp_candidate_kind:
        parsed.selected_jp_candidate_kind === "title" ||
        parsed.selected_jp_candidate_kind === "keyword" ||
        parsed.selected_jp_candidate_kind === "romaji"
          ? parsed.selected_jp_candidate_kind
          : null,
      narou_search_response: normalizedNarouSearchResponse,
      narou_search_history: normalizedNarouSearchHistory,
      manga_search_response: normalizedMangaSearchResponse,
      manga_search_history: normalizedMangaSearchHistory,
      selected_narou_ncode: parsed.selected_narou_ncode ?? null,
      saved_at: parsed.saved_at ?? "",
    };
  } catch {
    return null;
  }
}

export function readTitleSelection(): SavedTitleSelection | null {
  return parseTitleSelectionSnapshot(readTitleSelectionSnapshot());
}
