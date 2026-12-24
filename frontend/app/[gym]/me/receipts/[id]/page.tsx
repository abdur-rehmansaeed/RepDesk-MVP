"use client";

import { useGymPath } from "@/components/account";
import { ReceiptPage } from "@/components/receipt";

export default function Receipt() {
  return <ReceiptPage path={`${useGymPath()}/me/receipts`} />;
}
