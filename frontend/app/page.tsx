"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { api } from "@/lib/api";
import { homeFor, type Me } from "@/lib/session";
import { supabase } from "@/lib/supabase";

/** Sends signed-in people to their own screen and everyone else to sign in. */
export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    supabase()
      .auth.getSession()
      .then(({ data }) => (data.session ? api<Me>("/auth/me").then(homeFor) : "/login"))
      .catch(() => "/login")
      .then((path) => router.replace(path));
  }, [router]);
  return (
    <p role="status" className="p-10 text-center text-sm text-muted">
      Loading…
    </p>
  );
}
