"use client";

import type { FormEvent } from "react";
import type { SearchTarget } from "@/features/jp-title-candidates/types";

type TitleSearchFormProps = {
  searchTarget: SearchTarget;
  titleInput: string;
  deferredInput: string;
  loading: boolean;
  error: string | null;
  examples: string[];
  onInputChange: (value: string) => void;
  onExampleSelect: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
};

export function TitleSearchForm({
  searchTarget,
  titleInput,
  deferredInput,
  loading,
  error,
  examples,
  onInputChange,
  onExampleSelect,
  onSubmit,
}: TitleSearchFormProps) {
  const targetLabel = searchTarget === "manga" ? "만화" : "소설";

  return (
    <div className="space-y-4">
      <form className="space-y-4" onSubmit={onSubmit}>
        <label className="block space-y-3">
          <span className="text-sm font-medium text-[var(--foreground)]">
            한글 제목 / 별칭 / 오타 입력
          </span>
          <input
            value={titleInput}
            onChange={(event) => onInputChange(event.target.value)}
            placeholder="예: 페급 상태이상"
            className="w-full rounded-[1.4rem] border border-[var(--line)] bg-white px-5 py-4 text-lg text-[var(--foreground)] outline-none transition focus:border-[var(--accent)] focus:ring-4 focus:ring-[var(--accent-soft)]"
          />
        </label>

        <div className="flex flex-wrap gap-2">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => onExampleSelect(example)}
              className="rounded-full border border-[var(--line)] bg-white/70 px-3 py-2 text-sm text-[var(--foreground)] transition hover:border-[var(--accent)] hover:text-[var(--accent-strong)]"
            >
              {example}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-[var(--muted)]">
            {deferredInput
              ? `검색 예정 입력: ${deferredInput}`
              : "입력값을 넣으면 바로 검색할 수 있습니다."}
          </p>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-5 py-3 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? "검색 중..." : `${targetLabel} 한글명 추정하기`}
          </button>
        </div>
      </form>

      {error ? (
        <div className="rounded-[1.4rem] border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}
    </div>
  );
}
