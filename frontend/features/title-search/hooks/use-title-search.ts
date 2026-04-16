"use client";

import { useRouter } from "next/navigation";
import { startTransition, useDeferredValue, useState } from "react";

import { requestMangaSiteSearch } from "@/features/manga-search/lib/request-manga-site-search";
import { requestNarouSearch } from "@/features/narou-search/lib/request-narou-search";
import {
  requestJpTitleCandidates,
} from "@/features/jp-title-candidates/lib/request-jp-title-candidates";
import {
  clearTitleSelection,
  saveTitleSelection,
} from "@/features/jp-title-candidates/lib/save-title-selection";

import {
  DEFAULT_TITLE_INPUT,
  TITLE_SEARCH_DIRECT_VALUE,
  TITLE_SEARCH_NONE_VALUE,
} from "../constants";
import { searchKoreanTitle } from "../lib/search-korean-title";
import type { TitleSearchResponse } from "../types";
import type { SearchTarget } from "@/features/jp-title-candidates/types";

export function useTitleSearch(
  initialInput = DEFAULT_TITLE_INPUT,
  searchTarget: SearchTarget = "novel"
) {
  const router = useRouter();
  const [titleInput, setTitleInput] = useState(initialInput);
  const deferredInput = useDeferredValue(titleInput.trim());
  const [result, setResult] = useState<TitleSearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedCandidate, setSelectedCandidate] = useState<string | null>(null);
  const [customCandidateInput, setCustomCandidateInput] = useState("");
  const [submittingCandidate, setSubmittingCandidate] = useState(false);
  const [submittingCandidateTarget, setSubmittingCandidateTarget] = useState<string | null>(null);

  async function submitSearch(value?: string) {
    const normalizedInput = (value ?? titleInput).trim();
    if (!normalizedInput) {
      setError("한글 제목이나 별칭을 먼저 입력해 주세요.");
      setResult(null);
      setSelectedCandidate(null);
      return;
    }

    setLoading(true);
    setError(null);
    clearTitleSelection();

    try {
      const data = await searchKoreanTitle({ title_input: normalizedInput });
      startTransition(() => {
        setResult(data);
        setSelectedCandidate(null);
        setCustomCandidateInput("");
      });
    } catch (caughtError) {
      const message =
        caughtError instanceof Error ? caughtError.message : "알 수 없는 오류가 발생했습니다.";

      startTransition(() => {
        setResult(null);
        setError(message);
        setSelectedCandidate(null);
        setCustomCandidateInput("");
      });
    } finally {
      setLoading(false);
    }
  }

  async function selectCandidate(candidate: string) {
    if (!result) {
      return;
    }

    const fallbackTitleInput = result.title_input?.trim() || titleInput.trim();
    const normalizedKoForJpRequest = candidate === TITLE_SEARCH_NONE_VALUE
      ? customCandidateInput.trim() || fallbackTitleInput
      : candidate;

    if (!normalizedKoForJpRequest) {
      setError("일본어 후보를 만들 검색어가 비어 있습니다.");
      return;
    }

    setSubmittingCandidate(true);
    setSubmittingCandidateTarget(candidate);
    setError(null);

    try {
      const jpCandidateResponse = await requestJpTitleCandidates({
        normalized_ko: normalizedKoForJpRequest,
        raw_hits: result.raw_hits,
      });

      saveTitleSelection({
        search_target: searchTarget,
        source_title_input: result.title_input,
        corrected_query: result.corrected_query,
        estimated_title: result.estimated_title,
        selected_candidate: normalizedKoForJpRequest,
        jp_candidate_response: jpCandidateResponse,
        jp_candidate_modal_open: true,
        selected_jp_candidate: null,
        selected_jp_candidate_kind: null,
        narou_search_response: null,
        narou_search_history: [],
        manga_search_response: null,
        manga_search_history: [],
        selected_narou_ncode: null,
        saved_at: new Date().toISOString(),
      });

      startTransition(() => {
        setSelectedCandidate(normalizedKoForJpRequest);
        router.push(searchTarget === "manga" ? "/manga" : "/");
      });
    } catch (caughtError) {
      const message =
        caughtError instanceof Error
          ? caughtError.message
          : "후보 전달 중 알 수 없는 오류가 발생했습니다.";

      startTransition(() => {
        setError(message);
      });
    } finally {
      setSubmittingCandidate(false);
      setSubmittingCandidateTarget(null);
    }
  }

  async function directSearchCandidate() {
    if (!result) {
      return;
    }

    const directQuery = customCandidateInput.trim();
    if (!directQuery) {
      setError("그대로 전달할 검색어를 먼저 입력해 주세요.");
      return;
    }

    setSubmittingCandidate(true);
    setSubmittingCandidateTarget(TITLE_SEARCH_DIRECT_VALUE);
    setError(null);

    try {
      const baseSelection = {
        search_target: searchTarget,
        source_title_input: result.title_input,
        corrected_query: result.corrected_query,
        estimated_title: result.estimated_title,
        selected_candidate: directQuery,
        jp_candidate_response: {
          normalized_ko: directQuery,
          candidates_jp: [],
          keyword_candidates_jp: [directQuery],
          romaji_candidates_jp: [],
        },
        jp_candidate_modal_open: true,
        selected_jp_candidate: directQuery,
        selected_jp_candidate_kind: "keyword" as const,
        selected_narou_ncode: null,
        saved_at: new Date().toISOString(),
      };

      if (searchTarget === "manga") {
        const mangaSearchResponse = await requestMangaSiteSearch({ query: directQuery });

        saveTitleSelection({
          ...baseSelection,
          narou_search_response: null,
          narou_search_history: [],
          manga_search_response: mangaSearchResponse,
          manga_search_history: [mangaSearchResponse],
        });
      } else {
        const narouSearchResponse = await requestNarouSearch({ query: directQuery });

        saveTitleSelection({
          ...baseSelection,
          narou_search_response: narouSearchResponse,
          narou_search_history: [narouSearchResponse],
          manga_search_response: null,
          manga_search_history: [],
        });
      }

      startTransition(() => {
        setSelectedCandidate(directQuery);
        router.push(searchTarget === "manga" ? "/manga" : "/");
      });
    } catch (caughtError) {
      const message =
        caughtError instanceof Error
          ? caughtError.message
          : "직접 검색 전달 중 알 수 없는 오류가 발생했습니다.";

      startTransition(() => {
        setError(message);
      });
    } finally {
      setSubmittingCandidate(false);
      setSubmittingCandidateTarget(null);
    }
  }

  return {
    titleInput,
    setTitleInput,
    deferredInput,
    result,
    error,
    loading,
    selectedCandidate,
    setSelectedCandidate,
    customCandidateInput,
    setCustomCandidateInput,
    submittingCandidate,
    submittingCandidateTarget,
    submitSearch,
    selectCandidate,
    directSearchCandidate,
  };
}
