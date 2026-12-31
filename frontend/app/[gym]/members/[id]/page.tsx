"use client";

import { useParams, useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { CheckedIn, CheckInButton } from "@/components/check-in";
import {
  ChargeDialog,
  EditDialog,
  FreezeDialog,
  PaymentDialog,
  ReasonDialog,
  RenewDialog,
} from "@/components/members/dialogs";
import { History } from "@/components/members/history";
import { Summary } from "@/components/members/summary";
import { chargeName } from "@/components/members/status";
import { More } from "@/components/more";
import { plural } from "@/components/schedule/changes";
import { ActionButton, Button, ConfirmDialog, Dialog, ErrorNote, Loaded, Notice, Page, type Question, Section, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { day, rupees, today } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
import type { CheckIn, MemberProfile, NewLogin } from "@/lib/types";

export default function MemberPage() {
  const { id } = useParams<{ id: string }>();
  const gym = useGymPath();
  const me = useMe();
  const router = useRouter();
  const member = useApi<MemberProfile>(`${gym}/members/${id}`);
  const [dialog, setDialog] = useState<ReactNode>();
  const login = useAction();
  const [checkedIn, setCheckedIn] = useState<CheckIn>();
  const isOwner = me.role === "owner";

  const close = () => setDialog(undefined);
  const receipt = (paymentId: string) => `/${me.gym_slug}/fees/receipts/${paymentId}`;
  const saved = (paymentId?: string | null) => {
    close();
    if (paymentId) router.push(receipt(paymentId));
    else member.reload();
  };
  const post = (path: string, body?: unknown) => async () => {
    await api(`${gym}/${path}`, { method: "POST", body });
    saved();
  };

  return (
    <Loaded from={member}>
      {(data) => {
        const props = { member: data, onClose: close, onSaved: saved };
        const archived = data.status === "archived";
        const ask = (question: Question, action: () => Promise<unknown>) =>
          setDialog(<ConfirmDialog {...question} action={action} onClose={close} />);
        const remind = async () => {
          await post(`members/${id}/remind`)();
          setDialog(
            <Dialog title="Reminder" onClose={close}>
              <p>The reminder is on its way. You can follow it on the Messages page.</p>
            </Dialog>,
          );
        };
        const makeLogin = async () => {
          const made = await api<NewLogin>(`${gym}/members/${id}/login`, { method: "POST" });
          member.reload();
          setDialog(
            <Dialog title="Temporary password" onClose={close}>
              <TempPassword name={data.full_name} login={made.login} password={made.temp_password} />
            </Dialog>,
          );
        };
        const actions = !archived && (
          <>
            <CheckInButton member={data} onDone={setCheckedIn} />
            <Button look="secondary" onClick={() => setDialog(<RenewDialog {...props} />)}>{data.membership_id ? "Renew" : "Start membership"}</Button>
            {data.balance > 0 && (
              <Button look="secondary" onClick={() => setDialog(<PaymentDialog {...props} />)}>
                Take payment
              </Button>
            )}
            <More
              items={[
                { label: "Edit details", onClick: () => setDialog(<EditDialog {...props} onClose={() => saved()} />) },
                !!data.current_membership_id && { label: "Freeze", onClick: () => setDialog(<FreezeDialog {...props} />) },
                { label: "Add a fee", onClick: () => setDialog(<ChargeDialog {...props} />) },
                data.can_message &&
                  (data.balance > 0 || ["expiring", "grace", "expired"].includes(data.status)) && {
                    label: "Send reminder",
                    onClick: () =>
                      ask({ title: `Send ${data.full_name} a reminder?`, text: "It is sent on WhatsApp now.", yes: "Send reminder", no: "Do not send" }, remind),
                  },
                data.has_login
                  ? {
                      label: "Reset password",
                      onClick: () =>
                        ask(
                          {
                            title: `Reset ${data.full_name}'s password?`,
                            text: "They get a new temporary password. Their current one stops working.",
                            yes: "Reset password",
                            no: "Keep current password",
                          },
                          makeLogin,
                        ),
                    }
                  : { label: "Create login", onClick: () => login.run(makeLogin) },
              ]}
            />
          </>
        );
        return (
          <Page title={data.full_name}>
            <Summary member={data} actions={actions} />
            {checkedIn && <CheckedIn checkIn={checkedIn} onChange={setCheckedIn} />}
            {login.error && <ErrorNote>{login.error.message}</ErrorNote>}
            {data.freezes
              .filter((freeze) => freeze.ends_on >= today())
              .map((freeze) => (
                <Notice key={freeze.id}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>
                      Frozen {day(freeze.starts_on)} to {day(freeze.ends_on)}
                      {freeze.reason && ` · ${freeze.reason}`}
                    </span>
                    <ActionButton
                      action={post(`freezes/${freeze.id}/end`)}
                      confirm={{ title: "End this freeze now?", text: "Unused days are taken off the expiry date.", yes: "End freeze", no: "Keep freeze" }}
                    >
                      End freeze
                    </ActionButton>
                  </div>
                </Notice>
              ))}
            <History
              member={data}
              receiptHref={(payment) => receipt(payment.id)}
              membershipActions={(membership) =>
                isOwner && (
                  <Button
                    look="plain"
                    onClick={() =>
                      setDialog(
                        <ReasonDialog
                          title="Cancel membership"
                          note="Fees nobody has paid towards are voided too. Money already received is not refunded."
                          submit="Cancel membership"
                          cancel="Keep membership"
                          onClose={close}
                          onSave={({ reason }) => post(`memberships/${membership.id}/cancel`, { reason })()}
                        />,
                      )
                    }
                  >
                    Cancel membership
                  </Button>
                )
              }
              chargeActions={(charge) =>
                isOwner && (
                  <>
                    <Button
                      look="plain"
                      onClick={() =>
                        setDialog(
                          <ReasonDialog
                            title="Give a discount"
                            note={`${chargeName(charge)}, ${rupees(charge.amount)}`}
                            submit="Save discount"
                            amount={{ label: "Discount (Rs)", value: charge.discount_amount, max: charge.amount }}
                            onClose={close}
                            onSave={(values) => post(`charges/${charge.id}/discount`, values)()}
                          />,
                        )
                      }
                    >
                      Give a discount
                    </Button>
                    {charge.paid === 0 && (
                      <Button
                        look="plain"
                        onClick={() =>
                          setDialog(
                            <ReasonDialog
                              title="Void this fee"
                              note={`${chargeName(charge)}, ${rupees(charge.amount)}. It stays in the history.`}
                              submit="Void fee"
                              onClose={close}
                              onSave={({ reason }) => post(`charges/${charge.id}/void`, { reason })()}
                            />,
                          )
                        }
                      >
                        Void fee
                      </Button>
                    )}
                  </>
                )
              }
              paymentActions={(payment) =>
                isOwner && (
                  <Button
                    look="plain"
                    onClick={() =>
                      setDialog(
                        <ReasonDialog
                          title={`Void receipt ${payment.receipt_no}`}
                          note={`${rupees(payment.amount)} becomes due again. The receipt stays in the history.`}
                          submit="Void payment"
                          onClose={close}
                          onSave={({ reason }) => post(`payments/${payment.id}/void`, { reason })()}
                        />,
                      )
                    }
                  >
                    Void payment
                  </Button>
                )
              }
            />
            {/* Nothing can be done with a deleted member. */}
            {data.phone && (
              <Section title={archived ? "Archived member" : isOwner ? "Archive or delete" : "Archive"}>
                <div className="flex flex-wrap gap-2">
                  {archived ? (
                    <ActionButton action={post(`members/${id}/archive`, { archived: false })}>Bring back</ActionButton>
                  ) : (
                    <ActionButton
                      confirm={{
                        title: `Archive ${data.full_name}?`,
                        text: (
                          <>
                            They can no longer see their page. You can bring them back.
                            {data.balance > 0 && (
                              <span className="mt-3 block">
                                They still owe <strong>{rupees(data.balance)}</strong>. It leaves &quot;Still owed&quot; and is shown under &quot;Owed by archived members&quot;.
                              </span>
                            )}
                            {data.current_membership_id && data.expires_on && <span className="mt-3 block">Their membership runs until {day(data.expires_on)}.</span>}
                            {data.coming_sessions > 0 && <span className="mt-3 block">{plural(data.coming_sessions, "booked session")} will be cancelled.</span>}
                          </>
                        ),
                        yes: "Archive member",
                        no: "Keep member",
                      }}
                      action={post(`members/${id}/archive`, { archived: true })}
                    >
                      Archive
                    </ActionButton>
                  )}
                  {isOwner && (
                    <ActionButton
                      confirm={{
                        title: `Delete ${data.full_name}'s personal details?`,
                        text: "Their name, phone and login are deleted for good. Payments are kept. This cannot be undone.",
                        yes: "Delete details",
                        no: "Keep details",
                      }}
                      action={post(`members/${id}/erase`)}
                    >
                      Delete personal details
                    </ActionButton>
                  )}
                </div>
              </Section>
            )}
            {dialog}
          </Page>
        );
      }}
    </Loaded>
  );
}
