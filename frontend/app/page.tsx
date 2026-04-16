"use client";

import { useState } from "react";
import Link from "next/link";

import { LatestRankingModal } from "@/features/latest-ranking";
import { JpTitleCandidateSelector } from "@/features/jp-title-candidates";
import { SavedNovelList } from "@/features/saved-novels";

export default function Home() {
  const [isLatestModalOpen, setIsLatestModalOpen] = useState(false);

  return (
    <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
      <div className="mx-auto flex min-h-[calc(100vh-3rem)] max-w-6xl flex-col">
        <header className="flex items-center justify-start gap-3">
          <Link
            href="/search"
            className="inline-flex items-center justify-center rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-5 py-3 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
          >
            소설 검색하기
          </Link>
          <Link
            href="/anime"
            className="inline-flex items-center justify-center rounded-full border border-[var(--accent)] bg-[rgba(15,118,110,0.08)] px-5 py-3 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[rgba(15,118,110,0.14)]"
          >
            애니메이션 도서관
          </Link>
          <Link
            href="/manga"
            className="inline-flex items-center justify-center rounded-full border border-gray-300 bg-white px-5 py-3 text-sm font-semibold text-gray-700 transition hover:bg-gray-50"
          >
            만화 리스트
          </Link>
          <button
            onClick={() => setIsLatestModalOpen(true)}
            className="inline-flex items-center justify-center rounded-full border border-gray-300 bg-white px-5 py-3 text-sm font-semibold text-gray-700 transition hover:bg-gray-50"
          >
            최신 소설 리스트 보기
          </button>
        </header>
        <SavedNovelList />
        <JpTitleCandidateSelector />
      </div>

      <LatestRankingModal
        isOpen={isLatestModalOpen}
        onClose={() => setIsLatestModalOpen(false)}
      />
    </main>
  );
}
