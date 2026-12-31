"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "./api";
import { today } from "./format";

type State<T> = { path: string; data?: T; error?: ApiError };

/** Loads something from the API. Pass null to wait. A new "stamp", such as the date, loads it again. */
export function useApi<T>(path: string | null, stamp?: string) {
  const [state, setState] = useState<State<T>>();
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let current = true;
    api<T>(path).then(
      (data) => current && setState({ path, data }),
      (error: ApiError) => {
        // With weak internet the page keeps what it has, and any password it is showing.
        const passing = error.status === 0 || error.status >= 500;
        if (current) setState((old) => ({ path, error, data: passing && old?.path === path ? old.data : undefined }));
      },
    );
    return () => {
      current = false;
    };
  }, [path, version, stamp]);

  const ready = state?.path === path ? state : undefined;
  const reload = useCallback(() => setVersion((n) => n + 1), []);
  return { data: ready?.data, error: ready?.error, reload };
}

/** The value once it has stopped changing for a moment, so a search does not run for every letter. */
export function useSettled<T>(value: T, wait = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), wait);
    return () => clearTimeout(timer);
  }, [value, wait]);
  return settled;
}

/** Today in Pakistan. It changes by itself at midnight, also after the device was asleep. */
export function useToday(): string {
  const [date, setDate] = useState(today);
  useEffect(() => {
    const check = () => setDate(today());
    const timer = setInterval(check, 30_000);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, []);
  return date;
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
