"use client";

import { useParams, useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";

import { useGymPath, useMe } from "@/components/account";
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
import { ActionButton, Button, Card, Dialog, Loaded, Notice, Page, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { day, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { MemberProfile, NewLogin } from "@/lib/types";

export default function MemberPage() {
  const { id } = useParams<{ id: string }>();
  const gym = useGymPath();
  const me = useMe();
  const router = useRouter();
  const member = useApi<MemberProfile>(`${gym}/members/${id}`);
  const [dialog, setDialog] = useState<ReactNode>();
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
        return (
          <Page
            title={data.full_name}
            actions={
              !archived && (
                <>
                  <Button onClick={() => setDialog(<RenewDialog {...props} />)}>
                    {data.membership_id ? "Renew" : "Start membership"}
                  </Button>
                  {data.balance > 0 && (
                    <Button look="secondary" onClick={() => setDialog(<PaymentDialog {...props} />)}>
                      Take payment
                    </Button>
                  )}
                </>
              )
            }
          >
            <Summary member={data} />
            {data.freezes
              .filter((freeze) => freeze.ends_on >= today())
              .map((freeze) => (
                <Notice key={freeze.id}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>
                      Frozen {day(freeze.starts_on)} to {day(freeze.ends_on)}
                      {freeze.reason && ` · ${freeze.reason}`}
                    </span>
                    <ActionButton action={post(`freezes/${freeze.id}/end`)} confirm="End this freeze now? Unused days are taken off the expiry date.">
                      End freeze
                    </ActionButton>
                  </div>
                </Notice>
              ))}
            {!archived && (
              <div className="flex flex-wrap gap-2">
                <Button look="secondary" onClick={() => setDialog(<EditDialog {...props} />)}>
                  Edit details
                </Button>
                {data.current_membership_id && (
                  <Button look="secondary" onClick={() => setDialog(<FreezeDialog {...props} />)}>
                    Freeze
                  </Button>
                )}
                <Button look="secondary" onClick={() => setDialog(<ChargeDialog {...props} />)}>
                  Add a fee
                </Button>
                {data.can_message && (data.balance > 0 || ["expiring", "grace", "expired"].includes(data.status)) && (
                  <ActionButton
                    confirm={`Send ${data.full_name} a WhatsApp reminder now?`}
                    action={async () => {
                      await post(`members/${id}/remind`)();
                      setDialog(
                        <Dialog title="Reminder" onClose={close}>
                          <p>The reminder is on its way. You can follow it on the Messages page.</p>
                        </Dialog>,
                      );
                    }}
                  >
                    Send reminder
                  </ActionButton>
                )}
                <ActionButton
                  confirm={data.has_login ? `Give ${data.full_name} a new temporary password? Their current one stops working.` : undefined}
                  action={async () => {
                    const login = await api<NewLogin>(`${gym}/members/${id}/login`, { method: "POST" });
                    member.reload();
                    setDialog(
                      <Dialog title="Temporary password" onClose={close}>
                        <TempPassword name={data.full_name} login={login.login} password={login.temp_password} />
                      </Dialog>,
                    );
                  }}
                >
                  {data.has_login ? "Reset password" : "Create login"}
                </ActionButton>
              </div>
            )}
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
                      Discount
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
                        Void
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
                    Void
                  </Button>
                )
              }
            />
            <Card title={archived ? "Archived member" : "Close this record"}>
              <div className="flex flex-wrap gap-2">
                {archived ? (
                  data.phone && <ActionButton action={post(`members/${id}/archive`, { archived: false })}>Bring back</ActionButton>
                ) : (
                  <ActionButton
                    confirm={`Archive ${data.full_name}? They can no longer see their page. You can bring them back.`}
                    action={post(`members/${id}/archive`, { archived: true })}
                  >
                    Archive
                  </ActionButton>
                )}
                {isOwner && data.phone && (
                  <ActionButton
                    look="danger"
                    confirm={`Delete ${data.full_name}'s name, phone and login for good? Payments are kept. This cannot be undone.`}
                    action={post(`members/${id}/erase`)}
                  >
                    Delete personal details
                  </ActionButton>
                )}
              </div>
            </Card>
            {dialog}
          </Page>
        );
      }}
    </Loaded>
  );
}
