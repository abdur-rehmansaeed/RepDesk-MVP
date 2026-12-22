// The only place the web app reads settings from.
// Next.js needs each NEXT_PUBLIC_ name written out in full.
export const config = {
  appName: process.env.NEXT_PUBLIC_APP_NAME ?? "",
  appVersion: process.env.NEXT_PUBLIC_APP_VERSION ?? "",
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? "",
  supabaseUrl: process.env.NEXT_PUBLIC_SUPABASE_URL ?? "",
  supabasePublishableKey: process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "",
};
