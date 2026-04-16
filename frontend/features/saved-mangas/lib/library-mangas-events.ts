export const LIBRARY_MANGAS_UPDATED_EVENT = "transnovel:library-mangas-updated";

export function notifyLibraryMangasUpdated() {
  if (typeof window === "undefined") {
    return;
  }

  window.dispatchEvent(new Event(LIBRARY_MANGAS_UPDATED_EVENT));
}
