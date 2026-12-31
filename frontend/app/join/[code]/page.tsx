"use client";

import { useParams } from "next/navigation";
import { useState } from "react";

import { SmallPage } from "@/components/shell";
import { Check, Field, Form, Loaded, Notice, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { config } from "@/lib/config";
import { addDays, day, planLength, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { SignupPage } from "@/lib/types";

/** Opens WhatsApp with a ready message to the gym, so its replies are free for a day. */
const whatsAppLink = (number: string, words: string) => `https://wa.me/${number}?text=${encodeURIComponent(words)}`;

function SignupForm({ code, page }: { code: string; page: SignupPage }) {
  const [planId, setPlanId] = useState(page.plans[0]?.id);
  const [sent, setSent] = useState<{ name: string; startsOn: string }>();
  const plan = page.plans.find((option) => option.id === planId);
  if (!plan) return <Notice>This gym has not added its plans yet. Please ask at the desk.</Notice>;

  if (sent) {
    const words = `New member signup: ${sent.name}, ${plan.name}, starting ${day(sent.startsOn)}`;
    return (
      <div className="flex flex-col gap-4">
        <Notice tone="good">Your request is saved. Pay {rupees(plan.fee + plan.admission_fee)} in cash at the desk to start.</Notice>
        {page.whatsapp && (
          <>
            <p className="text-sm text-muted">Now send the ready message, so {page.gym} can confirm on WhatsApp.</p>
            <a
              href={whatsAppLink(page.whatsapp, words)}
              className="inline-flex min-h-11 items-center justify-center rounded-md bg-accent px-4 text-sm font-semibold text-on-accent hover:bg-accent-dark"
            >
              Send on WhatsApp
            </a>
          </>
        )}
      </div>
    );
  }

  return (
    <Form
      submit="Send request"
      onSave={async (values) => {
        const body = { ...values, plan_id: plan.id, consent: values.consent === "on" };
        await api(`/public/signup/${code}`, { body, signedIn: false });
        setSent({ name: values.full_name, startsOn: values.starts_on });
      }}
    >
      <Field label="Your name" name="full_name" autoComplete="name" maxLength={100} required />
      <Field label="WhatsApp number" name="phone" type="tel" placeholder="0300 1234567" autoComplete="tel" required />
      <Select label="Plan" value={planId} onChange={(event) => setPlanId(event.target.value)}>
        {page.plans.map((option) => (
          <option key={option.id} value={option.id}>
            {option.name} · {planLength(option)}
          </option>
        ))}
      </Select>
      <Field label="Start date" name="starts_on" type="date" min={today()} max={addDays(today(), 30)} defaultValue={today()} required />
      <Check label={`I agree to receive WhatsApp messages from ${page.gym}`} hint="Receipts and reminders. Reply STOP at any time." name="consent" required />
      <dl className="border-t border-line pt-4 text-sm">
        {plan.admission_fee > 0 && (
          <>
            <div className="flex justify-between">
              <dt className="text-muted">{plan.name}</dt>
              <dd>{rupees(plan.fee)}</dd>
            </div>
            <div className="mt-1 flex justify-between">
              <dt className="text-muted">Admission, paid once</dt>
              <dd>{rupees(plan.admission_fee)}</dd>
            </div>
          </>
        )}
        <div className="mt-2 flex items-baseline justify-between text-base font-semibold">
          <dt>Total</dt>
          <dd data-testid="total" className="font-head text-[1.75rem] leading-tight">{rupees(plan.fee + plan.admission_fee)}</dd>
        </div>
      </dl>
    </Form>
  );
}

export default function JoinPage() {
  const { code } = useParams<{ code: string }>();
  const page = useApi<SignupPage>(`/public/signup/${code}`);
  return (
    <SmallPage
      title={page.data ? `Join ${page.data.gym}` : "Join"}
      note={page.data?.address}
      lead={
        page.data?.has_logo && (
          // eslint-disable-next-line @next/next/no-img-element -- served by our API, not by Next.js
          <img src={`${config.apiUrl}/public/logos/${page.data.slug}`} alt="" className="mb-3 h-20 object-contain" />
        )
      }
      gym
    >
      <Loaded from={page}>{(data) => <SignupForm code={code} page={data} />}</Loaded>
    </SmallPage>
  );
}
