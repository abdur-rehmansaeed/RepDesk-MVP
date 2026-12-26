"use client";

import Image from "next/image";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { Button, Section, Field, Form, Loaded, Notice, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { config } from "@/lib/config";
import { useApi } from "@/lib/hooks";
import type { GymSettings, Profile } from "@/lib/types";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function ProfileForm({ profile }: { profile: Profile }) {
  const gym = useGymPath();
  const [hours, setHours] = useState(profile.opening_hours);
  const [saved, setSaved] = useState(false);
  const change = (index: number, part: object) =>
    setHours(hours.map((row, i) => (i === index ? { ...row, ...part } : row)));
  return (
    <Form
      submit="Save profile"
      onSave={async (values) => {
        setSaved(false);
        const body = { ...values, address: values.address || null, phone: values.phone || null, opening_hours: hours };
        await api(`${gym}/profile`, { method: "PUT", body });
        setSaved(true);
      }}
    >
      <Field label="Gym name" name="name" defaultValue={profile.name} required />
      <Field label="Address" name="address" defaultValue={profile.address ?? ""} />
      <Field label="Phone" name="phone" type="tel" defaultValue={profile.phone ?? ""} />
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">Opening hours</legend>
        {hours.map((row, index) => (
          <div key={index} className="grid grid-cols-2 items-end gap-x-3 gap-y-2 border-t border-line py-3 sm:grid-cols-[1fr_8rem_8rem_auto]">
            <Select label="Day" value={row.day} onChange={(event) => change(index, { day: Number(event.target.value) })}>
              {DAYS.map((name, i) => (
                <option key={name} value={i + 1}>
                  {name}
                </option>
              ))}
            </Select>
            <Button look="plain" className="justify-self-start sm:order-last" onClick={() => setHours(hours.filter((_, i) => i !== index))}>
              Remove day
            </Button>
            <Field label="Opens" type="time" value={row.opens.slice(0, 5)} onChange={(event) => change(index, { opens: event.target.value })} required />
            <Field label="Closes" type="time" value={row.closes.slice(0, 5)} onChange={(event) => change(index, { closes: event.target.value })} required />
          </div>
        ))}
        <div>
          <Button
            look="secondary"
            disabled={hours.length >= 14}
            onClick={() => {
              const last = hours.at(-1) ?? { day: 0, opens: "06:00", closes: "22:00" };
              setHours([...hours, { ...last, day: (last.day % 7) + 1 }]);
            }}
          >
            Add a day
          </Button>
        </div>
      </fieldset>
      {saved && <Notice tone="good">Saved.</Notice>}
    </Form>
  );
}

function Logo({ hasLogo }: { hasLogo: boolean }) {
  const gym = useGymPath();
  const me = useMe();
  const [version, setVersion] = useState(hasLogo ? 1 : 0);
  return (
    <div className="flex flex-col gap-4">
      {version > 0 && (
        <Image
          src={`${config.apiUrl}/public/logos/${me.gym_slug}?v=${version}`}
          alt="Gym logo"
          width={96}
          height={96}
          unoptimized
          className="size-24 rounded-md border border-line bg-white object-contain"
        />
      )}
      <Form
        submit="Upload logo"
        onSave={async (_, form) => {
          await api(`${gym}/logo`, { method: "PUT", form });
          setVersion(Date.now());
        }}
      >
        <Field label="Logo" name="file" type="file" accept="image/png,image/jpeg,image/webp" hint="PNG, JPG or WebP, 2 MB at most." className="py-2" required />
      </Form>
    </div>
  );
}

export function GymProfile() {
  const profile = useApi<Profile>(`${useGymPath()}/profile`);
  return (
    <Loaded from={profile}>
      {(data) => (
        <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-[2fr_1fr]">
          <Section title="Gym profile">
            <ProfileForm profile={data} />
          </Section>
          <Section title="Logo">
            <Logo hasLogo={data.has_logo} />
          </Section>
        </div>
      )}
    </Loaded>
  );
}

export function Rules() {
  const gym = useGymPath();
  const settings = useApi<GymSettings>(`${gym}/settings`);
  const [saved, setSaved] = useState(false);
  return (
    <Section title="Rules">
      <Loaded from={settings}>
        {(data) => (
          <div className="max-w-xl">
            <Form
              submit="Save rules"
              onSave={async (values) => {
                setSaved(false);
                const body = {
                  ...values,
                  grace_days: Number(values.grace_days),
                  booking_cutoff_minutes: Math.round(Number(values.cutoff_hours) * 60),
                  block_booking_when_overdue: values.block_booking_when_overdue === "yes",
                };
                await api(`${gym}/settings`, { method: "PUT", body });
                setSaved(true);
              }}
            >
              <Field label="Grace days after expiry" name="grace_days" type="number" min={0} max={60} defaultValue={data.grace_days} required />
              <Select
                label="When someone renews within the grace days"
                name="renewal_rule"
                defaultValue={data.renewal_rule}
                hint="Renewing before expiry always continues from the old expiry date. After the grace days it always starts on the payment date."
              >
                <option value="from_expiry_within_grace">Continue from the old expiry date</option>
                <option value="from_payment_date">Start from the payment date</option>
              </Select>
              <Select label="Personal training fee" name="pt_fee_mode" defaultValue={data.pt_fee_mode}>
                <option value="separate">Always charged separately</option>
                <option value="included">Free on plans that include personal training</option>
              </Select>
              <Field
                label="Members can cancel a session up to (hours before)"
                name="cutoff_hours"
                type="number"
                min={0}
                max={168}
                step={0.5}
                defaultValue={data.booking_cutoff_minutes / 60}
                required
              />
              <Select label="Members with overdue fees" name="block_booking_when_overdue" defaultValue={data.block_booking_when_overdue ? "yes" : "no"}>
                <option value="yes">Cannot book personal training</option>
                <option value="no">Can still book</option>
              </Select>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Send WhatsApp from" name="send_from" type="time" defaultValue={data.send_from.slice(0, 5)} required />
                <Field label="Until" name="send_until" type="time" defaultValue={data.send_until.slice(0, 5)} required />
              </div>
              {saved && <Notice tone="good">Saved.</Notice>}
            </Form>
          </div>
        )}
      </Loaded>
    </Section>
  );
}
