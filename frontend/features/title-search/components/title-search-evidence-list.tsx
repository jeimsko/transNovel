import { getHostname } from "../lib/get-hostname";
import type { TitleSearchResponse } from "../types";

type TitleSearchEvidenceListProps = {
  result: TitleSearchResponse | null;
};

export function TitleSearchEvidenceList({
  result,
}: TitleSearchEvidenceListProps) {
  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-[var(--foreground)]">검색 근거</h3>
        <span className="text-xs text-[var(--muted)]">
          {result ? `${result.raw_hits.length}건 수집` : "대기 중"}
        </span>
      </div>

      <div className="grid gap-3">
        {result?.raw_hits.length ? (
          result.raw_hits.map((hit) => (
            <a
              key={`${hit.url}-${hit.query_used}`}
              href={hit.url}
              target="_blank"
              rel="noreferrer"
              className="rounded-[1.4rem] border border-[var(--line)] bg-white/70 p-4 transition hover:-translate-y-0.5 hover:border-[var(--accent)]"
            >
              <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--muted)]">
                <span className="rounded-full bg-[var(--accent-soft)] px-2.5 py-1 text-[var(--accent-strong)]">
                  {hit.query_used}
                </span>
                <span>{getHostname(hit.url)}</span>
              </div>
              <p className="mt-3 text-base font-semibold leading-7 text-[var(--foreground)]">
                {hit.title}
              </p>
              <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
                {hit.snippet || "요약 없음"}
              </p>
            </a>
          ))
        ) : (
          <div className="rounded-[1.4rem] border border-dashed border-[var(--line)] bg-white/55 px-4 py-8 text-sm text-[var(--muted)]">
            아직 검색 결과가 없습니다. 예시 입력으로 먼저 1단계를 확인해 보세요.
          </div>
        )}
      </div>
    </>
  );
}
