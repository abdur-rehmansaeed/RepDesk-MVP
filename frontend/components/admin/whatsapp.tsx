"use client";

import { ActionButton, Badge, Button, Section, Empty, Field, Form, Loaded, Notice, Row, Rows } from "@/components/ui";
import { MESSAGE_NAMES } from "@/components/messages";
import { api } from "@/lib/api";
import { capital, dayTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { GymDetail, WhatsAppSummary } from "@/lib/types";

/** Meta's "TIER_1K" is the number of different people the gym may write to in a day. */
function dailyLimit(tier: string): string {
  if (tier.includes("UNLIMITED")) return "No limit";
  const [, count, thousand] = tier.match(/^TIER_(\d+)(K?)$/) ?? [];
  return count ? `${(Number(count) * (thousand ? 1000 : 1)).toLocaleString("en-PK")} people a day` : tier;
}

const secret = { type: "password", autoComplete: "off", required: true };

function Copy({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-sm text-muted">{label}</p>
      <div className="flex items-center gap-2">
        <code className="min-w-0 flex-1 rounded bg-white px-2 py-1.5 text-sm break-all">{value}</code>
        <Button look="plain" onClick={() => navigator.clipboard.writeText(value)}>
          Copy
        </Button>
      </div>
    </div>
  );
}

export function WhatsApp({ gym }: { gym: GymDetail }) {
  const path = `/admin/gyms/${gym.id}/whatsapp`;
  const summary = useApi<WhatsAppSummary>(path);
  const post = (action: string, body?: unknown) => async () => {
    await api(`${path}/${action}`, { method: "POST", body });
    summary.reload();
  };
  return (
    <Loaded from={summary}>
      {(data) => {
        const connection = data.connection;
        const live = connection && !connection.disconnected_at;
        return (
          <div className="flex flex-col gap-8">
            {data.practice && (
              <Notice tone="warn">Practice mode: nothing is really sent, and any numbers you type are accepted.</Notice>
            )}
            {live ? (
              <Section
                title="Connection"
                actions={
                  connection.status === "connected" ? <Badge tone="good">Connected</Badge> : <Badge tone="bad">Token refused</Badge>
                }
              >
                <Rows>
                  <Row title="Number" note={connection.display_name} end={connection.display_phone} />
                  <Row title="Quality" end={connection.quality_rating ? capital(connection.quality_rating) : "–"} />
                  <Row title="Daily limit" end={connection.messaging_limit ? dailyLimit(connection.messaging_limit) : "–"} />
                  <Row title="Last checked" end={dayTime(connection.last_verified_at)} />
                  <Row title="Token expires" end={connection.token_expires_at ? dayTime(connection.token_expires_at) : "Never"} />
                </Rows>
                <div className="mt-3 flex flex-wrap gap-2">
                  <ActionButton action={post("verify")}>Check now</ActionButton>
                  <ActionButton
                    confirm={{ title: "Disconnect WhatsApp?", text: "Waiting messages are held until you connect again.", yes: "Disconnect WhatsApp", no: "Stay connected" }}
                    action={post("disconnect")}
                  >
                    Disconnect WhatsApp
                  </ActionButton>
                </div>
              </Section>
            ) : (
              connection && (
                <Notice>
                  Disconnected {dayTime(connection.disconnected_at)} by {connection.disconnected_by}.
                </Notice>
              )
            )}
            <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-2">
              <Section title="Step 1: Meta app" actions={data.app_id && <Badge tone="good">Saved</Badge>}>
                <Form submit="Save app" onSave={async (values) => {
                  await api(`${path}/app`, { method: "PUT", body: values });
                  summary.reload();
                }}>
                  <Field label="App ID" name="app_id" inputMode="numeric" defaultValue={data.app_id ?? ""} required />
                  <Field label="App secret" name="app_secret" {...secret} hint="Stored encrypted. It is never shown again." />
                </Form>
              </Section>
              {live ? (
                <>
                  <Section title="Step 2: Connect the number" actions={connection.status === "connected" ? <Badge tone="good">Connected</Badge> : <Badge tone="bad">Token refused</Badge>}>
                    <p className="text-sm text-muted">
                      {connection.display_phone} {connection.display_name && `(${connection.display_name})`}
                    </p>
                  </Section>
                  <Section
                    title="Step 3: Webhook"
                    actions={
                      connection.first_webhook_at ? <Badge tone="good">Working</Badge> : <Badge tone="warn">Waiting for the first call</Badge>
                    }
                  >
                    <div className="flex flex-col gap-3">
                      <p className="text-sm text-muted">Enter these in the Meta app under WhatsApp, Configuration, and subscribe to “messages”.</p>
                      <Copy label="Callback URL" value={data.webhook_url!} />
                      <Copy label="Verify token" value={data.verify_token!} />
                    </div>
                  </Section>
                  <Section title="Step 4: Test message" actions={data.test_status && <Badge tone="info">{capital(data.test_status)}</Badge>}>
                    <Form submit="Send test" onSave={(values) => post("test", values)()}>
                      <Field label="Send to" name="phone" type="tel" placeholder="0300 1234567" required />
                    </Form>
                    {data.test_status && (
                      <Button look="plain" onClick={summary.reload}>
                        Refresh status
                      </Button>
                    )}
                  </Section>
                  <Section title="New access token">
                    <Form submit="Replace token" onSave={(values) => post("token", values)()}>
                      <Field label="Access token" name="access_token" {...secret} />
                    </Form>
                  </Section>
                </>
              ) : (
                data.app_id && (
                  <Section title="Step 2: Connect the number">
                    <Form submit="Connect" onSave={({ pin, ...values }) => post("connect", pin ? { ...values, pin } : values)()}>
                      <Field label="WhatsApp Business Account ID" name="waba_id" inputMode="numeric" required />
                      <Field label="Phone Number ID" name="phone_number_id" inputMode="numeric" required />
                      <Field label="Access token" name="access_token" {...secret} hint="A permanent System User token." />
                      <Field label="6-digit PIN" name="pin" inputMode="numeric" pattern="[0-9]{6}" hint="Only if the number is not registered yet." />
                    </Form>
                  </Section>
                )
              )}
            </div>
            <Section title="Message templates">
              {data.templates.length === 0 ? (
                <Empty>They are created when you connect.</Empty>
              ) : (
                <Rows>
                  {data.templates.map((template) => (
                    <Row
                      key={template.purpose}
                      title={MESSAGE_NAMES[template.purpose]}
                      note={template.rejection_reason ?? template.body}
                      end={<Badge tone={template.status === "approved" ? "good" : template.status === "pending" ? "warn" : "bad"}>{capital(template.status)}</Badge>}
                    />
                  ))}
                </Rows>
              )}
            </Section>
          </div>
        );
      }}
    </Loaded>
  );
}
