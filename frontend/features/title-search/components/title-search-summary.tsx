import {
  TITLE_SEARCH_DIRECT_VALUE,
  TITLE_SEARCH_NONE_LABEL,
  TITLE_SEARCH_NONE_VALUE,
} from "../constants";
import type { TitleSearchResponse } from "../types";
import type { SearchTarget } from "@/features/jp-title-candidates/types";

type TitleSearchSummaryProps = {
  searchTarget: SearchTarget;
  result: TitleSearchResponse | null;
  deferredInput: string;
  selectedCandidate: string | null;
  customCandidateInput: string;
  submittingCandidate: boolean;
  submittingCandidateTarget: string | null;
  onCustomCandidateInputChange: (value: string) => void;
  onSelectCandidate: (candidate: string) => void | Promise<void>;
  onDirectSearchCandidate: () => void | Promise<void>;
};

export function TitleSearchSummary({
  searchTarget,
  result,
  deferredInput,
  selectedCandidate,
  customCandidateInput,
  submittingCandidate,
  submittingCandidateTarget,
  onCustomCandidateInputChange,
  onSelectCandidate,
  onDirectSearchCandidate,
}: TitleSearchSummaryProps) {
  const targetLabel = searchTarget === "manga" ? "만화" : "소설";
  const candidateOptions = result
    ? [
        ...result.title_candidates.map((candidate) => ({
          value: candidate,
          label: candidate,
        })),
        {
          value: TITLE_SEARCH_NONE_VALUE,
          label: TITLE_SEARCH_NONE_LABEL,
        },
      ]
    : [];

  const selectedLabel = selectedCandidate;

  return (
    <>
      <div className="space-y-2">
        <p className="text-xs font-semibold tracking-[0.24em] text-[var(--accent-strong)] uppercase">
          Estimated Title
        </p>
        <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
          {result?.estimated_title || "아직 추정 결과가 없습니다."}
        </h2>
        <p className="text-sm leading-7 text-[var(--muted)]">
          {result
            ? `교정 제안과 검색 결과의 제목 패턴을 합쳐 가장 가능성 높은 ${targetLabel} 작품명을 보여줍니다.`
            : `오른쪽 패널은 검색 후 교정어, 추정 ${targetLabel} 작품명, 원본 검색 결과를 순서대로 표시합니다.`}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-[1.4rem] border border-[var(--line)] bg-white/75 p-4">
          <p className="text-xs font-semibold tracking-[0.18em] text-[var(--muted)] uppercase">
            Input
          </p>
          <p className="mt-2 text-base font-medium text-[var(--foreground)]">
            {result?.title_input || deferredInput || "-"}
          </p>
        </div>
        <div className="rounded-[1.4rem] border border-[var(--line)] bg-white/75 p-4">
          <p className="text-xs font-semibold tracking-[0.18em] text-[var(--muted)] uppercase">
            Corrected Query
          </p>
          <p className="mt-2 text-base font-medium text-[var(--foreground)]">
            {result?.corrected_query || "없음"}
          </p>
        </div>
      </div>

      <div className="rounded-[1.6rem] border border-[var(--line)] bg-white/80 p-4">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-semibold text-[var(--foreground)]">추정 후보</p>
          <span className="rounded-full bg-[var(--accent-soft)] px-3 py-1 text-xs font-medium text-[var(--accent-strong)]">
            {candidateOptions.length || 0}개
          </span>
        </div>
        <div className="mt-3 grid gap-2">
          {candidateOptions.length ? (
            candidateOptions.map((candidate) => {
              const isSubmitting =
                submittingCandidate &&
                submittingCandidateTarget === candidate.value;
              const isSelected =
                candidate.value === TITLE_SEARCH_NONE_VALUE
                  ? Boolean(
                      selectedCandidate &&
                        !result?.title_candidates.includes(selectedCandidate)
                    )
                  : selectedCandidate === candidate.value;

              return (
                <div
                  key={candidate.value}
                  className={`flex items-center justify-between gap-3 rounded-[1.2rem] border px-3 py-3 transition ${
                    isSelected
                      ? "border-[var(--accent-strong)] bg-[var(--accent-soft)]"
                      : "border-[var(--line)] bg-[var(--surface-strong)]"
                  }`}
                >
                  <p className="text-sm leading-6 text-[var(--foreground)]">
                    {candidate.label}
                  </p>
                  <button
                    type="button"
                    onClick={() => onSelectCandidate(candidate.value)}
                    disabled={submittingCandidate}
                    className={`shrink-0 rounded-full px-3 py-2 text-xs font-semibold transition ${
                      isSelected
                        ? "bg-[var(--accent-strong)] text-white"
                        : "border border-[var(--accent-strong)] bg-[#fff7ea] text-[var(--accent-strong)] hover:bg-[#f8ebcb]"
                    } disabled:cursor-not-allowed disabled:opacity-60`}
                  >
                    {isSubmitting
                      ? "전달 중..."
                      : isSelected
                        ? "선택됨"
                        : "선택"}
                  </button>
                </div>
              );
            })
          ) : (
            <p className="text-sm text-[var(--muted)]">검색 후 후보가 여기에 표시됩니다.</p>
          )}
        </div>

        {result ? (
          <div className="mt-4 rounded-[1.2rem] border border-[var(--line)] bg-white/75 px-4 py-3">
            <p className="text-xs font-semibold tracking-[0.18em] text-[var(--muted)] uppercase">
              없음 선택 시 직접 입력
            </p>
            <div className="mt-3 flex flex-col gap-3">
              <input
                value={customCandidateInput}
                onChange={(event) => onCustomCandidateInputChange(event.target.value)}
                placeholder={`직접 사용할 ${targetLabel} 한글명을 입력하세요`}
                className="w-full rounded-[1rem] border border-[var(--line)] bg-white px-4 py-3 text-sm text-[var(--foreground)] outline-none transition focus:border-[var(--accent)] focus:ring-4 focus:ring-[var(--accent-soft)]"
              />
              <div className="flex flex-col gap-2 sm:flex-row">
                <button
                  type="button"
                  onClick={() => onSelectCandidate(TITLE_SEARCH_NONE_VALUE)}
                  disabled={submittingCandidate}
                  className="shrink-0 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-3 text-xs font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submittingCandidateTarget === TITLE_SEARCH_NONE_VALUE
                    ? "전달 중..."
                    : "직접 입력 전달"}
                </button>
                <button
                  type="button"
                  onClick={() => onDirectSearchCandidate()}
                  disabled={submittingCandidate}
                  className="shrink-0 rounded-full border border-[var(--line)] bg-white px-4 py-3 text-xs font-semibold text-[var(--foreground)] transition hover:border-[var(--accent-strong)] hover:text-[var(--accent-strong)] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submittingCandidateTarget === TITLE_SEARCH_DIRECT_VALUE
                    ? "검색 중..."
                    : "그대로 전달"}
                </button>
              </div>
            </div>
          </div>
        ) : null}

        {result ? (
          <div className="mt-4 rounded-[1.2rem] border border-[var(--line)] bg-white/75 px-4 py-3">
            <p className="text-xs font-semibold tracking-[0.18em] text-[var(--muted)] uppercase">
              선택한 후보
            </p>
            <p className="mt-2 text-sm leading-6 text-[var(--foreground)]">
              {submittingCandidate && submittingCandidateTarget
                ? `${
                    submittingCandidateTarget === TITLE_SEARCH_DIRECT_VALUE
                      ? "그대로 전달"
                      : 
                    submittingCandidateTarget === TITLE_SEARCH_NONE_VALUE
                      ? TITLE_SEARCH_NONE_LABEL
                      : submittingCandidateTarget
                  } 전달 중...`
                : selectedLabel || "아직 선택하지 않았습니다."}
            </p>
          </div>
        ) : null}
      </div>
    </>
  );
}
