import { createClient } from "@supabase/supabase-js";

// Supabase project settings, set at build time (Render static site → Environment).
// The publishable (anon) key is safe in the browser; never put the service_role key here.
const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_PUBLISHABLE_KEY = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;

export const authConfigured = Boolean(SUPABASE_URL && SUPABASE_PUBLISHABLE_KEY);

export const supabase = authConfigured
  ? createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY)
  : null;

// Headers that prove to the backend who is signed in. Empty when signed out.
export async function getAuthHeaders() {
  if (!supabase) {
    return {};
  }
  const { data } = await supabase.auth.getSession();
  const token = data?.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// Turn a FastAPI error body into a readable message.
export function errorMessageFrom(data, fallback) {
  const detail = data?.detail;
  if (typeof detail === "string") return detail;
  if (detail?.message) return detail.message;
  if (data?.message) return data.message;
  return fallback;
}
