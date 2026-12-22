import { config } from "./config";

export type Health = {
  status: string;
  name: string;
  version: string;
};

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${config.apiUrl}${path}`);
  if (!response.ok) {
    throw new Error(`API returned ${response.status}`);
  }
  return response.json();
}

export function getHealth(): Promise<Health> {
  return get<Health>("/health");
}
