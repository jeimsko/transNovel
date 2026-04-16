import type {
  LatestRankingGenre,
  LatestRankingPeriod,
  LatestRankingResponse,
} from "../types";

type ErrorResponse = {
  detail?: string;
};

function isLatestRankingResponse(
  data: LatestRankingResponse | ErrorResponse
): data is LatestRankingResponse {
  return (
    "period" in data &&
    "genre" in data &&
    "genre_label" in data &&
    "items" in data
  );
}

function readErrorDetail(data: unknown) {
  if (
    data &&
    typeof data === "object" &&
    !Array.isArray(data) &&
    "detail" in data &&
    typeof data.detail === "string"
  ) {
    return data.detail;
  }

  return null;
}

export async function fetchLatestRanking(params: {
  period: LatestRankingPeriod;
  genre: LatestRankingGenre;
  month?: string;
}): Promise<LatestRankingResponse> {
  const searchParams = new URLSearchParams({
    period: params.period,
    genre: String(params.genre),
  });

  if (params.period === "monthly" && params.month) {
    searchParams.set("month", params.month);
  }

  const response = await fetch(`/api/library/latest-ranking?${searchParams.toString()}`, {
    cache: "no-store",
  });
  const data = (await response.json()) as LatestRankingResponse | ErrorResponse;

  if (!response.ok) {
    throw new Error(readErrorDetail(data) || "랭킹 리스트를 불러오지 못했습니다.");
  }

  if (!isLatestRankingResponse(data)) {
    throw new Error("랭킹 리스트 응답 형식이 올바르지 않습니다.");
  }

  return data;
}
