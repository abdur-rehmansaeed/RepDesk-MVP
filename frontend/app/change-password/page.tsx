"use client";

import { useRouter } from "next/navigation";

import { Account, useMe } from "@/components/account";
import { PasswordForm } from "@/components/password";
import { SmallPage } from "@/components/shell";
import { Button } from "@/components/ui";
import { homeFor } from "@/lib/session";
import { signOut } from "@/lib/supabase";

function ChangePassword() {
  const me = useMe();
  const router = useRouter();
  const home = homeFor({ ...me, must_change_password: false });

  return (
    <SmallPage
      title={me.must_change_password ? "Choose your own password" : "Change password"}
      note={me.must_change_password && "You signed in with a temporary password. Set your own to continue."}
    >
      <PasswordForm temporary={me.must_change_password} onSaved={() => router.replace(home)} />
      <Button look="plain" className="mt-3" onClick={me.must_change_password ? signOut : () => router.replace(home)}>
        {me.must_change_password ? "Log out" : "Back"}
      </Button>
    </SmallPage>
  );
}

export default function ChangePasswordPage() {
  return (
    <Account allow={() => true}>
      <ChangePassword />
    </Account>
  );
}
