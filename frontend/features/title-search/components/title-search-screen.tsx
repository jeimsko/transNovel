"use client";

import type { FormEvent } from "react";
import Link from "next/link";
import type { SearchTarget } from "@/features/jp-title-candidates/types";

import { TITLE_SEARCH_EXAMPLES } from "../constants";
import { useTitleSearch } from "../hooks/use-title-search";
import { TitleSearchEvidenceList } from "./title-search-evidence-list";
import { TitleSearchForm } from "./title-search-form";
import { TitleSearchHero } from "./title-search-hero";
import { TitleSearchSummary } from "./title-search-summary";

type TitleSearchScreenProps = {
  searchTarget?: SearchTarget;
};

export function TitleSearchScreen({
  searchTarget = "novel",
}: TitleSearchScreenProps) {
  const {
    titleInput,
    setTitleInput,
    deferredInput,
    result,
    error,
    loading,
    selectedCandidate,
    customCandidateInput,
    submittingCandidate,
    submittingCandidateTarget,
    setCustomCandidateInput,
    submitSearch,
    selectCandidate,
    directSearchCandidate,
  } = useTitleSearch(undefined, searchTarget);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitSearch();
  }

  return (
    <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
      <div className="mx-auto flex max-w-6xl justify-end pb-4">
        <Link
          href={searchTarget === "manga" ? "/manga" : "/"}
          className="inline-flex items-center gap-2 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
        >
          <span aria-hidden="true" className="text-base leading-none">
            ×
          </span>
          <span>닫기</span>
        </Link>
      </div>

      <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-[1.05fr_0.95fr]">
        <section className="panel rounded-[2rem] p-6 sm:p-8">
          <div className="flex flex-col gap-8">
            <TitleSearchHero searchTarget={searchTarget} />
            <TitleSearchForm
              searchTarget={searchTarget}
              titleInput={titleInput}
              deferredInput={deferredInput}
              loading={loading}
              error={error}
              examples={TITLE_SEARCH_EXAMPLES}
              onInputChange={setTitleInput}
              onExampleSelect={setTitleInput}
              onSubmit={handleSubmit}
            />
          </div>
        </section>

        <section className="panel rounded-[2rem] p-6 sm:p-8">
          <div className="flex h-full flex-col gap-6">
            <TitleSearchSummary
              searchTarget={searchTarget}
              result={result}
              deferredInput={deferredInput}
              selectedCandidate={selectedCandidate}
              customCandidateInput={customCandidateInput}
              submittingCandidate={submittingCandidate}
              submittingCandidateTarget={submittingCandidateTarget}
              onCustomCandidateInputChange={setCustomCandidateInput}
              onSelectCandidate={selectCandidate}
              onDirectSearchCandidate={directSearchCandidate}
            />
            <TitleSearchEvidenceList result={result} />
          </div>
        </section>
      </div>
    </main>
  );
}
