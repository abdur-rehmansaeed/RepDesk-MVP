"use client";

import { useRouter } from "next/navigation";

import { Account, useMe } from "@/components/account";
import { SmallPage } from "@/components/shell";
import { Button, Field, Form } from "@/components/ui";
import { api } from "@/lib/api";
import { homeFor } from "@/lib/session";
import { signOut } from "@/lib/supabase";

function ChangePassword() {
  const me = useMe();
  const router = useRouter();
  const home = homeFor({ ...me, must_change_password: false });

  async function save(values: Record<string, string>) {
    if (values.new_password !== values.repeat) throw new Error("The two new passwords are different.");
    await api("/auth/change-password", {
      body: { current_password: values.current_password, new_password: values.new_password },
    });
    router.replace(home);
  }

  return (
    <SmallPage
      title={me.must_change_password ? "Choose your own password" : "Change password"}
      note={me.must_change_password && "You signed in with a temporary password. Set your own to continue."}
    >
      <Form submit="Save password" onSave={save}>
        <Field
          label={me.must_change_password ? "Temporary password" : "Current password"}
          name="current_password"
          type="password"
          autoComplete="current-password"
          required
        />
        <Field
          label="New password"
          name="new_password"
          type="password"
          autoComplete="new-password"
          minLength={8}
          hint="At least 8 characters, with a letter and a number."
          required
        />
        <Field label="New password again" name="repeat" type="password" autoComplete="new-password" required />
      </Form>
      <Button look="plain" className="mt-3" onClick={me.must_change_password ? signOut : () => router.replace(home)}>
        {me.must_change_password ? "Sign out" : "Back"}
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
