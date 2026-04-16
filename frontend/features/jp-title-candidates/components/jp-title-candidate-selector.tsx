"use client";

import { useState } from "react";
import { usePathname } from "next/navigation";

import { requestMangaSiteSearch } from "@/features/manga-search/lib/request-manga-site-search";
import type {
  MangaSiteSearchItem,
  MangaSiteSearchResponse,
} from "@/features/manga-search/types";
import { requestNarouSearch } from "@/features/narou-search/lib/request-narou-search";
import type { NarouSearchResponse } from "@/features/narou-search/types";
import { notifyLibraryMangasUpdated } from "@/features/saved-mangas/lib/library-mangas-events";
import { saveLibraryManga } from "@/features/saved-mangas/lib/request-library-mangas";
import { notifyLibraryNovelsUpdated } from "@/features/saved-novels/lib/library-novels-events";
import { saveLibraryNovel } from "@/features/saved-novels/lib/request-library-novels";
import { toLibraryNovelUpsertRequest } from "@/features/saved-novels/types";

import { useSavedTitleSelection } from "../hooks/use-saved-title-selection";
import { saveTitleSelection } from "../lib/save-title-selection";
import type { SavedTitleSelection } from "../types";

export function JpTitleCandidateSelector() {
  const pathname = usePathname();
  const selection = useSavedTitleSelection();
  const [submittingCandidate, setSubmittingCandidate] = useState<string | null>(
    null
  );
  const [savingMangaTitle, setSavingMangaTitle] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const jpCandidateResponse = selection?.jp_candidate_response;
  const isMangaSelection = selection?.search_target === "manga";
  const titleCandidates = jpCandidateResponse?.candidates_jp ?? [];
  const keywordCandidates = jpCandidateResponse?.keyword_candidates_jp ?? [];
  const romajiCandidates = jpCandidateResponse?.romaji_candidates_jp ?? [];
  const narouSearchHistory = selection?.narou_search_history ?? [];
  const mangaSearchHistory = selection?.manga_search_history ?? [];

  if (
    !selection ||
    !jpCandidateResponse ||
    !selection.jp_candidate_modal_open ||
    (!titleCandidates.length && !keywordCandidates.length)
  ) {
    return null;
  }

  if (isMangaSelection && pathname !== "/manga") {
    return null;
  }

  if (!isMangaSelection && pathname !== "/") {
    return null;
  }

  const currentSelection: SavedTitleSelection = selection;

  function inferCandidateKind(candidate: string) {
    if (titleCandidates.includes(candidate)) {
      return "title" as const;
    }

    if (keywordCandidates.includes(candidate)) {
      return "keyword" as const;
    }

    if (romajiCandidates.includes(candidate)) {
      return "romaji" as const;
    }

    return null;
  }

  function mergeNarouSearchHistory(nextResponse: NarouSearchResponse) {
    return [
      ...narouSearchHistory.filter((item) => item.query !== nextResponse.query),
      nextResponse,
    ];
  }

  function mergeMangaSearchHistory(nextResponse: MangaSiteSearchResponse) {
    return [
      ...mangaSearchHistory.filter((item) => item.query !== nextResponse.query),
      nextResponse,
    ];
  }

  async function handleSelect(
    candidate: string,
    kind: SavedTitleSelection["selected_jp_candidate_kind"]
  ) {
    setSubmittingCandidate(candidate);
    setError(null);

    try {
      if (isMangaSelection) {
        const mangaSearchResponse = await requestMangaSiteSearch({ query: candidate });

        saveTitleSelection({
          ...currentSelection,
          selected_jp_candidate: candidate,
          selected_jp_candidate_kind: kind,
          narou_search_response: null,
          narou_search_history: [],
          manga_search_response: mangaSearchResponse,
          manga_search_history: mergeMangaSearchHistory(mangaSearchResponse),
          selected_narou_ncode: null,
        });
      } else {
        const narouSearchResponse = await requestNarouSearch({ query: candidate });

        saveTitleSelection({
          ...currentSelection,
          selected_jp_candidate: candidate,
          selected_jp_candidate_kind: kind,
          narou_search_response: narouSearchResponse,
          narou_search_history: mergeNarouSearchHistory(narouSearchResponse),
          manga_search_response: null,
          manga_search_history: [],
          selected_narou_ncode: null,
        });
      }
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : isMangaSelection
            ? "만화 사이트 검색 중 오류가 발생했습니다."
            : "소설가가 되자 검색 중 오류가 발생했습니다."
      );
    } finally {
      setSubmittingCandidate(null);
    }
  }

  function handleClose() {
    saveTitleSelection({
      ...currentSelection,
      jp_candidate_modal_open: false,
    });
  }

  async function handleFinalSelect(resultQuery: string, ncode: string) {
    const targetResponse = narouSearchHistory.find((item) => item.query === resultQuery);
    const targetNovel =
      targetResponse?.items.find((item) => item.ncode === ncode) ?? null;

    if (!targetNovel) {
      setError("선택한 소설 정보를 찾지 못했습니다.");
      return;
    }

    setSubmittingCandidate(resultQuery);
    setError(null);

    try {
      await saveLibraryNovel(
        toLibraryNovelUpsertRequest(targetNovel, {
          source_title_input: currentSelection.source_title_input,
          corrected_query: currentSelection.corrected_query,
          selected_candidate: currentSelection.selected_candidate,
          selected_jp_candidate: resultQuery,
          selected_jp_candidate_kind: inferCandidateKind(resultQuery),
        })
      );
      notifyLibraryNovelsUpdated();

      saveTitleSelection({
        ...currentSelection,
        jp_candidate_modal_open: false,
        selected_jp_candidate: resultQuery,
        selected_jp_candidate_kind: inferCandidateKind(resultQuery),
        selected_narou_ncode: ncode,
      });
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "소설 저장 중 오류가 발생했습니다."
      );
    } finally {
      setSubmittingCandidate(null);
    }
  }

  async function handleFinalSelectManga(
    resultQuery: string,
    mangaItem: MangaSiteSearchItem
  ) {
    setSubmittingCandidate(resultQuery);
    setSavingMangaTitle(mangaItem.title);
    setError(null);

    try {
      await saveLibraryManga({
        title: mangaItem.title,
        title_ko:
          currentSelection.selected_candidate ||
          currentSelection.corrected_query ||
          currentSelection.source_title_input,
        url: mangaItem.url,
        thumbnail: mangaItem.thumbnail,
        summary: mangaItem.summary,
        provider: mangaItem.source || "rawkuma",
        source_title_input: currentSelection.source_title_input,
        corrected_query: currentSelection.corrected_query,
        selected_candidate: currentSelection.selected_candidate,
        selected_jp_candidate: resultQuery,
        selected_jp_candidate_kind: inferCandidateKind(resultQuery),
      });

      notifyLibraryMangasUpdated();

      saveTitleSelection({
        ...currentSelection,
        jp_candidate_modal_open: false,
        selected_jp_candidate: resultQuery,
        selected_jp_candidate_kind: inferCandidateKind(resultQuery),
      });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (caughtError) {
      setError(caughtError instanceof Error ? caughtError.message : "만화 선택 중 오류가 발생했습니다.");
    } finally {
      setSubmittingCandidate(null);
      setSavingMangaTitle(null);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[rgba(25,18,12,0.52)] px-4 py-8 backdrop-blur-sm">
      <section className="relative max-h-[88vh] w-full max-w-5xl overflow-y-auto rounded-[2rem] border border-[var(--line)] bg-[#fffaf1] p-6 shadow-[0_30px_90px_rgba(24,16,9,0.24)] sm:p-8">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <p className="text-xs font-semibold tracking-[0.22em] text-[var(--accent-strong)] uppercase">
              JP Candidates
            </p>
            <h2 className="text-2xl font-semibold text-[var(--foreground)]">
              추정 일본어 제목 선택
            </h2>
            <p className="text-sm leading-6 text-[var(--muted)]">
              {currentSelection.selected_candidate || jpCandidateResponse.normalized_ko}
            </p>
            <p className="text-sm leading-6 text-[var(--muted)]">
              {isMangaSelection
                ? "후보를 눌러 만화 사이트 검색 결과를 확인하고, 맞는 작품을 라이브러리에 저장하세요."
                : "후보를 눌러가며 아래 검색 결과를 비교한 뒤 최종 작품을 선택하세요."}
            </p>
          </div>

          <button
            type="button"
            onClick={handleClose}
            className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
          >
            닫기
          </button>
        </div>

        {savingMangaTitle ? (
          <div className="absolute inset-0 z-10 flex items-center justify-center rounded-[2rem] bg-[rgba(255,250,241,0.9)] px-6 text-center backdrop-blur-sm">
            <div className="max-w-sm">
              <div className="mx-auto h-11 w-11 animate-spin rounded-full border-[3px] border-[rgba(197,116,43,0.2)] border-t-[var(--accent-strong)]" />
              <p className="mt-4 text-base font-semibold text-[var(--foreground)]">
                만화 리스트에 저장하는 중입니다
              </p>
              <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
                {savingMangaTitle}
              </p>
            </div>
          </div>
        ) : null}

        {error ? (
          <div className="mt-4 rounded-[1.2rem] border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] px-4 py-3 text-sm text-[rgb(116,40,17)]">
            {error}
          </div>
        ) : null}

        <div className="mt-6 grid gap-5">
          {titleCandidates.length ? (
            <div className="grid gap-2">
              <p className="text-sm font-semibold text-[var(--foreground)]">
                제목 후보
              </p>
              {titleCandidates.map((candidate) => {
                const isSubmitting = submittingCandidate === candidate;

                return (
                  <div
                    key={candidate}
                    className="flex items-center justify-between gap-3 rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-3 py-3"
                  >
                    <p className="text-sm leading-6 text-[var(--foreground)]">
                      {candidate}
                    </p>
                    <button
                      type="button"
                      onClick={() => void handleSelect(candidate, "title")}
                      disabled={Boolean(submittingCandidate)}
                      className="shrink-0 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-3 py-2 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {isSubmitting ? "검색 중..." : "선택"}
                    </button>
                  </div>
                );
              })}
            </div>
          ) : null}

          {keywordCandidates.length ? (
            <div className="grid gap-2">
              <p className="text-sm font-semibold text-[var(--foreground)]">
                검색용 키워드
              </p>
              {keywordCandidates.map((candidate) => {
                const isSubmitting = submittingCandidate === candidate;

                return (
                  <div
                    key={candidate}
                    className="flex items-center justify-between gap-3 rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-3 py-3"
                  >
                    <p className="text-sm leading-6 text-[var(--foreground)]">
                      {candidate}
                    </p>
                    <button
                      type="button"
                      onClick={() => void handleSelect(candidate, "keyword")}
                      disabled={Boolean(submittingCandidate)}
                      className="shrink-0 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-3 py-2 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {isSubmitting ? "검색 중..." : "선택"}
                    </button>
                  </div>
                );
              })}
            </div>
          ) : null}

          {romajiCandidates.length ? (
            <div className="grid gap-2">
              <p className="text-sm font-semibold text-[var(--foreground)]">
                로마지 후보
              </p>
              {romajiCandidates.map((candidate) => {
                const isSubmitting = submittingCandidate === candidate;

                return (
                  <div
                    key={candidate}
                    className="flex items-center justify-between gap-3 rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-3 py-3"
                  >
                    <p className="text-sm leading-6 text-[var(--foreground)]">
                      {candidate}
                    </p>
                    <button
                      type="button"
                      onClick={() => void handleSelect(candidate, "romaji")}
                      disabled={Boolean(submittingCandidate)}
                      className="shrink-0 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-3 py-2 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {isSubmitting ? "검색 중..." : "선택"}
                    </button>
                  </div>
                );
              })}
            </div>
          ) : null}
        </div>

        <div className="mt-8 space-y-4">
          <div className="space-y-1">
            <p className="text-xs font-semibold tracking-[0.22em] text-[var(--accent-strong)] uppercase">
              {isMangaSelection ? "Manga Site Search Results" : "Narou Search Results"}
            </p>
            <h3 className="text-xl font-semibold text-[var(--foreground)]">
              {isMangaSelection ? "팝업 내 만화 사이트 검색 결과" : "팝업 내 검색 결과"}
            </h3>
          </div>

          {isMangaSelection ? (
            mangaSearchHistory.length ? (
              <div className="grid gap-4">
                {mangaSearchHistory.map((response) => (
                  <section
                    key={response.query}
                    className="rounded-[1.4rem] border border-[var(--line)] bg-white/80 p-4"
                  >
                    <div className="space-y-1">
                      <p className="text-sm font-semibold text-[var(--foreground)]">
                        {response.query}
                      </p>
                      <p className="text-xs text-[var(--muted)]">
                        만화 검색 결과 · 총 {response.items?.length || 0}건
                      </p>
                    </div>

                    <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                      {response.items && response.items.length ? (
                        response.items.map((item: any) => (
                          <article
                            key={`${response.query}-${item.url}`}
                            className="group relative flex cursor-pointer flex-col overflow-hidden rounded-lg border border-[var(--line)] bg-[var(--surface-strong)] transition hover:shadow-md"
                            onClick={() => void handleFinalSelectManga(response.query, item)}
                          >
                            <div className="aspect-[3/4] w-full overflow-hidden bg-gray-100">
                              {item.thumbnail ? (
                                <img src={item.thumbnail} alt={item.title} className="h-full w-full object-cover object-top transition group-hover:scale-105" />
                              ) : (
                                <div className="flex h-full items-center justify-center text-xs text-gray-400">No Image</div>
                              )}
                            </div>
                            <div className="p-3">
                              <h3 className="line-clamp-2 text-xs font-semibold text-[var(--foreground)]" title={item.title}>
                                {item.title}
                              </h3>
                              {item.summary ? (
                                <p
                                  className="mt-1 line-clamp-3 text-[11px] leading-5 text-[var(--muted)]"
                                  title={item.summary}
                                >
                                  {item.summary}
                                </p>
                              ) : null}
                              <div className="mt-2 text-center">
                                <button
                                  type="button"
                                  onClick={(e) => { e.stopPropagation(); void handleFinalSelectManga(response.query, item); }}
                                  disabled={Boolean(submittingCandidate)}
                                  className="w-full rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-2 py-1.5 text-[10px] font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                                >
                                  {submittingCandidate === response.query
                                    ? "저장 중..."
                                    : "최종 선택"}
                                </button>
                              </div>
                            </div>
                          </article>
                        ))
                      ) : (
                        <div className="col-span-full rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4 text-sm text-[var(--muted)]">
                          검색 결과가 없습니다.
                        </div>
                      )}
                    </div>
                  </section>
                ))}
              </div>
            ) : (
              <div className="rounded-[1.2rem] border border-dashed border-[var(--line)] bg-white/70 px-4 py-5 text-sm text-[var(--muted)]">
                아직 검색한 일본어 후보가 없습니다. 위에서 제목 후보나 키워드 후보를 선택하면 만화 사이트 검색 준비 응답이 여기에 누적됩니다.
              </div>
            )
          ) : narouSearchHistory.length ? (
            <div className="grid gap-4">
              {narouSearchHistory.map((response) => (
                <section
                  key={`${response.query}-${response.strategy}`}
                  className="rounded-[1.4rem] border border-[var(--line)] bg-white/80 p-4"
                >
                  <div className="space-y-1">
                    <p className="text-sm font-semibold text-[var(--foreground)]">
                      {response.query}
                    </p>
                    <p className="text-xs text-[var(--muted)]">
                      {response.strategy === "title"
                        ? "제목 검색"
                        : response.strategy === "ncode"
                          ? "N코드 조회"
                          : "전체 검색"}
                      {" · "}총 {response.allcount}건
                    </p>
                  </div>

                  <div className="mt-3 grid gap-3">
                    {response.items.length ? (
                      response.items.map((item) => (
                        <article
                          key={`${response.query}-${item.ncode}`}
                          className="rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="space-y-2">
                              <p className="text-base font-semibold text-[var(--foreground)]">
                                {item.title}
                              </p>
                              {item.translated_title_ko ? (
                                <p className="text-sm leading-6 text-[var(--accent-strong)]">
                                  한글 번역: {item.translated_title_ko}
                                </p>
                              ) : null}
                              <p className="text-sm text-[var(--muted)]">
                                {item.ncode} · {item.writer || "작가 미상"}
                              </p>
                            </div>

                            <button
                              type="button"
                              onClick={() => void handleFinalSelect(response.query, item.ncode)}
                              disabled={Boolean(submittingCandidate)}
                              className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {submittingCandidate === response.query
                                ? "저장 중..."
                                : "최종 선택"}
                            </button>
                          </div>

                          <p className="mt-3 text-sm leading-6 text-[var(--foreground)]">
                            {item.story || "줄거리 정보가 없습니다."}
                          </p>
                        </article>
                      ))
                    ) : (
                      <div className="rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4 text-sm text-[var(--muted)]">
                        검색 결과가 없습니다.
                      </div>
                    )}
                  </div>
                </section>
              ))}
            </div>
          ) : (
            <div className="rounded-[1.2rem] border border-dashed border-[var(--line)] bg-white/70 px-4 py-5 text-sm text-[var(--muted)]">
              아직 검색한 일본어 후보가 없습니다. 위에서 제목 후보나 키워드 후보를 선택하면 결과가 여기에 누적됩니다.
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
