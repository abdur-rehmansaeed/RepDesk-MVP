"use client";

import { QRCodeSVG } from "qrcode.react";

import { useGymPath, useMe } from "@/components/account";
import { Button, Loaded, Notice, Page } from "@/components/ui";
import { useApi } from "@/lib/hooks";

function Poster({ title, link, text }: { title: string; link: string; text: string }) {
  const me = useMe();
  return (
    <section className="flex break-inside-avoid flex-col items-center gap-4 rounded-xl border border-line bg-surface px-4 py-8 text-center print:border-0 print:break-after-page">
      <p className="font-head text-xl font-semibold">{me.gym_name}</p>
      <h2 className="text-3xl font-bold">{title}</h2>
      <QRCodeSVG value={link} size={260} marginSize={2} title={title} className="h-auto max-w-full" />
      <p className="max-w-sm text-lg">{text}</p>
      <p className="text-sm break-all text-muted">{link}</p>
    </section>
  );
}

export default function PosterPage() {
  const poster = useApi<{ link: string; whatsapp: string | null }>(`${useGymPath()}/poster`);
  return (
    <Page title="Posters" note="Print these and put them at the entrance and the desk." actions={<Button onClick={() => window.print()}>Print</Button>}>
      <Loaded from={poster}>
        {({ link, whatsapp }) => (
          <>
            {/^https?:\/\/(localhost|127\.)/.test(link) && (
              <div className="no-print">
                <Notice tone="warn">Do not print these yet. The address below works only on this computer. Set WEB_URL to the public address first.</Notice>
              </div>
            )}
            <div className="grid items-start gap-6 md:grid-cols-2 print:block">
              <Poster title="Join today" link={link} text="Scan with your phone camera, choose a plan and pay at the desk." />
              {whatsapp ? (
                <Poster
                  title="Your membership"
                  link={`https://wa.me/${whatsapp}?text=MY%20DETAILS`}
                  text="Scan and send the message to get your expiry date, dues and last receipt on WhatsApp."
                />
              ) : (
                <div className="no-print">
                  <Notice>The second poster, for existing members, appears once WhatsApp is connected.</Notice>
                </div>
              )}
            </div>
          </>
        )}
      </Loaded>
    </Page>
  );
}
