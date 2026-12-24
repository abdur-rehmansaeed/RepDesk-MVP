import { createClient, type SupabaseClient } from "@supabase/supabase-js";

import { config } from "./config";

// Used only to keep the signed-in session and for authenticator codes. All data comes from our API.
let client: SupabaseClient | undefined;

export function supabase(): SupabaseClient {
  client ??= createClient(config.supabaseUrl, config.supabasePublishableKey);
  return client;
}

/** Ends the session on this device. The full page load also clears everything held in memory. */
export async function signOut(): Promise<void> {
  await supabase().auth.signOut({ scope: "local" });
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/login");
}
