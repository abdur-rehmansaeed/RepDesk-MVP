"use client";

import { Field, Form } from "@/components/ui";
import { api } from "@/lib/api";

/** Changes your own password. The API signs out your other devices. */
export function PasswordForm({ temporary, onSaved }: { temporary?: boolean; onSaved: () => void }) {
  return (
    <Form
      submit="Save password"
      onSave={async (values) => {
        if (values.new_password !== values.repeat) throw new Error("The two new passwords are different.");
        await api("/auth/change-password", {
          body: { current_password: values.current_password, new_password: values.new_password },
        });
        onSaved();
      }}
    >
      <Field label={temporary ? "Temporary password" : "Current password"} name="current_password" type="password" autoComplete="current-password" required />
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
  );
}
