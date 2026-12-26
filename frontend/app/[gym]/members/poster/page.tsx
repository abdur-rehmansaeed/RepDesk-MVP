"use client";

import { QRCodeSVG } from "qrcode.react";

import { useGymPath, useMe } from "@/components/account";
import { Button, Loaded, Notice, Page } from "@/components/ui";
import { useApi } from "@/lib/hooks";

function Poster({ title, link, text }: { title: string; link: string; text: string }) {
  const me = useMe();
  return (
    <section className="flex break-inside-avoid flex-col items-center gap-4 border-y border-line px-2 py-8 text-center print:border-0 print:break-after-page">
      <p className="font-head text-xl font-semibold">{me.gym_name}</p>
      <h2 className="text-3xl font-bold">{title}</h2>
      <QRCodeSVG value={link} size={260} marginSize={2} title={title} className="h-auto max-w-full" />
      <p className="max-w-sm text-lg">{text}</p>
      <p className="text-sm break-all text-muted">{link}</p>
    </section>
  );
}

export default function PosterPage() {
  const poster = useApi<{ code: string; whatsapp: string | null }>(`${useGymPath()}/poster`);
  return (
    <Page title="Posters" note="Print these and put them at the entrance and the desk." actions={<Button onClick={() => window.print()}>Print</Button>}>
      <Loaded from={poster}>
        {({ code, whatsapp }) => (
          <div className="grid items-start gap-x-10 gap-y-8 md:grid-cols-2 print:block">
            <Poster title="Join today" link={`${window.location.origin}/join/${code}`} text="Scan with your phone camera, choose a plan and pay at the desk." />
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
        )}
      </Loaded>
    </Page>
  );
}
