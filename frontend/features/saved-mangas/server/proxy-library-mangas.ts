import { NextResponse } from "next/server";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

function readFetchError(error: unknown) {
  if (error instanceof Error && error.message) {
    return error.message;
  }

  return "unknown fetch error";
}

async function fetchWithRetry(
  input: string,
  init: RequestInit,
  retries = 0
): Promise<Response> {
  let lastError: unknown;

  for (let attempt = 0; attempt <= retries; attempt += 1) {
    try {
      return await fetch(input, init);
    } catch (error) {
      lastError = error;
      if (attempt < retries) {
        await new Promise((resolve) => setTimeout(resolve, 350));
      }
    }
  }

  throw lastError;
}

async function proxyBackendResponse(response: Response) {
  const text = await response.text();

  return new NextResponse(text, {
    status: response.status,
    headers: {
      "content-type":
        response.headers.get("content-type") ?? "application/json; charset=utf-8",
    },
  });
}

export async function proxyListLibraryMangas() {
  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/library/mangas`, {
      cache: "no-store",
    });
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend library manga list request failed." },
      { status: 502 }
    );
  }
}

export async function proxySaveLibraryManga(request: Request) {
  let payload: unknown;

  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body." }, { status: 400 });
  }

  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/library/mangas`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend library manga save request failed." },
      { status: 502 }
    );
  }
}

export async function proxyDeleteLibraryManga(mangaId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}`,
      {
        method: "DELETE",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend library manga delete request failed." },
      { status: 502 }
    );
  }
}

export async function proxyUpdateLibraryManga(
  mangaId: string,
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
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}`,
      {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend library manga update request failed." },
      { status: 502 }
    );
  }
}

export async function proxyRefreshLibraryMangaEpisodes(mangaId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/refresh-episodes`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga episode refresh request failed." },
      { status: 502 }
    );
  }
}

export async function proxySyncLibraryMangaStorage(mangaId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/sync-storage`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga storage sync request failed." },
      { status: 502 }
    );
  }
}

export async function proxyGetLibraryMangaHealthCheck(mangaId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/health-check`,
      {
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga help check request failed." },
      { status: 502 }
    );
  }
}

export async function proxySyncLibraryMangaMacMini(mangaId: string) {
  const url = `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/sync-macmini`;
  try {
    const response = await fetchWithRetry(
      url,
      {
        method: "POST",
        cache: "no-store",
      },
      1
    );
    return proxyBackendResponse(response);
  } catch (error) {
    return NextResponse.json(
      {
        detail: `Backend manga Mac mini sync request failed: ${readFetchError(error)} (${url})`,
      },
      { status: 502 }
    );
  }
}

export async function proxyGetLibraryMangaMacMiniSyncStatus(mangaId: string) {
  const url = `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/sync-macmini/status`;
  try {
    const response = await fetch(url, { cache: "no-store" });
    return proxyBackendResponse(response);
  } catch (error) {
    return NextResponse.json(
      {
        detail: `Backend manga Mac mini sync status request failed: ${readFetchError(error)} (${url})`,
      },
      { status: 502 }
    );
  }
}

export async function proxyDownloadNextLibraryMangaEpisode(mangaId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/download-next`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga download request failed." },
      { status: 502 }
    );
  }
}

export async function proxyDownloadLibraryMangaEpisodeById(
  mangaId: string,
  episodeId: number
) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/download`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga episode download request failed." },
      { status: 502 }
    );
  }
}

export async function proxySkipLibraryMangaEpisodeById(
  mangaId: string,
  episodeId: number
) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/skip`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga episode skip request failed." },
      { status: 502 }
    );
  }
}

export async function proxyUnskipLibraryMangaEpisodeById(
  mangaId: string,
  episodeId: number
) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/unskip`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga episode unskip request failed." },
      { status: 502 }
    );
  }
}

export async function proxyDownloadLibraryMangaEpisodeBatch(
  mangaId: string,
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
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/download-batch`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga batch download request failed." },
      { status: 502 }
    );
  }
}

export async function proxyListLibraryMangaEpisodes(mangaId: string) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes`,
      {
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga episode list request failed." },
      { status: 502 }
    );
  }
}

export async function proxyGetLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number
) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr`,
      {
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga OCR detail request failed." },
      { status: 502 }
    );
  }
}

export async function proxyPrepareLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number,
  lane = 1
) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/prepare/${lane}`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga OCR prepare request failed." },
      { status: 502 }
    );
  }
}

export async function proxyRunLibraryMangaEpisodeOcr(
  mangaId: string,
  episodeId: number,
  lane = 1
) {
  try {
    const response = await fetch(
      `${BACKEND_BASE_URL}/api/library/mangas/${encodeURIComponent(mangaId)}/episodes/${episodeId}/ocr/run/${lane}`,
      {
        method: "POST",
        cache: "no-store",
      }
    );
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend manga OCR run request failed." },
      { status: 502 }
    );
  }
}
