"use client";

import { useState } from "react";

import { ActionButton, Badge, Button, Section, Dialog, Empty, Field, Form, Loaded, Notice, Row, Rows, Select } from "@/components/ui";
import { api, download } from "@/lib/api";
import { dayTime, rupees } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
import type { GymDetail, ImportBatch, ImportDetail, ImportRow } from "@/lib/types";

const STATUS: Record<ImportBatch["status"], string> = {
  uploaded: "Columns not matched yet",
  previewed: "Ready to import",
  imported: "Waiting for the owner to confirm",
  confirmed: "Confirmed by the owner",
  undone: "Undone",
};

export function Import({ gym }: { gym: GymDetail }) {
  const path = `/admin/gyms/${gym.id}/imports`;
  const batches = useApi<ImportBatch[]>(gym.support_until ? path : null);
  const [open, setOpen] = useState<string>();
  if (!gym.support_until) return <Notice>Open support access on the Overview tab first.</Notice>;
  if (open) {
    return (
      <>
        <div>
          <Button
            look="secondary"
            onClick={() => {
              setOpen(undefined);
              batches.reload();
            }}
          >
            Back to imports
          </Button>
        </div>
        <OneImport path={`${path}/${open}`} />
      </>
    );
  }
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Section title="Upload a file">
        <Form
          submit="Upload file"
          onSave={async (_, form) => setOpen((await api<{ id: string }>(path, { form })).id)}
        >
          <Field label="Excel or CSV file" name="file" type="file" accept=".xlsx,.csv" hint="5 MB and 5,000 rows at most. Nothing is imported until you say so." className="py-2" required />
        </Form>
        <div className="mt-6 border-t border-line pt-4">
          <p className="mb-2 text-sm text-muted">No file yet? Type the paper register into our template.</p>
          <ActionButton action={() => download("/admin/import-template", "repdesk-members.xlsx")}>Download template</ActionButton>
        </div>
      </Section>
      <Section title="Imports">
        <Loaded from={batches}>
          {(list) =>
            list.length === 0 ? (
              <Empty>No files uploaded yet.</Empty>
            ) : (
              <Rows>
                {list.map((batch) => (
                  <Row
                    key={batch.id}
                    title={batch.file_name}
                    note={`${dayTime(batch.created_at)} · ${STATUS[batch.status]}`}
                    end={batch.members > 0 && `${batch.members} members`}
                  >
                    <Button look="plain" onClick={() => setOpen(batch.id)}>
                      Open
                    </Button>
                  </Row>
                ))}
              </Rows>
            )
          }
        </Loaded>
      </Section>
    </div>
  );
}

function OneImport({ path }: { path: string }) {
  const loaded = useApi<ImportDetail>(path);
  const [changed, setChanged] = useState<ImportDetail>();
  const batch = changed ?? loaded.data;
  return (
    <Loaded from={{ ...loaded, data: batch }}>
      {(data) => (
        <>
          <h2 className="text-lg font-semibold break-words">{data.file_name}</h2>
          {data.status === "uploaded" || data.status === "previewed" ? (
            <>
              <Match path={path} batch={data} onChange={setChanged} />
              {data.status === "previewed" && <Preview path={path} batch={data} onChange={setChanged} />}
            </>
          ) : (
            <Done path={path} batch={data} onChange={() => { setChanged(undefined); loaded.reload(); }} />
          )}
        </>
      )}
    </Loaded>
  );
}

type Step = { path: string; batch: ImportDetail; onChange: (batch: ImportDetail) => void };

function Match({ path, batch, onChange }: Step) {
  const { mapping } = batch;
  return (
    <Section title="1. Match the columns">
      <Form
        submit="Check the rows"
        onSave={async ({ date_format, ...columns }) =>
          onChange(
            await api<ImportDetail>(`${path}/mapping`, {
              method: "PUT",
              body: { columns, date_format: date_format || null, plans: mapping.plans ?? {} },
            }),
          )
        }
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(batch.fields).map(([field, title]) => (
            <Select key={field} label={title} name={field} defaultValue={mapping.columns[field] ?? ""}>
              <option value="">Not in the file</option>
              {batch.headers.map((header) => (
                <option key={header}>{header}</option>
              ))}
            </Select>
          ))}
          <Select label="Dates like 03/04/2026 mean" name="date_format" defaultValue={mapping.date_format ?? ""}>
            <option value="">Not sure: flag them</option>
            <option value="dmy">3 April (day first)</option>
            <option value="mdy">4 March (month first)</option>
          </Select>
        </div>
        <details className="text-sm">
          <summary className="py-2 flex min-h-11 w-fit cursor-pointer items-center underline decoration-field underline-offset-4">See the first rows of the file</summary>
          <div className="overflow-x-auto">
            <table className="text-left text-sm">
              <thead>
                <tr>
                  {batch.headers.map((header) => (
                    <th key={header} className="border-b border-line p-2 font-medium whitespace-nowrap">
                      {header}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {batch.sample.map((row, index) => (
                  <tr key={index}>
                    {batch.headers.map((header) => (
                      <td key={header} className="border-b border-line p-2 whitespace-nowrap">
                        {row[header]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </Form>
    </Section>
  );
}

function Plans({ path, batch, onChange }: Step) {
  const [adding, setAdding] = useState<string>();
  const { busy, run } = useAction();
  const match = async (name: string, id: string) =>
    onChange(
      await api<ImportDetail>(`${path}/mapping`, {
        method: "PUT",
        body: {
          columns: batch.mapping.columns,
          date_format: batch.mapping.date_format,
          plans: { ...batch.mapping.plans, [name]: id },
        },
      }),
    );
  return (
    <Section title="Plans we do not know">
      <Rows>
        {batch.unmatched_plans.map((name) => (
          <Row key={name} title={name}>
            <select
              aria-label={`${name} is the same as`}
              value=""
              disabled={busy}
              onChange={(event) => run(() => match(name, event.target.value))}
              className="min-h-11 max-w-full rounded-md border border-field bg-surface px-3"
            >
              <option value="">Same as…</option>
              {batch.plans.map((plan) => (
                <option key={plan.id} value={plan.id}>
                  {plan.name}
                </option>
              ))}
            </select>
            <Button look="secondary" onClick={() => setAdding(name)}>
              Create it
            </Button>
          </Row>
        ))}
      </Rows>
      {adding && (
        <Dialog title={`New plan: ${adding}`} onClose={() => setAdding(undefined)}>
          <Form
            submit="Create plan"
            onSave={async (values) => {
              const body = {
                name: adding,
                duration_value: Number(values.duration_value),
                duration_unit: values.duration_unit,
                fee: Number(values.fee),
              };
              const plan = await api<{ id: string }>(`${path}/plans`, { body });
              await match(adding, plan.id);
              setAdding(undefined);
            }}
          >
            <div className="grid grid-cols-2 gap-3">
              <Field label="Length" name="duration_value" type="number" min={1} defaultValue={1} required />
              <Select label="Counted in" name="duration_unit">
                <option value="month">Months</option>
                <option value="day">Days</option>
              </Select>
            </div>
            <Field label="Fee (Rs)" name="fee" type="number" min={0} required />
          </Form>
        </Dialog>
      )}
    </Section>
  );
}

function Preview({ path, batch, onChange }: Step) {
  const [fixing, setFixing] = useState<ImportRow>();
  const valid = batch.counts.valid ?? 0;
  const save = (row: ImportRow, body: unknown) => async () => {
    onChange(await api<ImportDetail>(`${path}/rows/${row.id}`, { method: "PUT", body }));
    setFixing(undefined);
  };
  const left = (batch.counts.error ?? 0) + (batch.counts.duplicate ?? 0);
  return (
    <>
      {batch.unmatched_plans.length > 0 && <Plans path={path} batch={batch} onChange={onChange} />}
      <Section title="2. Check before importing">
        <dl className="mb-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
          {[
            ["Ready to import", valid],
            ["Total dues", rupees(batch.total_dues)],
            ["Need fixing", batch.counts.error ?? 0],
            ["Duplicates", batch.counts.duplicate ?? 0],
          ].map(([label, value]) => (
            <div key={label}>
              <dt className="text-sm text-muted">{label}</dt>
              <dd className="font-head text-xl font-semibold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mb-3 text-sm text-muted">
          Compare the members and total dues with the gym&apos;s own figures. Importing sends no messages.
          {left > 0 && ` ${left} rows below are left out unless you fix them.`}
        </p>
        <ActionButton
          look="primary"
          confirm={{ title: `Import ${valid} members?`, text: "You can undo it until someone changes or pays against them.", yes: `Import ${valid} members`, no: "Do not import" }}
          action={async () => onChange(await api<ImportDetail>(`${path}/run`, { method: "POST" }))}
        >
          Import {valid} members
        </ActionButton>
      </Section>
      {batch.problems.length > 0 && (
        <Section title="Rows left out">
          {batch.problems.length === 200 && <p className="text-sm text-muted">The first 200 are shown.</p>}
          <Rows>
            {batch.problems.map((row) => (
              <Row
                key={row.id}
                title={`Row ${row.row_number}: ${row.raw[batch.mapping.columns.full_name] || "no name"}`}
                note={row.errors.join(". ")}
                end={<Badge tone={row.status === "duplicate" ? "warn" : "bad"}>{row.status === "duplicate" ? "Duplicate" : "Error"}</Badge>}
              >
                <Button look="plain" onClick={() => setFixing(row)}>
                  Fix row
                </Button>
                {row.status === "duplicate" && (
                  <ActionButton look="plain" action={save(row, { action: "keep" })}>
                    Import anyway
                  </ActionButton>
                )}
                <ActionButton look="plain" action={save(row, { action: "skip" })}>
                  Skip row
                </ActionButton>
              </Row>
            ))}
          </Rows>
        </Section>
      )}
      {fixing && (
        <Dialog title={`Fix row ${fixing.row_number}`} onClose={() => setFixing(undefined)}>
          <Form submit="Save row" onSave={(values) => save(fixing, { action: "fix", values })()}>
            {Object.values(batch.mapping.columns).map((header) => (
              <Field key={header} label={header} name={header} defaultValue={fixing.raw[header]} />
            ))}
          </Form>
        </Dialog>
      )}
    </>
  );
}

function Done({ path, batch, onChange }: { path: string; batch: ImportDetail; onChange: () => void }) {
  const leftOut = Object.entries(batch.counts).reduce((sum, [status, count]) => (status === "imported" ? sum : sum + count), 0);
  return (
    <Section title="Summary">
      <Rows>
        <Row title="Status" end={STATUS[batch.status]} />
        <Row title="Members imported" end={batch.members} />
        <Row title="Total dues" end={rupees(batch.total_dues)} />
        <Row title="Rows left out" end={leftOut} />
      </Rows>
      {batch.status !== "undone" && (
        <div className="mt-4">
          <ActionButton
            confirm={{ title: "Undo this import?", text: "Its members are archived and their dues voided. If one of them was changed or has paid since, nothing is undone and you see their names.", yes: "Undo import", no: "Keep import" }}
            action={async () => {
              await api(`${path}/undo`, { method: "POST" });
              onChange();
            }}
          >
            Undo import
          </ActionButton>
        </div>
      )}
      {batch.problems.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="py-2 flex min-h-11 w-fit cursor-pointer items-center underline decoration-field underline-offset-4">Why rows were left out</summary>
          <Rows>
            {batch.problems.map((row) => (
              <Row key={row.id} title={`Row ${row.row_number}`} note={row.errors.join(". ")} />
            ))}
          </Rows>
        </details>
      )}
    </Section>
  );
}
