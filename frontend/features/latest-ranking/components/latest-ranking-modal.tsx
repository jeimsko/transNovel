"use client";

import { useEffect, useMemo, useState } from "react";

import { fetchLatestRanking } from "../lib/request-latest-ranking";
import { fetchCachedJpTitleTranslations } from "@/features/title-translation/lib/fetch-cached-jp-title-translations";
import type {
  LatestRankingGenre,
  LatestRankingPeriod,
  LatestRankingResponse,
} from "../types";

const PAGE_SIZE = 10;

type CachedTitleState = {
  title_ko: string | null;
  status: string;
};

type LatestRankingModalProps = {
  isOpen: boolean;
  onClose: () => void;
};

function getDefaultMonth() {
  return new Date().toISOString().slice(0, 7);
}

function formatNumber(value: number | null) {
  if (value === null) {
    return "-";
  }
  return value.toLocaleString("ko-KR");
}

export function LatestRankingModal({
  isOpen,
  onClose,
}: LatestRankingModalProps) {
  const [period, setPeriod] = useState<LatestRankingPeriod>("monthly");
  const [genre, setGenre] = useState<LatestRankingGenre>(201);
  const [month, setMonth] = useState(getDefaultMonth);
  const [result, setResult] = useState<LatestRankingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [translatedTitles, setTranslatedTitles] = useState<Record<string, CachedTitleState>>({});
  const [translationLoading, setTranslationLoading] = useState(false);

  const totalPages = result ? Math.max(1, Math.ceil(result.items.length / PAGE_SIZE)) : 1;
  const pagedItems = useMemo(() => {
    if (!result) {
      return [];
    }

    const start = (currentPage - 1) * PAGE_SIZE;
    return result.items.slice(start, start + PAGE_SIZE);
  }, [currentPage, result]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    let cancelled = false;

    async function loadRanking() {
      setLoading(true);
      setError(null);

      try {
        const nextResult = await fetchLatestRanking({
          period,
          genre,
          month,
        });
        if (!cancelled) {
          setResult(nextResult);
          setCurrentPage(1);
          setTranslatedTitles({});
        }
      } catch (caughtError) {
        if (!cancelled) {
          setResult(null);
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "랭킹 리스트를 불러오지 못했습니다."
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void loadRanking();
    return () => {
      cancelled = true;
    };
  }, [genre, isOpen, month, period]);

  useEffect(() => {
    if (!isOpen || !pagedItems.length) {
      return;
    }

    let cancelled = false;

    async function loadTranslations() {
      setTranslationLoading(true);

      try {
        const response = await fetchCachedJpTitleTranslations(
          pagedItems.map((item) => item.title)
        );
        if (cancelled) {
          return;
        }

        setTranslatedTitles((current) => {
          const next = { ...current };
          for (const item of response.items) {
            next[item.title_jp] = {
              title_ko: item.title_ko,
              status: item.status,
            };
          }
          return next;
        });
      } catch {
        // Keep Japanese titles on cache fetch failure.
      } finally {
        if (!cancelled) {
          setTranslationLoading(false);
        }
      }
    }

    void loadTranslations();
    return () => {
      cancelled = true;
    };
  }, [isOpen, pagedItems]);

  useEffect(() => {
    if (!isOpen || !pagedItems.length) {
      return;
    }

    const hasPendingTitles = pagedItems.some((item) => {
      const translated = translatedTitles[item.title];
      return !translated || translated.status === "pending" || translated.status === "processing";
    });

    if (!hasPendingTitles) {
      return;
    }

    const timer = window.setTimeout(() => {
      void fetchCachedJpTitleTranslations(pagedItems.map((item) => item.title)).then(
        (response) => {
          setTranslatedTitles((current) => {
            const next = { ...current };
            for (const item of response.items) {
              next[item.title_jp] = {
                title_ko: item.title_ko,
                status: item.status,
              };
            }
            return next;
          });
        },
        () => {
          // Ignore polling failure and keep current state.
        }
      );
    }, 5000);

    return () => {
      window.clearTimeout(timer);
    };
  }, [isOpen, pagedItems, translatedTitles]);

  if (!isOpen) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm sm:p-6 lg:p-8">
      <div className="flex h-full w-full max-w-7xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl transition-all">
        <div className="flex items-center justify-between border-b border-gray-200 bg-gray-50 p-4 sm:px-6">
          <div>
            <h2 className="text-xl font-bold text-gray-800">판타지 랭킹 리스트</h2>
            <p className="mt-1 text-sm text-gray-500">
              월간은 월 선택형, 연간은 현재 연간 포인트 기준입니다.
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg bg-gray-200 px-4 py-2 text-sm font-semibold text-gray-700 transition hover:bg-gray-300"
          >
            닫기
          </button>
        </div>

        <div className="border-b border-gray-200 bg-white px-4 py-4 sm:px-6">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 rounded-full border border-gray-200 bg-gray-50 p-1">
              <button
                type="button"
                onClick={() => setPeriod("monthly")}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  period === "monthly"
                    ? "bg-[var(--accent-strong)] text-white"
                    : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                월간
              </button>
              <button
                type="button"
                onClick={() => setPeriod("yearly")}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  period === "yearly"
                    ? "bg-[var(--accent-strong)] text-white"
                    : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                연간
              </button>
            </div>

            <div className="flex items-center gap-2 rounded-full border border-gray-200 bg-gray-50 p-1">
              <button
                type="button"
                onClick={() => setGenre(201)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  genre === 201
                    ? "bg-[var(--accent-strong)] text-white"
                    : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                하이 판타지
              </button>
              <button
                type="button"
                onClick={() => setGenre(202)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  genre === 202
                    ? "bg-[var(--accent-strong)] text-white"
                    : "text-gray-600 hover:bg-gray-100"
                }`}
              >
                로우 판타지
              </button>
            </div>

            {period === "monthly" ? (
              <label className="flex items-center gap-2 rounded-full border border-gray-200 bg-gray-50 px-4 py-2 text-sm text-gray-700">
                <span className="font-semibold">기준 월</span>
                <input
                  type="month"
                  value={month}
                  onChange={(event) => setMonth(event.target.value)}
                  className="rounded-md border border-gray-300 bg-white px-2 py-1 text-sm"
                />
              </label>
            ) : (
              <p className="text-sm text-gray-500">
                연간은 현재 누적 연간 포인트 기준으로 조회합니다.
              </p>
            )}
          </div>
        </div>

        <div className="flex-1 overflow-auto p-4 sm:p-6">
          {loading ? (
            <div className="flex h-full min-h-[16rem] items-center justify-center rounded-xl border border-gray-200 bg-gray-50 text-gray-500">
              랭킹 리스트를 불러오는 중입니다.
            </div>
          ) : error ? (
            <div className="rounded-xl border border-[rgba(179,64,31,0.28)] bg-[rgba(179,64,31,0.08)] p-4 text-sm text-[rgb(116,40,17)]">
              {error}
            </div>
          ) : result && result.items.length > 0 ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-200 bg-gray-50 px-4 py-3 text-sm text-gray-600">
                <p>
                  {result.genre_label} {result.period === "monthly" ? "월간" : "연간"} 랭킹
                  {result.month ? ` · ${result.month}` : ""}
                </p>
                <div className="text-right">
                  <p>총 {result.item_count}건 · 기준 {result.fetched_at}</p>
                  <p className="text-xs text-gray-500">
                    {currentPage}/{totalPages} 페이지
                    {translationLoading ? " · 제목 상태 확인 중" : ""}
                  </p>
                </div>
              </div>

              {pagedItems.map((item) => (
                <article
                  key={`${result.period}-${item.ncode}-${item.rank}`}
                  className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-2">
                      <p className="text-sm font-semibold text-[var(--accent-strong)]">
                        #{item.rank}
                        {item.ranking_point !== null
                          ? ` · 월간 포인트 ${formatNumber(item.ranking_point)}`
                          : ""}
                      </p>
                      <div className="space-y-1">
                        <h3 className="text-lg font-semibold text-gray-900">
                          {translatedTitles[item.title]?.title_ko || item.title}
                        </h3>
                        <p className="text-sm text-gray-500">{item.title}</p>
                        {translatedTitles[item.title] &&
                        translatedTitles[item.title]?.status !== "completed" ? (
                          <p className="text-xs text-gray-400">
                            {translatedTitles[item.title]?.status === "failed"
                              ? "제목 번역 실패"
                              : translatedTitles[item.title]?.status === "processing"
                                ? "제목 번역 처리 중"
                                : "제목 번역 예약됨"}
                          </p>
                        ) : null}
                      </div>
                      <p className="text-sm text-gray-500">
                        {item.ncode} · {item.writer || "작가 미상"}
                      </p>
                    </div>
                    <a
                      href={item.narou_url}
                      target="_blank"
                      rel="noreferrer"
                      className="rounded-full border border-gray-200 bg-gray-50 px-4 py-2 text-xs font-semibold text-gray-700 transition hover:bg-gray-100"
                    >
                      원문 보기
                    </a>
                  </div>

                  <p className="mt-3 line-clamp-4 text-sm leading-6 text-gray-700">
                    {item.story || "줄거리 정보가 없습니다."}
                  </p>

                  <div className="mt-3 flex flex-wrap gap-2 text-xs text-gray-500">
                    <span className="rounded-full border border-gray-200 px-3 py-1">
                      화수 {item.total_episode_count ?? "-"}
                    </span>
                    <span className="rounded-full border border-gray-200 px-3 py-1">
                      포인트 {formatNumber(item.global_point)}
                    </span>
                    <span className="rounded-full border border-gray-200 px-3 py-1">
                      북마크 {formatNumber(item.fav_novel_cnt)}
                    </span>
                    {item.general_lastup ? (
                      <span className="rounded-full border border-gray-200 px-3 py-1">
                        최근 갱신 {item.general_lastup}
                      </span>
                    ) : null}
                  </div>
                </article>
              ))}

              <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
                  disabled={currentPage === 1}
                  className="rounded-full border border-gray-200 bg-white px-4 py-2 text-sm font-semibold text-gray-700 transition enabled:hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  이전 10개
                </button>
                <span className="text-sm text-gray-500">
                  {currentPage} / {totalPages}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    setCurrentPage((page) => Math.min(totalPages, page + 1))
                  }
                  disabled={currentPage === totalPages}
                  className="rounded-full border border-gray-200 bg-white px-4 py-2 text-sm font-semibold text-gray-700 transition enabled:hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  다음 10개
                </button>
              </div>
            </div>
          ) : (
            <div className="flex h-full min-h-[16rem] items-center justify-center rounded-xl border border-dashed border-gray-300 bg-gray-50 text-gray-500">
              표시할 랭킹 데이터가 없습니다.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
