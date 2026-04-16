import { NextResponse } from "next/server";

const BACKEND_BASE_URL = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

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

export async function proxyListAnimeLibrary() {
  try {
    const response = await fetch(`${BACKEND_BASE_URL}/api/anime-list`, {
      cache: "no-store",
    });
    return proxyBackendResponse(response);
  } catch {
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
  } catch {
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
  } catch {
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
    });
    return proxyBackendResponse(response);
  } catch {
    return NextResponse.json(
      { detail: "Backend anime add request failed." },
      { status: 502 }
    );
  }
}
