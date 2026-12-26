"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Badge, Button, Section, Check, Empty, Form, Loaded, Notice, Page, Row, Rows } from "@/components/ui";
import { api } from "@/lib/api";
import { day, dayTime, phone, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { ImportBatch, ImportReview } from "@/lib/types";

function Review({ path, onDone }: { path: string; onDone: () => void }) {
  const review = useApi<ImportReview>(path);
  return (
    <Loaded from={review}>
      {(data) => (
        <Section title={data.file_name}>
          <p className="mb-3">
            <strong>{data.members}</strong> members, <strong>{rupees(data.total_dues)}</strong> total dues.
          </p>
          {data.status === "imported" && (
            <div className="mb-3 flex flex-col items-start gap-3">
              <Notice>
                Compare these with your own register. After you confirm, reminders can start for these members. If something
                is wrong, do not confirm; contact RepDesk.
              </Notice>
              <Form
                submit="The data is correct"
                onSave={async (values) => {
                  await api(`${path}/confirm`, { body: { members_agreed: values.members_agreed === "on" } });
                  review.reload();
                  onDone();
                }}
              >
                <Check
                  label="These members agreed to WhatsApp messages from my gym"
                  hint="Leave this empty if you have not asked them. You can tick it for each member later."
                  name="members_agreed"
                />
              </Form>
            </div>
          )}
          <Rows>
            {data.rows.map((row, index) => (
              <Row
                key={index}
                title={row.full_name}
                note={`${phone(row.phone)}${row.plan_name ? ` · ${row.plan_name} until ${day(row.expires_on)}` : ""}`}
                end={row.dues > 0 && <span className="font-semibold">{rupees(row.dues)} due</span>}
              />
            ))}
          </Rows>
        </Section>
      )}
    </Loaded>
  );
}

export default function ImportReviewPage() {
  const path = `${useGymPath()}/imports`;
  const batches = useApi<ImportBatch[]>(path);
  const [open, setOpen] = useState<string>();
  return (
    <Page title="Imported members" note="RepDesk brings your existing members in for you. Check them here.">
      <Section>
        <Loaded from={batches}>
          {(list) =>
            list.length === 0 ? (
              <Empty>Nothing has been imported yet.</Empty>
            ) : (
              <Rows>
                {list.map((batch) => (
                  <Row
                    wide
                    key={batch.id}
                    title={batch.file_name}
                    note={dayTime(batch.created_at)}
                    end={
                      batch.status === "imported" ? (
                        <Badge tone="warn">Check and confirm</Badge>
                      ) : (
                        <Badge>{batch.status === "confirmed" ? "Confirmed" : "Undone"}</Badge>
                      )
                    }
                  >
                    {batch.status !== "undone" && (
                      <Button look="plain" onClick={() => setOpen(batch.id)}>
                        Open
                      </Button>
                    )}
                  </Row>
                ))}
              </Rows>
            )
          }
        </Loaded>
      </Section>
      {open && <Review key={open} path={`${path}/${open}`} onDone={batches.reload} />}
    </Page>
  );
}
