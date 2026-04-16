"use client";

import { useMemo, useSyncExternalStore } from "react";

import {
  parseTitleSelectionSnapshot,
  readTitleSelectionSnapshot,
} from "../lib/read-title-selection";
import { TITLE_SELECTION_UPDATED_EVENT } from "../lib/save-title-selection";

function subscribeToTitleSelection(onStoreChange: () => void) {
  if (typeof window === "undefined") {
    return () => {};
  }

  window.addEventListener("storage", onStoreChange);
  window.addEventListener(TITLE_SELECTION_UPDATED_EVENT, onStoreChange);

  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener(TITLE_SELECTION_UPDATED_EVENT, onStoreChange);
  };
}

export function useSavedTitleSelection() {
  const selectionSnapshot = useSyncExternalStore(
    subscribeToTitleSelection,
    readTitleSelectionSnapshot,
    () => null
  );

  return useMemo(
    () => parseTitleSelectionSnapshot(selectionSnapshot),
    [selectionSnapshot]
  );
}
