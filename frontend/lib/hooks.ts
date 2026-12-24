"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "./api";

type State<T> = { path: string; data?: T; error?: ApiError };

/** Loads something from the API. Pass null to wait. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<State<T>>();
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let current = true;
    api<T>(path).then(
      (data) => current && setState({ path, data }),
      (error) => current && setState({ path, error }),
    );
    return () => {
      current = false;
    };
  }, [path, version]);

  const ready = state?.path === path ? state : undefined;
  const reload = useCallback(() => setVersion((n) => n + 1), []);
  return { data: ready?.data, error: ready?.error, reload };
}

/** Runs one action at a time, so a double tap does nothing extra, and keeps its error. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | Error>();

  async function run(action: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    try {
      await action();
    } catch (failure) {
      setError(failure as Error);
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}
