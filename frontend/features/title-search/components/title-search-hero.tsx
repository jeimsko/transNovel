import type { SearchTarget } from "@/features/jp-title-candidates/types";

type TitleSearchHeroProps = {
  searchTarget: SearchTarget;
};

export function TitleSearchHero({ searchTarget }: TitleSearchHeroProps) {
  const targetLabel = searchTarget === "manga" ? "만화" : "소설";

  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="max-w-2xl space-y-4">
        <span className="inline-flex rounded-full border border-[var(--line)] bg-white/70 px-3 py-1 text-xs font-semibold tracking-[0.24em] text-[var(--accent-strong)] uppercase">
          {searchTarget === "manga" ? "Manga Search Stage 1" : "Novel Search Stage 1"}
        </span>
        <div className="space-y-3">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--foreground)] sm:text-3xl">
            <span className="text-[var(--accent-strong)]">오타 섞인 입력에서</span>
            <br />
            {targetLabel} 원작 한글명을 먼저 찾습니다.
          </h1>
          <p className="max-w-xl text-sm leading-7 text-[var(--muted)] sm:text-base">
            네이버 웹검색 결과를 모아 교정어를 읽고, 국내 플랫폼과 백과 결과를 바탕으로
            가장 가능성 높은 한글 작품명을 추정합니다.
          </p>
        </div>
      </div>
      <div className="rounded-[1.5rem] border border-[var(--line)] bg-[var(--warm)] px-4 py-3 text-sm text-[var(--foreground)]">
        <p className="font-medium">현재 단계</p>
        <p className="mt-1 text-[var(--muted)]">입력값 -&gt; 국내 웹검색 -&gt; 추정 한글 작품명</p>
      </div>
    </div>
  );
}
