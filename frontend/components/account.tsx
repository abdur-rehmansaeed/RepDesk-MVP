"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect } from "react";

import { Button, ButtonLink, Loaded } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { homeFor, type Me } from "@/lib/session";
import { signOut } from "@/lib/supabase";

const MeContext = createContext<Me | null>(null);
const ReloadContext = createContext<() => void>(() => {});

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe needs an Account around it");
  return me;
}

/** Reads the signed-in person again, after they changed their details. */
export const useReloadMe = () => useContext(ReloadContext);

/** The API path of the signed-in person's gym. */
export const useGymPath = () => `/gyms/${useMe().gym_slug}`;

/** Loads who is signed in and shows the page only if they may open it. */
export function Account({ allow, children }: { allow: (me: Me) => boolean; children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const account = useApi<Me>("/auth/me");
  const me = account.data;
  const mustGo = me && (me.needs_mfa || (me.must_change_password && pathname !== "/change-password"));

  useEffect(() => {
    if (me && mustGo) router.replace(homeFor(me));
  }, [me, mustGo, router]);

  if (!me || mustGo) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-start gap-4 p-6">
        <Loaded from={{ ...account, data: undefined }}>{() => null}</Loaded>
        {account.error && (
          <Button look="plain" onClick={signOut}>
            Log out
          </Button>
        )}
      </div>
    );
  }
  if (!allow(me)) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-start gap-4 p-6 pt-16">
        <h1 className="text-xl font-semibold">This page is not for your account</h1>
        <p className="text-muted">You are signed in as {me.full_name}.</p>
        <ButtonLink href={homeFor(me)}>Go to my page</ButtonLink>
      </div>
    );
  }
  return (
    <MeContext value={me}>
      <ReloadContext value={account.reload}>{children}</ReloadContext>
    </MeContext>
  );
}
