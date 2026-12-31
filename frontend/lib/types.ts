export type NewLogin = { id: string; login: string; temp_password: string };

export type Gym = {
  id: string;
  name: string;
  slug: string;
  status: "active" | "suspended";
  owner_name: string | null;
  owner_last_sign_in: string | null;
  monthly_fee: number;
  overdue_invoices: number;
  whatsapp_status: string;
  support_until: string | null;
};

export type Invoice = {
  id: string;
  period_month: string;
  amount: number;
  due_on: string;
  received_at: string | null;
  note: string | null;
};

export type GymDetail = Gym & {
  owner_email: string | null;
  due_day: number;
  ai_monthly_tokens: number;
  created_at: string;
  invoices: Invoice[];
};

export type Status = "none" | "upcoming" | "active" | "expiring" | "grace" | "expired" | "frozen" | "archived";

export type MemberRow = {
  id: string;
  full_name: string;
  phone: string | null;
  joined_on: string;
  status: Status;
  plan_name: string | null;
  expires_on: string | null;
  frozen_until: string | null;
  balance: number;
  overdue: number;
};

export type MemberList = { total: number; page_size: number; items: MemberRow[] };

export type Membership = {
  id: string;
  plan_name: string;
  starts_on: string;
  expires_on: string;
  agreed_fee: number;
  cancelled_at: string | null;
  cancel_reason: string | null;
};

export type Freeze = { id: string; membership_id: string; starts_on: string; ends_on: string; reason: string | null };

export type Charge = {
  id: string;
  kind: "membership" | "admission" | "personal_training" | "opening_balance";
  description: string | null;
  amount: number;
  discount_amount: number;
  discount_reason: string | null;
  discounted_at: string | null;
  due_on: string;
  voided_at: string | null;
  void_reason: string | null;
  paid: number;
  owed: number;
};

export type Payment = {
  id: string;
  receipt_no: number;
  amount: number;
  received_at: string;
  voided_at: string | null;
  void_reason: string | null;
  imported: boolean;
};

export type MemberProfile = MemberRow & {
  has_login: boolean;
  can_message: boolean;
  whatsapp_opted_out_at: string | null;
  updated_at: string;
  coming_sessions: number;
  membership_id: string | null;
  current_membership_id: string | null;
  memberships: Membership[];
  freezes: Freeze[];
  charges: Charge[];
  payments: Payment[];
};

export type Plan = {
  id: string;
  name: string;
  duration_value: number;
  duration_unit: "day" | "month";
  fee: number;
  admission_fee: number;
  includes_pt: boolean;
  archived: boolean;
};

export type RenewalOptions = {
  starts_on: string;
  current_plan_id: string | null;
  is_new: boolean;
  owed: number;
  plans: { id: string; name: string; fee: number; admission_fee: number; expires_on: string }[];
};

export type Receipt = Payment & {
  received_by: string | null;
  member_name: string;
  gym_name: string;
  gym_address: string | null;
  gym_phone: string | null;
  balance: number;
  lines: { kind: Charge["kind"]; description: string | null; amount: number }[];
};

export type CashDay = {
  day: string;
  until: string;
  total: number;
  receipts: number;
  by_staff: { staff_name: string; amount: number; receipts: number }[];
  payments: {
    id: string;
    receipt_no: number;
    amount: number;
    received_at: string;
    staff_name: string | null;
    member_id: string;
    member_name: string;
    voided_at: string | null;
  }[];
};

export type Profile = {
  name: string;
  address: string | null;
  phone: string | null;
  opening_hours: { day: number; opens: string; closes: string }[];
  has_logo: boolean;
};

export type GymSettings = {
  grace_days: number;
  renewal_rule: "from_expiry_within_grace" | "from_payment_date";
  booking_cutoff_minutes: number;
  pt_fee_mode: "separate" | "included";
  send_from: string;
  send_until: string;
  block_booking_when_overdue: boolean;
};

export type Person = {
  user_id: string;
  full_name: string;
  email: string | null;
  contact_phone: string | null;
  role: "owner" | "staff" | "coach";
  is_active: boolean;
  must_change_password: boolean;
  last_sign_in_at: string | null;
  is_coaching: boolean;
  coach_id: string | null;
};

export type Coach = {
  id: string;
  user_id: string | null;
  display_name: string;
  coach_type: "general" | "personal" | "both";
  monthly_pt_fee: number;
  session_minutes: number;
  is_active: boolean;
  contact_phone: string | null;
};

export type Activity = {
  id: number;
  action: string;
  actor: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
};

export type ImportBatch = {
  id: string;
  file_name: string;
  status: "uploaded" | "previewed" | "imported" | "confirmed" | "undone";
  created_at: string;
  confirmed_at: string | null;
  members: number;
  total_dues: number;
};

export type ImportRow = { id: string; row_number: number; raw: Record<string, string>; status: string; errors: string[] };

export type ImportDetail = ImportBatch & {
  headers: string[];
  fields: Record<string, string>;
  mapping: { columns: Record<string, string>; date_format?: string | null; plans?: Record<string, string> };
  counts: Record<string, number>;
  unmatched_plans: string[];
  plans: { id: string; name: string }[];
  sample: Record<string, string>[];
  problems: ImportRow[];
};

export type ImportReview = ImportBatch & {
  rows: { full_name: string; phone: string | null; plan_name: string | null; expires_on: string | null; dues: number }[];
};

export type MessageList = {
  connection: "connected" | "error" | "disconnected" | "not_connected";
  practice: boolean;
  free_this_month: number;
  paid_this_month: number;
  failed: number;
  total: number;
  page_size: number;
  items: {
    id: string;
    member_id: string | null;
    member_name: string | null;
    to_phone: string | null;
    purpose: string;
    text: string;
    status: string;
    last_error: string | null;
    created_at: string;
    sent_at: string | null;
    can_retry: boolean;
  }[];
};

export type ReminderRule = {
  id: string;
  trigger: "expiry" | "overdue" | "partial_dues";
  offset_days: number;
  send_time: string;
  is_on: boolean;
};

export type WhatsAppSummary = {
  practice: boolean;
  app_id: string | null;
  connection: {
    status: string;
    display_name: string | null;
    display_phone: string | null;
    quality_rating: string | null;
    messaging_limit: string | null;
    last_verified_at: string | null;
    token_expires_at: string | null;
    first_webhook_at: string | null;
    disconnected_at: string | null;
    disconnected_by: string | null;
  } | null;
  webhook_url: string | null;
  verify_token: string | null;
  test_status: string | null;
  templates: { purpose: string; body: string; status: string; rejection_reason: string | null }[];
};

export type SignupPage = {
  gym: string;
  slug: string;
  has_logo: boolean;
  address: string | null;
  phone: string | null;
  whatsapp: string | null;
  plans: Pick<Plan, "id" | "name" | "fee" | "admission_fee" | "duration_value" | "duration_unit">[];
};

export type SignupRequest = {
  id: string;
  full_name: string;
  phone: string;
  plan_name: string;
  plan_archived: boolean;
  fee: number;
  admission_fee: number;
  quoted_fee: number;
  starts_on: string;
  created_at: string;
  expires_at: string;
  same_phone: { id: string; full_name: string; status: Status }[];
};

export type WorkingHours = { weekday: number; start_time: string; end_time: string };

export type CoachWeek = {
  can_edit: boolean;
  hours: WorkingHours[];
  time_off: { id: string; starts_at: string; ends_at: string; reason: string | null }[];
};

export type Session = {
  id: string;
  coach_id: string;
  coach_name: string;
  member_id: string;
  member_name: string;
  series_id: string | null;
  assignment_id: string | null;
  starts_at: string;
  ends_at: string;
  status: "booked" | "completed" | "cancelled";
  conducted_at: string | null;
  missed_at: string | null;
  cancelled_at: string | null;
  moved_to: string | null;
  replaces: string | null;
  reschedule_until: string | null;
  is_own: boolean; // they are its coach, so they mark it
  replacement: "none" | "owed" | "lost" | null;
  replacement_until: string | null;
  changes: SessionChange[];
};

export type SessionChange = {
  id: string;
  kind: "reschedule" | "cancel" | "coach";
  status: "waiting" | "applied" | "declined" | "withdrawn" | "expired" | "closed";
  old_starts_at: string;
  new_starts_at: string | null;
  old_coach: string;
  new_coach: string | null;
  note: string | null;
  by_name: string;
  by_role: string;
  decided_name: string | null;
  decided_role: string | null;
  decided_at: string | null;
  expires_at: string | null;
  created_at: string;
  can_answer: boolean;
  can_withdraw: boolean;
};

export type CancelPreview = { sessions: number; stay: number; owed: number; last_day: string | null; cutoff_minutes: number };

export type Trained = { coach_id: string; coach_name: string; member_id: string; member_name: string; sessions: number };

export type CoachChange = { moving: number; clashes: { id: string; starts_at: string; problem: string }[]; owed: number };

export type Assignment = {
  id: string;
  coach_name: string;
  member_name: string;
  start_time: string;
  starts_on: string;
};

export type Series = {
  id: string;
  coach_name: string;
  member_name: string;
  weekdays: number[];
  start_time: string;
  starts_on: string;
  ends_on: string;
  first_session: string | null;
};

export type BookingOptions = {
  refusal: string | null;
  last_day: string | null;
  separate_fee: boolean;
  cutoff_minutes: number;
  coaches: {
    id: string;
    display_name: string;
    monthly_pt_fee: number;
    session_minutes: number;
    hours: WorkingHours[];
    approved_from: string | null;
    approved_until: string | null;
  }[];
};

export type BookingCheck = { days: { date: string; problem: string | null }[]; minutes: number };

export type TrainingRequest = {
  id: string;
  member_id: string;
  member_name: string;
  coach_id: string;
  coach_name: string;
  status: "waiting_payment" | "waiting_approval" | "approved" | "rejected" | "withdrawn";
  fee_paid: boolean;
  fee: number | null;
  paid: number | null;
  starts_on: string | null;
  ends_on: string | null;
  reject_reason: string | null;
  requested_at: string | null;
  decided_at: string | null;
};

export type Client = { id: string; full_name: string; phone: string | null; can_book: boolean };

export type DashboardPerson = Pick<
  MemberRow,
  "id" | "full_name" | "phone" | "status" | "plan_name" | "expires_on" | "frozen_until" | "balance"
> & { can_message: boolean };

/** Only the owner gets these. */
export type DayCash = { day: string; amount: number };

export type Dashboard = {
  active: number;
  expiring: number;
  grace: number;
  expired: number;
  owing: number;
  money: { cash_today: number; cash_month: number; outstanding: number; archived_owed: number; cash_days: DayCash[] } | null;
  signups: number;
  sessions_today: number;
  failed_messages: number;
  connection: MessageList["connection"];
  practice: boolean;
  renewals_due: DashboardPerson[];
  overdue: DashboardPerson[];
};

export type Exercise = "strength" | "cardio" | "class" | "personal_training";

export type CheckIn = {
  id: string;
  member_id: string;
  member_name: string;
  checked_in_at: string;
  checked_in_by: string | null;
  exercise_type: Exercise | null;
  /** The status of the membership, if someone pressed "Check in anyway". */
  despite: Status | null;
  undone_at: string | null;
  undone_by: string | null;
};

export type CheckInDay = { day: string; total: number; items: CheckIn[] };

/** The owner's analytics of one gym. "Analytics" below is the superadmin's. */
export type GymAnalytics = {
  start: string;
  until: string;
  check_ins: number;
  recorded_since: string | null;
  hours: HourOfWeek[];
  weekdays: { weekday: number; days: number; days_recorded: number }[];
  bookings: { booked: number; finished: number; missed: number; cancelled: number };
  coaches: { id: string; name: string; is_active: boolean; booked_minutes: number; working_minutes: number }[];
  cash_total: number;
  cash_by: "day" | "week" | "month";
  cash: DayCash[];
  movement: { new: number; renewed: number; lost: number; returned: number };
  plans: { name: string; sold: number; members: number }[];
  exercises: { exercise_type: Exercise | null; check_ins: number }[];
};

export type HourOfWeek = { weekday: number; hour: number; is_open: boolean | null; check_ins: number; sessions: number; coaches: number };

export type Analytics = {
  since: string;
  gyms: {
    gym_id: string;
    name: string;
    status: string;
    members: number;
    active_members: number;
    connection: MessageList["connection"];
    quality_rating: string | null;
    conversations: number;
    sent: number;
    free_replies: number;
    failed: number;
    waiting: number;
    ai_tokens: number;
  }[];
};

export type Chat = {
  thread_id: string | null;
  messages: { role: "user" | "assistant"; content: string; created_at: string }[];
};

export type GymDocument = {
  id: string;
  title: string;
  status: "uploaded" | "processing" | "ready" | "failed";
  last_error: string | null;
  updated_at: string;
};
