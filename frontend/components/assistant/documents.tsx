"use client";

import { useEffect, useState } from "react";

import { useGymPath } from "@/components/account";
import { ActionButton, Badge, Button, Section, Dialog, Empty, Field, Form, Loaded, Row, Rows, TextArea, type Tone } from "@/components/ui";
import { api } from "@/lib/api";
import { dayTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { GymDocument } from "@/lib/types";

const STATUS: Record<GymDocument["status"], [Tone, string]> = {
  uploaded: ["quiet", "Waiting"],
  processing: ["quiet", "Reading"],
  ready: ["good", "In use"],
  failed: ["bad", "Failed"],
};

function EditDialog({ id, onClose, onDone }: { id?: string; onClose: () => void; onDone: () => void }) {
  const path = `${useGymPath()}/documents`;
  const saved = useApi<GymDocument & { body: string }>(id ? `${path}/${id}` : null);
  const form = (title = "", body = "") => (
    <Form
      submit="Save information"
      onCancel={onClose}
      onSave={async (values) => {
        await api(id ? `${path}/${id}` : path, { method: id ? "PUT" : "POST", body: values });
        onDone();
      }}
    >
      <Field label="Title" name="title" defaultValue={title} minLength={2} maxLength={120} placeholder="Timings" required />
      <TextArea label="Text" name="body" defaultValue={body} rows={10} placeholder="The gym opens at 6 am…" required />
    </Form>
  );
  return (
    <Dialog title={id ? "Edit information" : "Add information"} onClose={onClose}>
      {id ? <Loaded from={saved}>{(data) => form(data.title, data.body)}</Loaded> : form()}
    </Dialog>
  );
}

/** What the owner tells the assistant about the gym. */
export function Documents() {
  const path = `${useGymPath()}/documents`;
  const documents = useApi<GymDocument[]>(path);
  const [open, setOpen] = useState<{ kind: "type" | "upload"; id?: string }>();
  const { data, reload } = documents;
  const waiting = data?.some((item) => item.status === "uploaded" || item.status === "processing");
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(reload, 5000);
    return () => clearTimeout(timer);
  }, [data, waiting, reload]);
  const done = () => {
    setOpen(undefined);
    reload();
  };
  return (
    <Section
      title="What the assistant knows"
      actions={
        <>
          <Button onClick={() => setOpen({ kind: "type" })}>Add text</Button>
          <Button look="secondary" onClick={() => setOpen({ kind: "upload" })}>
            Upload a file
          </Button>
        </>
      }
    >
      <p className="mb-3 max-w-2xl text-sm text-muted">
        Add timings, rules, facilities and policies. Members can see all of it through the assistant. Plans, coaches and dues are already known.
      </p>
      <Loaded from={documents}>
        {(list) =>
          list.length === 0 ? (
            <Empty>Nothing added yet.</Empty>
          ) : (
            <Rows>
              {list.map((item) => {
                const [tone, label] = STATUS[item.status];
                return (
                  <Row
                    wide
                    key={item.id}
                    title={item.title}
                    note={
                      <>
                        Changed {dayTime(item.updated_at)}
                        {item.last_error && <span className="block text-red-700">{item.last_error}</span>}
                      </>
                    }
                    end={<Badge tone={tone}>{label}</Badge>}
                  >
                    <Button look="plain" onClick={() => setOpen({ kind: "type", id: item.id })}>
                      Edit
                    </Button>
                    {item.status === "failed" && (
                      <ActionButton
                        action={async () => {
                          await api(`${path}/${item.id}/retry`, { method: "POST" });
                          reload();
                        }}
                      >
                        Try again
                      </ActionButton>
                    )}
                    <ActionButton
                      look="plain"
                      confirm={{ title: `Delete "${item.title}"?`, text: "The assistant forgets it.", yes: "Delete information", no: "Keep information" }}
                      action={async () => {
                        await api(`${path}/${item.id}`, { method: "DELETE" });
                        reload();
                      }}
                    >
                      Delete
                    </ActionButton>
                  </Row>
                );
              })}
            </Rows>
          )
        }
      </Loaded>
      {open?.kind === "type" && <EditDialog id={open.id} onClose={() => setOpen(undefined)} onDone={done} />}
      {open?.kind === "upload" && (
        <Dialog title="Upload a file" onClose={() => setOpen(undefined)}>
          <Form
            submit="Upload file"
            onCancel={() => setOpen(undefined)}
            onSave={async (_, data) => {
              await api(`${path}/upload`, { form: data });
              done();
            }}
          >
            <Field label="File" hint="PDF, Word (.docx) or text, up to 10 MB. Only its text is kept." name="file" type="file" accept=".pdf,.docx,.txt" required />
          </Form>
        </Dialog>
      )}
    </Section>
  );
}
