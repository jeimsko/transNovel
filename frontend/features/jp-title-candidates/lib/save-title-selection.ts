import type { SavedTitleSelection } from "../types";

export const TITLE_SELECTION_STORAGE_KEY = "transnovel.titleSelection.v2";
export const TITLE_SELECTION_UPDATED_EVENT = "transnovel:title-selection-updated";

export function saveTitleSelection(selection: SavedTitleSelection) {
  if (typeof window === "undefined") {
    return;
  }

  window.sessionStorage.setItem(
    TITLE_SELECTION_STORAGE_KEY,
    JSON.stringify(selection)
  );
  window.dispatchEvent(new Event(TITLE_SELECTION_UPDATED_EVENT));
}

export function clearTitleSelection() {
  if (typeof window === "undefined") {
    return;
  }

  window.sessionStorage.removeItem(TITLE_SELECTION_STORAGE_KEY);
  window.dispatchEvent(new Event(TITLE_SELECTION_UPDATED_EVENT));
}
