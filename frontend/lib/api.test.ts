import { afterEach, expect, test, vi } from "vitest";

import { getHealth } from "./api";

vi.mock("./config", () => ({ config: { apiUrl: "http://api.test" } }));

afterEach(() => {
  vi.unstubAllGlobals();
});

test("getHealth calls /health and returns the result", async () => {
  const health = { status: "ok", name: "RepDesk", version: "0.1.0" };
  const fetchMock = vi.fn().mockResolvedValue(Response.json(health));
  vi.stubGlobal("fetch", fetchMock);

  await expect(getHealth()).resolves.toEqual(health);
  expect(fetchMock).toHaveBeenCalledWith("http://api.test/health");
});

test("getHealth fails when the API returns an error", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 500 })));

  await expect(getHealth()).rejects.toThrow("API returned 500");
});
