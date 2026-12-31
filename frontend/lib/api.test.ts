import { afterEach, expect, test, vi } from "vitest";

import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

test("a request with a time limit gives up with a clear message", async () => {
  // Never answers, like a server that hangs, until the time limit stops it.
  const hangs = (_: string, { signal }: RequestInit) =>
    new Promise((_, fail) => signal!.addEventListener("abort", () => fail(signal!.reason)));
  vi.stubGlobal("fetch", hangs);
  await expect(api("/slow", { signedIn: false, seconds: 0.05 })).rejects.toThrow("This is taking too long. Please try again.");
});

test("a lost connection is named as one", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
  await expect(api("/x", { signedIn: false })).rejects.toThrow("Cannot reach RepDesk.");
});
