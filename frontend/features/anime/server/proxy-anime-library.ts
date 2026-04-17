import { NextResponse } from "next/server";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

let longTimeoutDispatcher: any;
if (typeof process !== "undefined" && process.release?.name === "node") {
  // Next.js 내장 fetch(undici)의 기본 5분 타임아웃을 우회하여 긴 스크래핑 대기 허용
  const { Agent } = require("undici");
  longTimeoutDispatcher = new Agent({
    headersTimeout: 60 * 60 * 1000, // 1시간
    bodyTimeout: 60 * 60 * 1000,
  });
}

async function proxyBackendResponse(response: Response) {
  // 백엔드에서 에러가 발생하여 HTML 페이지를 반환하는 경우,
  // 클라이언트(브라우저)가 JSON을 기대하다 파싱 에러가 나는 것을 방지합니다.
  const contentType = response.headers.get("content-type") ?? "";
  if (!response.ok && contentType.includes("text/html")) {
    const status = response.status;
    const statusText = response.statusText;
    return NextResponse.json(
      { detail: `Backend returned an HTML error page. Status: ${status} ${statusText}` },
      { status }
    );
  }
  const text = await response.text();

  return new NextResponse(text, {
    status: response.status,
    headers: {
      "content-type": contentType || "application/json; charset=utf-8",
    },
  });
}

export async function proxyListAnimeLibrary() {
  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/anime-list`, {
      cache: "no-store",
    });
    return proxyBackendResponse(response);
  } catch (error) {
    console.error("Backend anime list request failed:", error);
    return NextResponse.json(
      { detail: "Backend anime list request failed." },
      { status: 502 }
    );
  }
}

export async function proxyGetAnimeLibraryEntry(animeId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/anime-list/${encodeURIComponent(animeId)}`,
      {
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch (error) {
    console.error("Backend anime entry request failed:", error);
    return NextResponse.json(
      { detail: "Backend anime entry request failed." },
      { status: 502 }
    );
  }
}

export async function proxyDeleteAnimeLibraryEntry(animeId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/anime-list/${encodeURIComponent(animeId)}`,
      {
        method: "DELETE",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch (error) {
    console.error("Backend anime delete request failed:", error);
    return NextResponse.json(
      { detail: "Backend anime delete request failed." },
      { status: 502 }
    );
  }
}

export async function proxyAddAnimeLibraryEntry(request: Request) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/add-anime`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
      ...((longTimeoutDispatcher ? { dispatcher: longTimeoutDispatcher } : {}) as any),
    });
    return proxyBackendResponse(response);
  } catch (error) {
    console.error("Backend anime add request failed:", error);
    return NextResponse.json(
      { detail: "Backend anime add request failed." },
      { status: 502 }
    );
  }
}
