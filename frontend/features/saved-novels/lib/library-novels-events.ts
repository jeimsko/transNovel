export const LIBRARY_NOVELS_UPDATED_EVENT = "transnovel:library-novels-updated";

export function notifyLibraryNovelsUpdated() {
  if (typeof window === "undefined") {
    return;
  }

  window.dispatchEvent(new Event(LIBRARY_NOVELS_UPDATED_EVENT));
}
