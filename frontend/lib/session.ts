import { api } from "./api";
import { supabase } from "./supabase";

export type Role = "owner" | "staff" | "coach" | "member";

export type Me = {
  user_id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  contact_phone: string | null;
  is_superadmin: boolean;
  must_change_password: boolean;
  role: Role | null;
  gym_name: string | null;
  gym_slug: string | null;
  needs_mfa: boolean;
};

type Session = { access_token: string; refresh_token: string; me: Me };

/** Pages of a gym, by role. The first one is where that role lands. */
export const PAGES: Record<Role, { path: string; label: string }[]> = {
  owner: [
    { path: "dashboard", label: "Today" },
    { path: "check-in", label: "Check-in" },
    { path: "members", label: "Members" },
    { path: "fees", label: "Fees" },
    { path: "schedule", label: "Schedule" },
    { path: "messages", label: "Messages" },
    { path: "analytics", label: "Analytics" },
    { path: "assistant", label: "Assistant" },
    { path: "settings", label: "Settings" },
  ],
  staff: [
    { path: "dashboard", label: "Today" },
    { path: "check-in", label: "Check-in" },
    { path: "members", label: "Members" },
    { path: "fees", label: "Fees" },
    { path: "schedule", label: "Schedule" },
    { path: "messages", label: "Messages" },
  ],
  coach: [{ path: "coach/schedule", label: "My schedule" }],
  member: [
    { path: "me", label: "Membership" },
    { path: "book", label: "Training" },
    { path: "chat", label: "Assistant" },
  ],
};

/** Where this person belongs right now. */
export function homeFor(me: Me): string {
  if (me.needs_mfa) return "/login/code";
  if (me.must_change_password) return "/change-password";
  if (me.is_superadmin) return "/admin";
  return me.role ? `/${me.gym_slug}/${PAGES[me.role][0].path}` : "/login";
}

/** Everyone's own account page, opened from the button at the top right. */
export const ACCOUNT = "account";

/** Whether a role may open this path inside its gym. The API checks again on every request. */
export function mayOpen(role: Role, path: string): boolean {
  return path === ACCOUNT || PAGES[role].some((page) => path === page.path || path.startsWith(`${page.path}/`));
}

export async function signIn(login: string, password: string): Promise<Me> {
  const session = await api<Session>("/auth/sign-in", { body: { login, password }, signedIn: false });
  const { error } = await supabase().auth.setSession(session);
  if (error) throw new Error("Sign-in could not be completed. Try again.");
  return session.me;
}
