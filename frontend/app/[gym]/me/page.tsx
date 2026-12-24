"use client";

import { useGymPath, useMe } from "@/components/account";
import { History } from "@/components/members/history";
import { Summary } from "@/components/members/summary";
import { Loaded, Page } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { MemberProfile } from "@/lib/types";

export default function MyMembershipPage() {
  const me = useMe();
  const member = useApi<MemberProfile>(`${useGymPath()}/me`);
  return (
    <Loaded from={member}>
      {(data) => (
        <Page title={data.full_name} note="To renew or pay, visit the gym desk.">
          <Summary member={data} />
          <History member={data} receiptHref={(payment) => `/${me.gym_slug}/me/receipts/${payment.id}`} />
        </Page>
      )}
    </Loaded>
  );
}
