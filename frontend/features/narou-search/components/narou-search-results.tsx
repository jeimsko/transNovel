"use client";

import { useSavedTitleSelection } from "@/features/jp-title-candidates/hooks/use-saved-title-selection";
import { saveTitleSelection } from "@/features/jp-title-candidates/lib/save-title-selection";
import type { SavedTitleSelection } from "@/features/jp-title-candidates/types";

export function NarouSearchResults() {
  const selection = useSavedTitleSelection();
  const narouSearchResponse = selection?.narou_search_response;

  if (!selection || !narouSearchResponse) {
    return null;
  }

  const currentSelection: SavedTitleSelection = selection;
  const selectedNovel =
    currentSelection.selected_narou_ncode
      ? narouSearchResponse.items.find(
          (item) => item.ncode === currentSelection.selected_narou_ncode
        ) ?? null
      : null;

  function handleSelectNovel(ncode: string) {
    saveTitleSelection({
      ...currentSelection,
      selected_narou_ncode: ncode,
    });
  }

  function handleReopenJpSelection() {
    saveTitleSelection({
      ...currentSelection,
      narou_search_response: null,
      selected_narou_ncode: null,
    });
  }

  return (
    <section className="mt-6 w-full max-w-5xl rounded-[1.8rem] border border-[var(--line)] bg-white/82 p-5 shadow-[0_24px_70px_rgba(44,31,22,0.08)] backdrop-blur">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <p className="text-xs font-semibold tracking-[0.22em] text-[var(--accent-strong)] uppercase">
            Narou Results
          </p>
          <h2 className="text-xl font-semibold text-[var(--foreground)]">
            소설가가 되자 검색 결과
          </h2>
          <p className="text-sm leading-6 text-[var(--muted)]">
            검색어: {narouSearchResponse.query}
          </p>
          <p className="text-sm leading-6 text-[var(--muted)]">
            전략:{" "}
            {narouSearchResponse.strategy === "title"
              ? "제목 검색"
              : narouSearchResponse.strategy === "ncode"
                ? "N코드 조회"
                : "전체 검색"}
            {" · "}총 {narouSearchResponse.allcount}건
          </p>
        </div>

        <button
          type="button"
          onClick={handleReopenJpSelection}
          className="rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
        >
          일본어 후보 다시 선택
        </button>
      </div>

      {selectedNovel ? (
        <div className="mt-4 rounded-[1.2rem] border border-[var(--line)] bg-[var(--accent-soft)] px-4 py-3">
          <p className="text-xs font-semibold tracking-[0.18em] text-[var(--accent-strong)] uppercase">
            선택한 작품
          </p>
          <p className="mt-2 text-sm font-semibold text-[var(--foreground)]">
            {selectedNovel.title}
          </p>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {selectedNovel.ncode} · {selectedNovel.writer || "작가 미상"}
          </p>
        </div>
      ) : null}

      <div className="mt-4 grid gap-3">
        {narouSearchResponse.items.length ? (
          narouSearchResponse.items.map((item) => {
            const isSelected = currentSelection.selected_narou_ncode === item.ncode;

            return (
              <article
                key={item.ncode}
                className={`rounded-[1.2rem] border px-4 py-4 transition ${
                  isSelected
                    ? "border-[var(--accent-strong)] bg-[var(--accent-soft)]"
                    : "border-[var(--line)] bg-[var(--surface-strong)]"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-2">
                    <p className="text-lg font-semibold text-[var(--foreground)]">
                      {item.title}
                    </p>
                    <p className="text-sm text-[var(--muted)]">
                      {item.ncode} · {item.writer || "작가 미상"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleSelectNovel(item.ncode)}
                    className={`rounded-full px-4 py-2 text-xs font-semibold transition ${
                      isSelected
                        ? "bg-[var(--accent-strong)] text-white"
                        : "border border-[var(--accent-strong)] bg-[#fff7ea] text-[var(--accent-strong)] hover:bg-[#f8ebcb]"
                    }`}
                  >
                    {isSelected ? "선택됨" : "선택"}
                  </button>
                </div>

                <p className="mt-3 text-sm leading-6 text-[var(--foreground)]">
                  {item.story || "줄거리 정보가 없습니다."}
                </p>

                <div className="mt-3 flex flex-wrap gap-2 text-xs text-[var(--muted)]">
                  {item.keyword ? (
                    <span className="rounded-full border border-[var(--line)] px-3 py-1">
                      {item.keyword}
                    </span>
                  ) : null}
                  {item.global_point !== null ? (
                    <span className="rounded-full border border-[var(--line)] px-3 py-1">
                      포인트 {item.global_point}
                    </span>
                  ) : null}
                  {item.fav_novel_cnt !== null ? (
                    <span className="rounded-full border border-[var(--line)] px-3 py-1">
                      북마크 {item.fav_novel_cnt}
                    </span>
                  ) : null}
                </div>
              </article>
            );
          })
        ) : (
          <div className="rounded-[1.2rem] border border-[var(--line)] bg-[var(--surface-strong)] px-4 py-4 text-sm text-[var(--muted)]">
            검색 결과가 없습니다. 다른 일본어 후보를 다시 선택해 보세요.
          </div>
        )}
      </div>
    </section>
  );
}
