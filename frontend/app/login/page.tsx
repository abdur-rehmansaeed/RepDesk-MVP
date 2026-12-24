"use client";

import { useRouter } from "next/navigation";

import { SmallPage } from "@/components/shell";
import { Field, Form } from "@/components/ui";
import { homeFor, signIn } from "@/lib/session";

export default function LoginPage() {
  const router = useRouter();
  return (
    <SmallPage title="Sign in" note="Members use their phone number. Everyone else uses their email.">
      <Form
        submit="Sign in"
        onSave={async ({ login, password }) => router.replace(homeFor(await signIn(login, password)))}
      >
        <Field label="Phone number or email" name="login" autoComplete="username" autoCapitalize="none" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
      </Form>
      <p className="mt-5 text-sm text-muted">
        Forgot your password? Members can ask the gym desk, and staff can ask the gym owner, for a temporary one.
      </p>
    </SmallPage>
  );
}
