/**
 * Small key-value storage interface. The browser is the only version now.
 * An account-backed store can replace this later without changing callers.
 */

export type KeyValueStore = {
  available: boolean;
  get(key: string): string | null;
  set(key: string, value: string): boolean;
  remove(key: string): void;
};

function probe(storage: Storage | undefined): boolean {
  if (!storage) return false;
  const key = "__transferly_probe__";
  try {
    storage.setItem(key, "1");
    storage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}

export function browserStore(kind: "local" | "session" = "local"): KeyValueStore {
  const storage = typeof window === "undefined" ? undefined : kind === "local" ? window.localStorage : window.sessionStorage;
  const available = probe(storage);
  return {
    available,
    get(key) {
      if (!available || !storage) return null;
      try {
        return storage.getItem(key);
      } catch {
        return null;
      }
    },
    set(key, value) {
      if (!available || !storage) return false;
      try {
        storage.setItem(key, value);
        return true;
      } catch {
        return false;
      }
    },
    remove(key) {
      if (!available || !storage) return;
      try {
        storage.removeItem(key);
      } catch {
        // Storage can disappear after the first successful write.
      }
    },
  };
}

export function readJson<T>(store: KeyValueStore, key: string): T | null {
  const raw = store.get(key);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

export function writeJson(store: KeyValueStore, key: string, value: unknown): boolean {
  return store.set(key, JSON.stringify(value));
}
