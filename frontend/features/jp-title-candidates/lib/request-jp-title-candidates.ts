import type {
  JpCandidateErrorResponse,
  JpCandidateRequest,
  JpCandidateResponse,
} from "../types";

const JP_CANDIDATE_ENDPOINT = "/api/search/jp-candidates";

export async function requestJpTitleCandidates(
  payload: JpCandidateRequest
): Promise<JpCandidateResponse> {
  const response = await fetch(JP_CANDIDATE_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  const data = (await response.json()) as JpCandidateResponse & JpCandidateErrorResponse;
  if (!response.ok) {
    throw new Error(data.detail || "일본어 후보 생성 요청이 실패했습니다.");
  }

  return data;
}
