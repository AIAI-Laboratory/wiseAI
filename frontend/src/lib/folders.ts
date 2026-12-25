// Saved save-destinations, shared by every folder picker.
import { useEffect } from "react";
import { create } from "zustand";
import { api, type Folder } from "./api";
import { useLive } from "./events";

interface FolderState {
  folders: Folder[];
  defaultFolder: string | null;
  loaded: boolean;
  refresh: () => Promise<void>;
}

// Folder refreshes recursively inspect saved directories. Coalesce concurrent callers,
// but guarantee one follow-up read when a change arrives during an in-flight request.
let refreshPromise: Promise<void> | null = null;
let refreshAgain = false;

export const useFolderStore = create<FolderState>((set) => ({
  folders: [],
  defaultFolder: null,
  loaded: false,
  refresh: () => {
    if (refreshPromise) {
      refreshAgain = true;
      return refreshPromise;
    }
    refreshPromise = (async () => {
      do {
        refreshAgain = false;
        const [folders, settings] = await Promise.all([api.folders(), api.settings()]);
        set({ folders, defaultFolder: settings.defaultFolder, loaded: true });
      } while (refreshAgain);
    })().finally(() => {
      refreshPromise = null;
    });
    return refreshPromise;
  },
}));

// Image counts and covers change whenever images are saved or deleted: reload shortly after each such event.
let refreshTimer: ReturnType<typeof setTimeout> | undefined;
useLive.subscribe((state, previous) => {
  if (state.folderVersion === previous.folderVersion || !useFolderStore.getState().loaded) return;
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(() => useFolderStore.getState().refresh().catch(() => undefined), 400);
});

/** Loads folder state and re-checks saved paths when returning from Finder. */
export function useFolders() {
  const state = useFolderStore();
  const { loaded, refresh } = state;

  useEffect(() => {
    if (!loaded) refresh().catch(() => undefined);
  }, [loaded, refresh]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const sync = () => {
      if (document.visibilityState !== "visible") return;
      clearTimeout(timer);
      timer = setTimeout(() => {
        timer = undefined;
        refresh().catch(() => undefined);
      }, 100);
    };
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", sync);
    return () => {
      window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", sync);
      clearTimeout(timer);
    };
  }, [refresh]);

  return state;
}

/** Adds (or re-uses) a folder as a save destination and refreshes the list. */
export async function rememberFolder(path: string, pinned?: boolean): Promise<Folder> {
  const folder = await api.addFolder(path, pinned);
  await useFolderStore.getState().refresh();
  return folder;
}
