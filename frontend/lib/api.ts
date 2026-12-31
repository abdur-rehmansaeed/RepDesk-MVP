import { config } from "./config";
import { signOut, supabase } from "./supabase";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code?: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

type Options = { method?: string; body?: unknown; form?: FormData; signedIn?: boolean; seconds?: number };

async function send(path: string, { method, body, form, signedIn = true, seconds }: Options = {}) {
  const headers: Record<string, string> = {};
  if (signedIn) {
    const { data } = await supabase().auth.getSession();
    if (data.session) headers.Authorization = `Bearer ${data.session.access_token}`;
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${config.apiUrl}${path}`, {
      method: method ?? (body !== undefined || form ? "POST" : "GET"),
      headers,
      body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
      signal: seconds ? AbortSignal.timeout(seconds * 1000) : undefined,
    });
  } catch (failure) {
    if ((failure as Error).name === "TimeoutError") throw new ApiError(0, "This is taking too long. Please try again.");
    throw new ApiError(0, "Cannot reach RepDesk. Check your internet and try again.");
  }
  if (response.ok) return response;

  const details = await response.json().catch(() => ({}));
  if (response.status === 401 && signedIn) await signOut();
  throw new ApiError(
    response.status,
    details.message ?? "Something went wrong. Please try again.",
    details.code,
    details,
  );
}

export async function api<T = void>(path: string, options?: Options): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function download(path: string, fileName: string, options?: Options): Promise<void> {
  const blob = await (await send(path, options)).blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(link.href);
}
