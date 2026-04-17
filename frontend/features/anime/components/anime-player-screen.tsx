"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

import {
  deleteAnimeLibraryEntry,
  refreshAnimeLibraryEntry,
} from "../lib/request-anime-library";
import type { AnimeLibraryEntry } from "../types";

const ReactPlayer = dynamic(() => import("react-player").then((mod) => mod.default as any), {
  ssr: false,
  loading: () => (
    <div className="flex h-full min-h-[280px] items-center justify-center bg-[#081114] text-sm font-medium text-white/72 sm:min-h-[420px]">
      플레이어를 불러오는 중입니다.
    </div>
  ),
});

const AnyPlayer = ReactPlayer as any;

type AnimePlayerScreenProps = {
  anime: AnimeLibraryEntry;
};

type AnimePlayerNoticeKind = "success" | "info" | "error";

type AnimePlayerNotice = {
  kind: AnimePlayerNoticeKind;
  message: string;
};

function buildGradientStyle(source: string, variant = 0) {
  let hash = 0;
  const seed = `${source}:${variant}`;
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) >>> 0;
  }

  const hue = hash % 360;
  const hue2 = (hue + 34) % 360;
  const hue3 = (hue + 86) % 360;

  return {
    backgroundImage: `linear-gradient(145deg, hsl(${hue} 58% 18%), hsl(${hue2} 58% 30%) 54%, hsl(${hue3} 72% 44%))`,
  };
}

function buildArtworkStyle(source: string, variant = 0, thumbnail: string | null) {
  if (thumbnail) {
    return {
      backgroundImage: `linear-gradient(180deg, rgba(4, 10, 13, 0.08), rgba(4, 10, 13, 0.72)), url(${JSON.stringify(
        thumbnail
      )})`,
      backgroundPosition: "center",
      backgroundSize: "cover",
    };
  }

  return buildGradientStyle(source, variant);
}

function getHostname(value: string) {
  try {
    return new URL(value).hostname.replace(/^www\./, "");
  } catch {
    return value;
  }
}

function formatRegDate(value: string | null) {
  if (!value) {
    return "방금";
  }

  return value.replace("T", " ").slice(0, 16);
}

const titleClampStyle = {
  display: "-webkit-box",
  WebkitBoxOrient: "vertical" as const,
  WebkitLineClamp: 2,
  overflow: "hidden",
};

const EPISODES_PER_PAGE = 5;

export function AnimePlayerScreen({
  anime: initialAnime,
}: AnimePlayerScreenProps) {
  const router = useRouter();
  const playerShellRef = useRef<HTMLDivElement | null>(null);
  const playerRef = useRef<any>(null);
  const subtitleOverlayRef = useRef<HTMLDivElement | null>(null);
  const noticeTimerRef = useRef<number | null>(null);
  const [anime, setAnime] = useState(initialAnime);
  const [currentEpisodeIndex, setCurrentEpisodeIndex] = useState(0);
  const [deletingAnime, setDeletingAnime] = useState(false);
  const [refreshingAnime, setRefreshingAnime] = useState(false);
  const [subtitleEnabled, setSubtitleEnabled] = useState(true);
  const [continuousPlayback, setContinuousPlayback] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [notice, setNotice] = useState<AnimePlayerNotice | null>(null);
  const [episodePage, setEpisodePage] = useState(0);
  const [isPending, startTransition] = useTransition();
  const autoplayNextRef = useRef(false);

  useEffect(() => {
    setAnime(initialAnime);
    setCurrentEpisodeIndex(0);
    setEpisodePage(0);
    setIsPlaying(false);
    autoplayNextRef.current = false;
  }, [initialAnime]);

  useEffect(() => {
    if (!notice) {
      return;
    }

    if (noticeTimerRef.current !== null) {
      window.clearTimeout(noticeTimerRef.current);
    }

    noticeTimerRef.current = window.setTimeout(() => {
      setNotice(null);
      noticeTimerRef.current = null;
    }, 3200);

    return () => {
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current);
        noticeTimerRef.current = null;
      }
    };
  }, [notice]);

  useEffect(() => {
    const syncFullscreenState = () => {
      const fullscreenDocument = document as Document & {
        webkitFullscreenElement?: Element | null;
      };
      const fullscreenElement =
        document.fullscreenElement ?? fullscreenDocument.webkitFullscreenElement ?? null;
      setIsFullscreen(fullscreenElement === playerShellRef.current);
    };

    syncFullscreenState();
    document.addEventListener("fullscreenchange", syncFullscreenState);
    document.addEventListener("webkitfullscreenchange", syncFullscreenState as EventListener);

    return () => {
      document.removeEventListener("fullscreenchange", syncFullscreenState);
      document.removeEventListener("webkitfullscreenchange", syncFullscreenState as EventListener);
    };
  }, []);

  const episodes = useMemo(
    () =>
      anime.episodes.length
        ? anime.episodes
        : [
            {
              id: anime.id,
              anime_id: anime.id,
              episode_no: 1,
              episode_title: "1화",
              episode_url: anime.original_url,
              m3u8_url: anime.m3u8_url,
              subtitle_url: anime.subtitle_url,
              thumbnail: anime.thumbnail,
              is_watched: anime.is_watched,
              reg_date: anime.reg_date,
              updated_at: anime.updated_at,
            },
          ],
    [anime]
  );

  const currentEpisode = episodes[currentEpisodeIndex] ?? episodes[0];
  const watchedCount = useMemo(
    () => episodes.filter((episode) => episode.is_watched).length,
    [episodes]
  );
  const episodePageCount = useMemo(
    () => Math.max(1, Math.ceil(episodes.length / EPISODES_PER_PAGE)),
    [episodes]
  );
  const visibleEpisodes = useMemo(() => {
    const startIndex = episodePage * EPISODES_PER_PAGE;
    return episodes.slice(startIndex, startIndex + EPISODES_PER_PAGE);
  }, [episodes, episodePage]);

  function showNotice(message: string, kind: AnimePlayerNoticeKind = "info") {
    setNotice({ kind, message });
  }

  async function toggleFullscreen() {
    const shell = playerShellRef.current;
    if (!shell) {
      return;
    }

    const fullscreenDocument = document as Document & {
      webkitFullscreenElement?: Element | null;
      webkitExitFullscreen?: (() => Promise<void> | void) | undefined;
    };

    const fullscreenElement =
      document.fullscreenElement ?? fullscreenDocument.webkitFullscreenElement ?? null;
    const isActive = fullscreenElement === shell;

    try {
      if (isActive) {
        if (document.exitFullscreen) {
          await document.exitFullscreen();
        } else if (fullscreenDocument.webkitExitFullscreen) {
          await fullscreenDocument.webkitExitFullscreen();
        }
        return;
      }

      if (shell.requestFullscreen) {
        await shell.requestFullscreen();
        return;
      }

      const webkitShell = shell as HTMLDivElement & {
        webkitRequestFullscreen?: () => Promise<void> | void;
      };
      if (webkitShell.webkitRequestFullscreen) {
        await webkitShell.webkitRequestFullscreen();
      }
    } catch {
      showNotice("전체화면 전환에 실패했습니다.", "error");
    }
  }

  // 👇 [추가된 부분] 원래 주소를 FastAPI 프록시 주소로 감쌉니다.
  const FASTAPI_HOST = "http://localhost:8000"; // (나중에 맥 미니 IP로 변경할 부분)
  const proxiedUrl = currentEpisode.m3u8_url
    ? `${FASTAPI_HOST}/api/proxy/m3u8?url=${encodeURIComponent(currentEpisode.m3u8_url)}`
    : "";

  useEffect(() => {
    if (autoplayNextRef.current) {
      autoplayNextRef.current = false;
      setIsPlaying(true);
      return;
    }

    setIsPlaying(false);
  }, [proxiedUrl]);

  useEffect(() => {
    let cancelled = false;
    let retries = 0;

    const applyMediaAttributes = () => {
      if (cancelled) {
        return;
      }

      const media =
        playerRef.current?.nativeEl ?? playerRef.current?.shadowRoot?.querySelector?.("video");

      if (!media) {
        if (retries < 20) {
          retries += 1;
          window.setTimeout(applyMediaAttributes, 100);
        }
        return;
      }

      try {
        media.setAttribute("controlsList", "nofullscreen noremoteplayback nodownload");
      } catch {
        // 일부 브라우저는 controlsList를 속성으로만 지원하므로 무시합니다.
      }

      try {
        const controlsList = media.controlsList as
          | { add?: (...tokens: string[]) => void }
          | undefined;
        controlsList?.add?.("nofullscreen");
        controlsList?.add?.("noremoteplayback");
      } catch {
        // controlsList 토큰 API를 지원하지 않아도 다른 방식이 동작합니다.
      }

      try {
        media.disablePictureInPicture = true;
      } catch {
        // readonly 환경이면 무시합니다.
      }

      try {
        media.disableRemotePlayback = true;
      } catch {
        // readonly 환경이면 무시합니다.
      }
    };

    applyMediaAttributes();

    return () => {
      cancelled = true;
    };
  }, [proxiedUrl]);

  useEffect(() => {
    const overlay = subtitleOverlayRef.current;
    if (overlay) {
      overlay.textContent = "";
      overlay.style.display = "none";
    }

    if (!currentEpisode.subtitle_url || !subtitleEnabled) {
      return;
    }

    const readSubtitleText = () => {
      const media =
        playerRef.current?.nativeEl ?? playerRef.current?.shadowRoot?.querySelector?.("video");
      const textTracks: TextTrackList | undefined = media?.textTracks;
      const track = textTracks
        ? Array.from(textTracks).find(
            (candidate) => candidate.kind === "subtitles" || candidate.kind === "captions"
          )
        : null;

      if (!track) {
        return "";
      }

      track.mode = "hidden";

      return Array.from(track.activeCues ?? [])
        .map((cue) => {
          const subtitleCue = cue as TextTrackCue & { text?: string };
          return subtitleCue.text?.trim() ?? "";
        })
        .filter(Boolean)
        .join("\n");
    };

    const updateOverlay = () => {
      const text = readSubtitleText();
      if (!overlay) {
        return;
      }

      overlay.textContent = text;
      overlay.style.display = text ? "block" : "none";
    };

    const timer = setInterval(updateOverlay, 180);
    updateOverlay();

    return () => {
      clearInterval(timer);
      if (overlay) {
        overlay.textContent = "";
        overlay.style.display = "none";
      }
    };
  }, [currentEpisode.subtitle_url, subtitleEnabled]);

  function handleSelectEpisode(nextEpisodeIndex: number, shouldPlay = false) {
    autoplayNextRef.current = shouldPlay;
    setIsPlaying(shouldPlay);
    setCurrentEpisodeIndex(nextEpisodeIndex);
    setEpisodePage(Math.floor(nextEpisodeIndex / EPISODES_PER_PAGE));
  }

  function handleEnded() {
    if (!continuousPlayback) {
      setIsPlaying(false);
      return;
    }

    const nextEpisodeIndex = currentEpisodeIndex + 1;
    if (nextEpisodeIndex >= episodes.length) {
      setIsPlaying(false);
      showNotice("마지막 회차입니다.", "info");
      return;
    }

    handleSelectEpisode(nextEpisodeIndex, true);
  }

  async function handleDeleteAnime() {
    const confirmed = window.confirm(`"${anime.title}" 항목을 삭제할까요?`);
    if (!confirmed) {
      return;
    }

    setDeletingAnime(true);

    try {
      await deleteAnimeLibraryEntry(anime.id);
      startTransition(() => {
        router.replace("/anime");
      });
    } catch (error) {
      showNotice(error instanceof Error ? error.message : "애니메이션 삭제에 실패했습니다.", "error");
    } finally {
      setDeletingAnime(false);
    }
  }

  async function handleRefreshAnime() {
    if (refreshingAnime) {
      return;
    }

    const selectedEpisodeNo = currentEpisode.episode_no;

    setRefreshingAnime(true);

    try {
      const refreshedAnime = await refreshAnimeLibraryEntry(anime.id);
      setAnime(refreshedAnime);

      const nextIndex = refreshedAnime.episodes.findIndex(
        (episode) => episode.episode_no === selectedEpisodeNo
      );
      setCurrentEpisodeIndex(
        nextIndex >= 0
          ? nextIndex
          : Math.max(refreshedAnime.episodes.length - 1, 0)
      );
      setEpisodePage(
        Math.floor(
          (nextIndex >= 0
            ? nextIndex
            : Math.max(refreshedAnime.episodes.length - 1, 0)) / EPISODES_PER_PAGE
        )
      );
      const refreshMessage = refreshedAnime.message?.trim() || "회차 갱신을 완료했습니다.";
      showNotice(
        refreshMessage,
        refreshMessage.includes("없습니다") ? "info" : "success"
      );
    } catch (error) {
      showNotice(
        error instanceof Error ? error.message : "애니메이션 업데이트에 실패했습니다.",
        "error"
      );
    } finally {
      setRefreshingAnime(false);
    }
  }

  if (!anime) {
    return (
      <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
        <div className="mx-auto flex max-w-5xl flex-col gap-6">
          <Link
            href="/anime"
            className="inline-flex w-fit items-center gap-2 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
          >
            <span aria-hidden="true" className="text-base leading-none">
              ←
            </span>
            <span>목록으로</span>
          </Link>
          <section className="panel rounded-[2rem] p-8">
            <p className="text-sm font-semibold text-[var(--accent-strong)]">Anime Library</p>
            <h1 className="mt-3 text-3xl font-black tracking-tight text-[var(--foreground)]">
              재생할 항목이 없습니다.
            </h1>
            <p className="mt-4 text-sm leading-7 text-[var(--muted)]">
              라이브러리에 등록된 애니메이션이 있어야 플레이어를 열 수 있습니다.
            </p>
          </section>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
      {notice ? (
        <div
          className={`pointer-events-none fixed right-4 top-4 z-50 w-[min(92vw,24rem)] rounded-2xl border px-4 py-3 shadow-[0_24px_70px_rgba(8,17,20,0.18)] backdrop-blur ${
            notice.kind === "success"
              ? "border-[rgba(22,163,74,0.24)] bg-[rgba(240,253,244,0.96)] text-[#14532d]"
              : notice.kind === "error"
                ? "border-[rgba(220,38,38,0.22)] bg-[rgba(254,242,242,0.96)] text-[#991b1b]"
                : "border-[rgba(15,118,110,0.18)] bg-[rgba(240,253,250,0.96)] text-[var(--foreground)]"
          }`}
        >
          <div className="text-[11px] font-bold tracking-[0.28em] uppercase">
            {notice.kind === "success" ? "완료" : notice.kind === "error" ? "오류" : "안내"}
          </div>
          <p className="mt-1 text-sm leading-6">{notice.message}</p>
        </div>
      ) : null}
      <div className="mx-auto flex max-w-7xl flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href="/anime"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--accent-strong)] bg-[#fff7ea] px-4 py-2 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[#f8ebcb]"
            >
              <span aria-hidden="true" className="text-base leading-none">
                ←
              </span>
              <span>목록으로</span>
            </Link>
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-full border border-[var(--line)] bg-white/70 px-4 py-2 text-sm font-semibold text-[var(--foreground)] transition hover:bg-white"
            >
              홈
            </Link>
          </div>
          <div className="rounded-full border border-[var(--line)] bg-white/70 px-4 py-2 text-xs font-semibold tracking-[0.22em] text-[var(--muted)] uppercase">
            Series HLS Playback
          </div>
        </div>

        <section className="panel rounded-[2rem] p-4 sm:p-6 lg:p-8">
          <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-3xl">
              <p className="text-xs font-semibold tracking-[0.3em] text-[var(--accent-strong)] uppercase">
                Anime Player
              </p>
              <h1
                className="mt-3 text-3xl font-black tracking-tight text-[var(--foreground)] sm:text-4xl"
                style={titleClampStyle}
                title={anime.title}
              >
                {anime.title}
              </h1>
              <p className="mt-4 text-sm leading-7 text-[var(--muted)] sm:text-base">
                선택한 회차의 .m3u8 스트림을 바로 불러옵니다. 오른쪽 회차를 누르면
                화면과 URL이 즉시 바뀌고, 재생은 직접 눌러야 시작됩니다.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-[1.4rem] border border-[var(--line)] bg-white/75 px-5 py-4">
                <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  회차 수
                </div>
                <div className="mt-2 text-lg font-bold text-[var(--foreground)]">
                  {episodes.length}개
                </div>
                <div className="mt-1 text-sm text-[var(--muted)]">
                  {watchedCount}개 시청 완료
                </div>
              </div>
              <div className="rounded-[1.4rem] border border-[var(--line)] bg-white/75 px-5 py-4">
                <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  상태
                </div>
                <div className="mt-2 text-lg font-bold text-[var(--foreground)]">
                  {anime.is_watched ? "시청 완료" : "시청 대기"}
                </div>
                <div className="mt-1 text-sm text-[var(--muted)]">
                  {anime.is_watched ? "회차가 모두 시청 처리되었습니다." : "미시청 회차가 남아 있습니다."}
                </div>
              </div>
              <div className="rounded-[1.4rem] border border-[var(--line)] bg-white/75 px-5 py-4">
                <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                  최신 회차
                </div>
                <div className="mt-2 text-lg font-bold text-[var(--foreground)]">
                  {anime.latest_episode_title ?? "1화"}
                </div>
                <div className="mt-1 text-sm text-[var(--muted)]">
                  {anime.updated_at ? `갱신 ${formatRegDate(anime.updated_at)}` : "등록됨"}
                </div>
              </div>
            </div>
          </div>

          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.55fr)_380px]">
            <div className="flex min-w-0 flex-col gap-4">
              <div
                ref={playerShellRef}
                className="anime-player-shell overflow-hidden rounded-[1.7rem] border border-white/10 bg-[#081114] shadow-[0_24px_80px_rgba(8,17,20,0.3)]"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-4 py-3 text-xs font-semibold tracking-[0.2em] text-white/72 uppercase">
                  <span className="max-w-[70%] truncate" title={currentEpisode.episode_title}>
                    {currentEpisode.episode_title}
                  </span>
                  <span>{getHostname(currentEpisode.m3u8_url)}</span>
                </div>
                <div className="relative aspect-video bg-[#081114]">
                  <AnyPlayer
                    ref={playerRef}
                    key={proxiedUrl}
                    src={proxiedUrl}
                    crossOrigin="anonymous"
                    playing={isPlaying}
                    controls={true}
                    disablePictureInPicture={true}
                    disableRemotePlayback={true}
                    width="100%"
                    height="100%"
                    playsInline={true}
                    onPlaying={() => setIsPlaying(true)}
                    onPause={() => setIsPlaying(false)}
                    onEnded={handleEnded}
                    config={{
                      hls: {
                        enableWorker: true,
                        lowLatencyMode: true,
                        backBufferLength: 90,
                      },
                    }}
                  >
                    {currentEpisode.subtitle_url ? (
                      <track
                        kind="subtitles"
                        src={currentEpisode.subtitle_url}
                        srcLang="ko"
                        label="자막"
                        default
                      />
                    ) : null}
                  </AnyPlayer>

                  {currentEpisode.subtitle_url ? (
                    <div className="pointer-events-none absolute inset-x-0 bottom-6 z-20 flex justify-center px-4 sm:bottom-8">
                      <div
                        ref={subtitleOverlayRef}
                        className="max-w-[92%] rounded-2xl px-4 py-2 text-center text-base font-extrabold leading-7 text-white sm:text-lg"
                        aria-hidden="true"
                        style={{
                          display: "none",
                          textShadow:
                            "0 2px 8px rgba(0,0,0,0.95), 0 0 2px rgba(0,0,0,1)",
                        }}
                      >
                      </div>
                    </div>
                  ) : null}
                </div>
              </div>

              <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(240px,320px)]">
                <article className="rounded-[1.6rem] border border-[var(--line)] bg-white/72 p-5">
                  <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                    현재 회차
                  </div>
                  <div
                    className="mt-3 aspect-[16/9] overflow-hidden rounded-[1.15rem] border border-[var(--line)] bg-[#102027]"
                    style={buildArtworkStyle(anime.title, currentEpisode.episode_no, currentEpisode.thumbnail ?? anime.thumbnail)}
                  />
                  <p className="mt-3 text-sm leading-7 text-[var(--foreground)]">
                    {anime.title}
                  </p>
                  <p className="mt-2 text-sm leading-7 text-[var(--muted)]">
                    {currentEpisode.episode_title} · 등록 {formatRegDate(currentEpisode.reg_date ?? anime.reg_date)}
                  </p>
                </article>

                <article className="rounded-[1.6rem] border border-[var(--line)] bg-white/72 p-5">
                  <div className="text-xs font-semibold tracking-[0.24em] text-[var(--muted)] uppercase">
                    현재 스트림 URL
                  </div>
                  <p className="mt-3 break-all text-sm leading-6 text-[var(--foreground)]">
                    {currentEpisode.m3u8_url}
                  </p>
                </article>
              </div>
            </div>

            <aside className="flex min-w-0 flex-col gap-4">
              <div
                className="relative overflow-hidden rounded-[1.7rem] px-5 py-6 text-white"
                style={buildArtworkStyle(anime.title, anime.id, anime.thumbnail)}
              >
                <div className="absolute inset-0 bg-[radial-gradient(circle_at_top,rgba(255,255,255,0.24),transparent_42%)]" />
                <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(6,16,22,0.02),rgba(6,16,22,0.34))]" />
                <div className="relative">
                  <span className="inline-flex rounded-full border border-white/20 bg-white/12 px-3 py-1 text-[11px] font-semibold tracking-[0.22em] uppercase text-white/90">
                    {anime.is_watched ? "시청완료" : "미시청"}
                  </span>
                  <p className="mt-5 text-xs font-semibold tracking-[0.24em] text-white/75 uppercase">
                    {getHostname(anime.original_url)}
                  </p>
                  <div
                    className="mt-3 text-2xl font-black tracking-tight"
                    style={titleClampStyle}
                    title={anime.title}
                  >
                    {anime.title}
                  </div>
                </div>
              </div>

              <div className="rounded-[1.7rem] border border-[var(--line)] bg-white/78 p-4">
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="text-lg font-bold text-[var(--foreground)]">회차 목록</h2>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleRefreshAnime}
                      disabled={refreshingAnime}
                      className="rounded-full border border-[rgba(217,119,6,0.24)] bg-[rgba(217,119,6,0.12)] px-3 py-1 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[rgba(217,119,6,0.18)] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {refreshingAnime ? "갱신 중..." : "회차 갱신"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setSubtitleEnabled((current) => !current)}
                      disabled={!currentEpisode.subtitle_url}
                      aria-pressed={subtitleEnabled && Boolean(currentEpisode.subtitle_url)}
                      className={`rounded-full border px-3 py-1 text-sm font-semibold transition ${
                        currentEpisode.subtitle_url
                          ? subtitleEnabled
                            ? "border-[rgba(15,118,110,0.2)] bg-[rgba(15,118,110,0.12)] text-[var(--accent-strong)] hover:bg-[rgba(15,118,110,0.16)]"
                            : "border-[var(--line)] bg-white text-[var(--muted)] hover:bg-[rgba(19,36,43,0.04)]"
                          : "cursor-not-allowed border-[var(--line)] bg-white text-[var(--muted)] opacity-60"
                      }`}
                    >
                      {currentEpisode.subtitle_url ? (subtitleEnabled ? "자막 ON" : "자막 OFF") : "자막 없음"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setContinuousPlayback((current) => !current)}
                      aria-pressed={continuousPlayback}
                      className={`rounded-full border px-3 py-1 text-sm font-semibold transition ${
                        continuousPlayback
                          ? "border-[rgba(15,118,110,0.2)] bg-[rgba(15,118,110,0.12)] text-[var(--accent-strong)] hover:bg-[rgba(15,118,110,0.16)]"
                          : "border-[var(--line)] bg-white text-[var(--muted)] hover:bg-[rgba(19,36,43,0.04)]"
                      }`}
                    >
                      {continuousPlayback ? "연속 재생 ON" : "연속 재생 OFF"}
                    </button>
                    <button
                      type="button"
                      onClick={toggleFullscreen}
                      className="rounded-full border border-[rgba(15,118,110,0.2)] bg-[rgba(15,118,110,0.12)] px-3 py-1 text-sm font-semibold text-[var(--accent-strong)] transition hover:bg-[rgba(15,118,110,0.16)]"
                    >
                      {isFullscreen ? "전체화면 종료" : "전체화면"}
                    </button>
                    <div className="rounded-full border border-[var(--line)] bg-white px-3 py-1 text-sm font-semibold text-[var(--accent-strong)]">
                      {isPending ? "전환 중" : "실시간"}
                    </div>
                  </div>
                </div>

                <div className="mt-4 flex max-h-[540px] flex-col gap-3 overflow-y-auto pr-1">
                  {visibleEpisodes.map((episode, pageIndex) => {
                    const index = episodePage * EPISODES_PER_PAGE + pageIndex;
                    const isActive = currentEpisode.episode_no === episode.episode_no;
                    const isWatched = episode.is_watched && !isActive;

                    return (
                      <div
                        key={episode.id}
                        className="flex items-stretch gap-2"
                      >
                        <button
                          type="button"
                          onClick={() => handleSelectEpisode(index, false)}
                          aria-pressed={isActive}
                          className={`min-w-0 flex-1 rounded-[1.25rem] border px-4 py-4 text-left transition ${
                            isActive
                              ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent-strong)] shadow-[0_16px_40px_rgba(15,118,110,0.12)]"
                              : "border-[var(--line)] bg-white text-[var(--foreground)] hover:border-[rgba(15,118,110,0.28)] hover:bg-[rgba(15,118,110,0.05)]"
                          } ${isWatched ? "opacity-70 grayscale-[0.1]" : ""}`}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                              <div className="truncate text-sm font-bold">{episode.episode_title}</div>
                              <div className="mt-1 text-sm text-[var(--muted)]">회차 {episode.episode_no}</div>
                            </div>
                            <span
                              className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                                isActive
                                  ? "bg-[rgba(15,118,110,0.14)] text-[var(--accent-strong)]"
                                  : "bg-[rgba(19,36,43,0.06)] text-[var(--muted)]"
                              }`}
                            >
                              {isActive ? "재생 중" : episode.is_watched ? "시청" : "선택"}
                            </span>
                          </div>
                          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-[var(--muted)]">
                            <span className="rounded-full border border-[var(--line)] bg-white px-2.5 py-1 font-semibold">
                              {formatRegDate(episode.reg_date ?? anime.reg_date)}
                            </span>
                            <span className="rounded-full border border-[var(--line)] bg-white px-2.5 py-1 font-semibold">
                              {getHostname(episode.m3u8_url)}
                            </span>
                          </div>
                        </button>
                      </div>
                    );
                  })}
                </div>

                <div className="mt-4 flex items-center justify-between gap-3 border-t border-[var(--line)] pt-4">
                  <div className="flex min-w-0 flex-wrap items-center gap-2 text-xs text-[var(--muted)]">
                    <span>등록 {formatRegDate(anime.reg_date)}</span>
                    <span>·</span>
                    <span>갱신 {formatRegDate(anime.updated_at)}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    {episodePageCount > 1 ? (
                      <>
                        <button
                          type="button"
                          onClick={() => setEpisodePage((current) => Math.max(current - 1, 0))}
                          disabled={episodePage <= 0}
                          className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[rgba(19,36,43,0.04)] disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          이전
                        </button>
                        <div className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--muted)]">
                          {episodePage + 1} / {episodePageCount}
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setEpisodePage((current) => Math.min(current + 1, episodePageCount - 1))
                          }
                          disabled={episodePage >= episodePageCount - 1}
                          className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--foreground)] transition hover:bg-[rgba(19,36,43,0.04)] disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          다음
                        </button>
                      </>
                    ) : null}
                    <button
                      type="button"
                      onClick={handleDeleteAnime}
                      disabled={deletingAnime || isPending}
                      className="shrink-0 rounded-full border border-[rgba(185,28,28,0.2)] bg-white px-4 py-2 text-xs font-semibold text-[#b91c1c] transition hover:bg-[#fff5f5] disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {deletingAnime ? "삭제 중" : "삭제"}
                    </button>
                  </div>
                </div>
              </div>
            </aside>
          </div>
        </section>
      </div>
    </main>
  );
}
