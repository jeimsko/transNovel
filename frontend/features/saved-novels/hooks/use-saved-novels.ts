"use client";

import { useEffect, useState } from "react";

import { LIBRARY_NOVELS_UPDATED_EVENT } from "../lib/library-novels-events";
import { fetchLibraryNovels } from "../lib/request-library-novels";
import type { SavedNovelEntry } from "../types";

export function useSavedNovels() {
  const [novels, setNovels] = useState<SavedNovelEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let intervalId: number | null = null;

    async function loadNovels(showLoading = true) {
      if (showLoading) {
        setLoading(true);
      }

      try {
        const items = await fetchLibraryNovels();
        if (!cancelled) {
          setNovels(items);
          setError(null);

          const hasActiveTranslationJob = items.some((novel) =>
            novel.translation_job
              ? ["running", "stopping"].includes(novel.translation_job.status)
              : false
          );

          if (intervalId !== null) {
            window.clearInterval(intervalId);
            intervalId = null;
          }

          if (hasActiveTranslationJob) {
            intervalId = window.setInterval(() => {
              void loadNovels(false);
            }, 5000);
          }
        }
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "소설 리스트를 불러오지 못했습니다."
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    function handleUpdate() {
      void loadNovels(false);
    }

    void loadNovels();
    window.addEventListener(LIBRARY_NOVELS_UPDATED_EVENT, handleUpdate);

    return () => {
      cancelled = true;
      if (intervalId !== null) {
        window.clearInterval(intervalId);
      }
      window.removeEventListener(LIBRARY_NOVELS_UPDATED_EVENT, handleUpdate);
    };
  }, []);

  return { novels, loading, error };
}
