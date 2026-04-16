import { NextResponse } from "next/server";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

export async function proxyListLibraryNovels() {
  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/library/novels`, {
      cache: "no-store",
    });
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library novel list request failed." },
      { status: 502 }
    );
  }
}

export async function proxySaveLibraryNovel(request: Request) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/library/novels`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library novel save request failed." },
      { status: 502 }
    );
  }
}

export async function proxyDownloadNextLibraryNovelEpisode(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/download-next`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library novel download request failed." },
      { status: 502 }
    );
  }
}

export async function proxyDownloadLibraryNovelRawBatch(
  ncode: string,
  request: Request
) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/download-batch-raw`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library raw batch download request failed." },
      { status: 502 }
    );
  }
}

export async function proxyTranslateNextLibraryNovelEpisode(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/translate-next`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library novel translate request failed." },
      { status: 502 }
    );
  }
}

export async function proxyTranslateLibraryNovelBatch(
  ncode: string,
  request: Request
) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/translate-batch`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library translate batch request failed." },
      { status: 502 }
    );
  }
}

export async function proxyGetLibraryNovelTranslationJob(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/translate-job`,
      {
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library translation job request failed." },
      { status: 502 }
    );
  }
}

export async function proxyStartLibraryNovelTranslationJob(
  ncode: string,
  request: Request
) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    payload = {};
  }

  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/translate-job/start`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library translation job start request failed." },
      { status: 502 }
    );
  }
}

export async function proxyStopLibraryNovelTranslationJob(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/translate-job/stop`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library translation job stop request failed." },
      { status: 502 }
    );
  }
}

export async function proxyRefreshLibraryNovelInfo(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/refresh-info`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library novel refresh request failed." },
      { status: 502 }
    );
  }
}

export async function proxyGetLibraryNovel(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}`,
      {
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library novel request failed." },
      { status: 502 }
    );
  }
}

export async function proxyListLibraryNovelEpisodes(ncode: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/novels/${encodeURIComponent(ncode)}/episodes`,
      {
        cache: "no-store",
      }
    );
    const text = await response.text();

    return new NextResponse(text, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ??
          "application/json; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Backend library episode list request failed." },
      { status: 502 }
    );
  }
}
