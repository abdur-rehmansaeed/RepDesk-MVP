"use client";

import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { useEffect, useState } from "react";

import { SmallPage } from "@/components/shell";
import { Button, ErrorNote, Field, Form } from "@/components/ui";
import { api } from "@/lib/api";
import { homeFor, type Me } from "@/lib/session";
import { signOut, supabase } from "@/lib/supabase";

type Factor = { id: string; uri?: string; secret?: string };

/** The factor to check, or a new one to scan if none is set up yet. */
async function findFactor(): Promise<Factor> {
  const { mfa } = supabase().auth;
  const { data, error } = await mfa.listFactors();
  if (error) throw error;
  if (data.totp[0]) return { id: data.totp[0].id };
  // Leftovers from a setup that was never finished.
  for (const factor of data.all) await mfa.unenroll({ factorId: factor.id });
  const made = await mfa.enroll({ factorType: "totp", friendlyName: "RepDesk" });
  if (made.error) throw made.error;
  return { id: made.data.id, uri: made.data.totp.uri, secret: made.data.totp.secret };
}

export default function CodePage() {
  const router = useRouter();
  const [factor, setFactor] = useState<Factor>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    async function open() {
      const me = await api<Me>("/auth/me");
      if (!current) return;
      if (!me.needs_mfa) return router.replace(homeFor(me));
      const found = await findFactor();
      if (current) setFactor(found);
    }
    // The short wait stops React's double run in development from creating two factors.
    const timer = setTimeout(() => {
      open().catch(() => current && setFailed(true));
    }, 50);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [router]);

  async function check({ code }: Record<string, string>) {
    const { error } = await supabase().auth.mfa.challengeAndVerify({ factorId: factor!.id, code: code.trim() });
    if (error) throw new Error("That code did not work. Wait for the next one and try again.");
    router.replace("/admin");
  }

  return (
    <SmallPage title="Authenticator code">
      {failed && <ErrorNote>The code page could not be opened. Sign in again.</ErrorNote>}
      {factor?.uri && (
        <div className="mb-5 flex flex-col gap-3 text-sm">
          <p>Scan this with an authenticator app, then enter the 6-digit code it shows.</p>
          <QRCodeSVG value={factor.uri} size={200} className="self-center" title="Authenticator QR code" />
          <p className="text-muted">
            Cannot scan? Enter this key:{" "}
            <span data-testid="mfa-secret" className="font-mono break-all text-ink">
              {factor.secret}
            </span>
          </p>
        </div>
      )}
      <Form submit="Continue" onSave={check} disabled={!factor}>
        <Field label="6-digit code" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9 ]{6,7}" required />
      </Form>
      <Button look="plain" className="mt-3" onClick={signOut}>
        Sign out
      </Button>
    </SmallPage>
  );
}
