"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { LeavingNotice, LeftDialog } from "@/components/schedule/left";
import { ActionButton, Badge, Button, Section, Check, Dialog, Field, Form, Loaded, Row, Rows, Select, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { dayTime, phone, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Coach, NewLogin, Person, Trained } from "@/lib/types";

const ROLES = { owner: "Owner", staff: "Desk staff", coach: "Coach" };
const TYPES = { general: "General trainer", personal: "Personal trainer", both: "General and personal trainer" };

function CoachFields({ coach }: { coach?: Coach }) {
  return (
    <>
      <Select label="Works as" name="coach_type" defaultValue={coach?.coach_type ?? "general"}>
        {Object.entries(TYPES).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </Select>
      <div className="grid grid-cols-2 items-end gap-3">
        <Field label="Monthly training fee (Rs)" name="monthly_pt_fee" type="number" min={0} defaultValue={coach?.monthly_pt_fee ?? 0} required />
        <Field label="Session length (minutes)" name="session_minutes" type="number" min={15} max={240} step={5} defaultValue={coach?.session_minutes ?? 60} required />
      </div>
    </>
  );
}

const coachBody = (values: Record<string, string>, name: string) => ({
  display_name: name,
  coach_type: values.coach_type,
  monthly_pt_fee: Number(values.monthly_pt_fee),
  session_minutes: Number(values.session_minutes),
});

/** Working coaches stay bookable without a login, so the owner chooses. */
function TurnOffDialog({ person, onClose, onDone }: { person: Person; onClose: () => void; onDone: (left?: string) => void }) {
  const gym = useGymPath();
  return (
    <Dialog title={`Turn off ${person.full_name}'s access?`} onClose={onClose}>
      <Form
        submit="Turn off access"
        cancel="Keep access"
        onCancel={onClose}
        onSave={async (values) => {
          const stop = values.stop === "on";
          await api(`${gym}/staff/${person.user_id}`, { method: "PUT", body: { is_active: false, stop_coaching: stop } });
          onDone(stop ? person.coach_id! : undefined);
        }}
      >
        <p>They can no longer sign in. It stops now.</p>
        {person.is_coaching && (
          <>
            <Check label="Also stop “Working now”, so nobody can book them" name="stop" defaultChecked />
            <p className="text-sm text-muted">Without this, members can still request and book this coach.</p>
            <LeavingNotice coachId={person.coach_id!} />
          </>
        )}
      </Form>
    </Dialog>
  );
}

function EditCoachDialog({ coach, onClose, onDone }: { coach: Coach; onClose: () => void; onDone: (left?: string) => void }) {
  const gym = useGymPath();
  const [working, setWorking] = useState(coach.is_active);
  return (
    <Dialog title="Edit coach" onClose={onClose}>
      <Form
        submit="Save coach"
        onCancel={onClose}
        onSave={async (values) => {
          await api(`${gym}/coaches/${coach.id}`, { method: "PUT", body: { ...coachBody(values, values.display_name), is_active: working } });
          onDone(coach.is_active && !working ? coach.id : undefined);
        }}
      >
        <Field label="Name members see" name="display_name" defaultValue={coach.display_name} required />
        <CoachFields coach={coach} />
        <Check label="Working now" checked={working} onChange={(event) => setWorking(event.target.checked)} />
        {coach.is_active && !working && <LeavingNotice coachId={coach.id} />}
      </Form>
    </Dialog>
  );
}

type Open = "new" | { left: string } | { off: Person } | { login: NewLogin; name: string } | { coach: Coach } | { person: Person };

export function Team() {
  const gym = useGymPath();
  const people = useApi<Person[]>(`${gym}/staff`);
  const coaches = useApi<Coach[]>(`${gym}/coaches`);
  const [open, setOpen] = useState<Open>();
  const [role, setRole] = useState("staff");
  const close = () => setOpen(undefined);
  /** With a coach who just stopped working: offer to move their members, if there are any. */
  const done = async (left?: string) => {
    close();
    if (left && (await api<Trained[]>(`${gym}/coaches/left?coach_id=${left}`)).length) setOpen({ left });
    people.reload();
    coaches.reload();
  };

  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Section title="Staff and logins" actions={<Button onClick={() => setOpen("new")}>Add person</Button>}>
        <Loaded from={people}>
          {(list) => (
            <Rows>
              {list.map((person) => (
                <Row
                  key={person.user_id}
                  title={person.full_name}
                  note={
                    <>
                      <span className="break-all">{person.email}</span>
                      {person.contact_phone && ` · ${phone(person.contact_phone)}`}
                      <br />
                      {person.last_sign_in_at ? `Last sign-in ${dayTime(person.last_sign_in_at)}` : "Has not signed in yet"}
                    </>
                  }
                  end={<Badge tone={person.is_active ? "info" : "warn"}>{person.is_active ? ROLES[person.role] : "Access turned off"}</Badge>}
                >
                  {person.role !== "owner" && (
                    <>
                      {person.is_active && (
                        <ActionButton
                          look="plain"
                          confirm={{ title: `Reset ${person.full_name}'s password?`, text: "They get a new temporary password. Their current one stops working.", yes: "Reset password", no: "Keep current password" }}
                          action={async () =>
                            setOpen({
                              name: person.full_name,
                              login: await api<NewLogin>(`${gym}/staff/${person.user_id}/reset-password`, { method: "POST" }),
                            })
                          }
                        >
                          Reset password
                        </ActionButton>
                      )}
                      {person.is_active ? (
                        <Button look="plain" onClick={() => setOpen({ off: person })}>
                          Turn off access
                        </Button>
                      ) : (
                        <ActionButton
                          look="plain"
                          action={async () => {
                            await api(`${gym}/staff/${person.user_id}`, { method: "PUT", body: { is_active: true } });
                            people.reload();
                          }}
                        >
                          Turn on access
                        </ActionButton>
                      )}
                    </>
                  )}
                  {!person.coach_id && (
                    <Button look="plain" onClick={() => setOpen({ person })}>
                      Make a coach
                    </Button>
                  )}
                </Row>
              ))}
            </Rows>
          )}
        </Loaded>
      </Section>

      <Section title="Coaches">
        <Loaded from={coaches}>
          {(list) => (
            <Rows>
              {list.map((coach) => (
                <Row
                  key={coach.id}
                  title={coach.display_name}
                  note={`${TYPES[coach.coach_type]} · ${coach.session_minutes} minutes`}
                  end={coach.is_active ? <span className="font-semibold">{rupees(coach.monthly_pt_fee)}</span> : <Badge>Not working</Badge>}
                >
                  <Button look="plain" onClick={() => setOpen({ coach })}>
                    Edit
                  </Button>
                </Row>
              ))}
            </Rows>
          )}
        </Loaded>
      </Section>

      {open === "new" && (
        <Dialog title="Add person" onClose={close}>
          <Form
            submit="Add person"
            onCancel={close}
            onSave={async (values) => {
              const body = {
                full_name: values.full_name,
                email: values.email,
                role,
                coach: role === "coach" ? coachBody(values, values.full_name) : null,
              };
              const login = await api<NewLogin>(`${gym}/staff`, { body });
              done();
              setOpen({ login, name: values.full_name });
            }}
          >
            <Field label="Full name" name="full_name" required />
            <Field label="Email" name="email" type="email" hint="They sign in with this." required />
            <Select label="Role" value={role} onChange={(event) => setRole(event.target.value)}>
              <option value="staff">Desk staff</option>
              <option value="coach">Coach</option>
            </Select>
            {role === "coach" && <CoachFields />}
          </Form>
        </Dialog>
      )}
      {typeof open === "object" && "login" in open && (
        <Dialog title="Temporary password" onClose={close}>
          <TempPassword name={open.name} login={open.login.login} password={open.login.temp_password} />
        </Dialog>
      )}
      {typeof open === "object" && "person" in open && (
        <Dialog title={`Make ${open.person.full_name} a coach`} onClose={close}>
          <Form
            submit="Save coach"
            onCancel={close}
            onSave={async (values) => {
              await api(`${gym}/coaches`, { body: { ...coachBody(values, open.person.full_name), user_id: open.person.user_id } });
              done();
            }}
          >
            <CoachFields />
          </Form>
        </Dialog>
      )}
      {typeof open === "object" && "off" in open && <TurnOffDialog person={open.off} onClose={close} onDone={done} />}
      {typeof open === "object" && "left" in open && <LeftDialog coachId={open.left} onClose={close} />}
      {typeof open === "object" && "coach" in open && (
        <EditCoachDialog coach={open.coach} onClose={close} onDone={done} />
      )}
    </div>
  );
}
