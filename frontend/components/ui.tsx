"use client";

import Link from "next/link";
import {
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type Ref,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import { useAction } from "@/lib/hooks";

const LOOKS = {
  primary: "bg-accent px-4 text-white hover:bg-accent-dark",
  secondary: "border border-field bg-white px-4 text-ink hover:border-ink",
  // The space around the words is taken back, so they line up with the text above.
  plain: "-mx-2 px-2 text-ink underline decoration-field underline-offset-4 hover:decoration-ink",
};
type Look = keyof typeof LOOKS;

const buttonClass = (look: Look, extra = "") =>
  `inline-flex min-h-11 items-center justify-center gap-2 rounded-md text-sm font-semibold
   whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-55
   ${LOOKS[look]} ${extra}`;

export function Button({
  look = "primary",
  busy,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { look?: Look; busy?: boolean; ref?: Ref<HTMLButtonElement> }) {
  return (
    <button type="button" {...rest} disabled={busy || rest.disabled} className={buttonClass(look, className)}>
      {busy ? "Please wait…" : children}
    </button>
  );
}

export function ButtonLink({ href, look = "primary", children }: { href: string; look?: Look; children: ReactNode }) {
  return (
    <Link href={href} className={buttonClass(look)}>
      {children}
    </Link>
  );
}

export type Question = { title: string; text: ReactNode; yes: string; no: string };

/** Asks before something happens. The action closes it, so a failed one leaves its error on the screen. */
export function ConfirmDialog({ title, text, yes, no, action, onClose }: Question & { action: () => Promise<unknown>; onClose: () => void }) {
  const { busy, error, run } = useAction();
  return (
    <Dialog title={title} onClose={onClose}>
      <p>{text}</p>
      {error && (
        <div className="mt-4">
          <ErrorNote>{error.message}</ErrorNote>
        </div>
      )}
      <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2">
        <Button busy={busy} onClick={() => run(action)}>
          {yes}
        </Button>
        <Button look="plain" onClick={onClose}>
          {no}
        </Button>
      </div>
    </Dialog>
  );
}

/** A button that runs one request and shows its error below. With a question, it asks first. */
export function ActionButton({
  action,
  confirm,
  look = "secondary",
  className,
  children,
}: {
  action: () => Promise<unknown>;
  confirm?: Question;
  look?: Look;
  className?: string;
  children: ReactNode;
}) {
  const { busy, error, run } = useAction();
  const [asking, setAsking] = useState(false);
  const close = () => setAsking(false);
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <Button look={look} className={className} busy={busy} onClick={() => (confirm ? setAsking(true) : run(action))}>
        {children}
      </Button>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      {confirm && asking && (
        <ConfirmDialog
          {...confirm}
          onClose={close}
          action={async () => {
            await action();
            close();
          }}
        />
      )}
    </span>
  );
}

const inputClass =
  "min-h-11 w-full rounded-md border border-field bg-white px-3 text-base disabled:bg-page disabled:text-muted";

function Labelled({ id, label, hint, children }: { id: string; label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && <p className="text-sm text-muted">{hint}</p>}
    </div>
  );
}

type Extra = { label: string; hint?: ReactNode };

export function Field({ label, hint, className = "", ...rest }: InputHTMLAttributes<HTMLInputElement> & Extra) {
  const id = useId();
  return (
    <Labelled id={id} label={label} hint={hint}>
      <input id={id} {...rest} className={`${inputClass} ${className}`} />
    </Labelled>
  );
}

export function Select({ label, hint, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & Extra) {
  const id = useId();
  return (
    <Labelled id={id} label={label} hint={hint}>
      <select id={id} {...rest} className={inputClass}>
        {children}
      </select>
    </Labelled>
  );
}

export function TextArea({ label, hint, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement> & Extra) {
  const id = useId();
  return (
    <Labelled id={id} label={label} hint={hint}>
      <textarea id={id} rows={4} {...rest} className={`${inputClass} py-2`} />
    </Labelled>
  );
}

export function Check({ label, hint, ...rest }: InputHTMLAttributes<HTMLInputElement> & Extra) {
  return (
    <label className="flex min-h-11 items-start gap-3 py-2 text-sm">
      <input type="checkbox" {...rest} className="mt-0.5 size-5 shrink-0 accent-ink" />
      <span>
        <span className="font-medium">{label}</span>
        {hint && <span className="block text-muted">{hint}</span>}
      </span>
    </label>
  );
}

/** Collects its fields by name, runs one save at a time and shows the error above the button. */
export function Form({
  onSave,
  submit,
  children,
  onCancel,
  cancel = "Cancel",
  disabled,
}: {
  onSave: (values: Record<string, string>, form: FormData) => Promise<unknown>;
  submit: string;
  children: ReactNode;
  onCancel?: () => void;
  cancel?: string;
  disabled?: boolean;
}) {
  const { busy, error, run } = useAction();
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const values: Record<string, string> = {};
        form.forEach((value, key) => {
          if (typeof value === "string") values[key] = value;
        });
        run(() => onSave(values, form));
      }}
    >
      {children}
      {error && <ErrorNote>{error.message}</ErrorNote>}
      <div className="mt-1 flex flex-wrap gap-x-6 gap-y-2">
        <Button type="submit" busy={busy} disabled={disabled}>
          {submit}
        </Button>
        {onCancel && (
          <Button look="plain" onClick={onCancel}>
            {cancel}
          </Button>
        )}
      </div>
    </form>
  );
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  const before = useRef<HTMLElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    before.current ??= document.activeElement as HTMLElement;
    dialog.showModal();
    // Taken off the page without closing first, it would not give the keyboard back.
    return () => queueMicrotask(() => !dialog.isConnected && before.current?.focus());
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onClose={onClose}
      className="m-auto max-h-[92dvh] w-[min(34rem,calc(100vw-1.5rem))] overflow-y-auto rounded-lg bg-white p-5 text-left text-base font-normal whitespace-normal text-ink sm:p-6"
    >
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id={id} className="min-w-0 text-lg leading-snug font-semibold text-balance break-words">
          {title}
        </h2>
        <button
          type="button"
          aria-label="Close"
          onClick={() => ref.current?.close()}
          className="-mt-2.5 -mr-2 grid size-11 shrink-0 place-items-center rounded-md text-2xl leading-none text-muted hover:bg-page"
        >
          ×
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Page({ title, note, actions, children }: { title: string; note?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[1.625rem] leading-tight font-semibold break-words">{title}</h1>
          {note && <p className="mt-1 text-sm text-muted">{note}</p>}
        </div>
        {actions && <div className="no-print flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

/** A part of a page. It lies on the page, without a box. */
export function Section({ title, note, actions, sub, children }: { title?: string; note?: ReactNode; actions?: ReactNode; sub?: boolean; children: ReactNode }) {
  const Heading = sub ? "h3" : "h2";
  return (
    <section className="min-w-0">
      {(title || actions) && (
        <div className="mb-2 flex min-h-11 flex-wrap items-center justify-between gap-x-4 gap-y-2">
          {title && (
            <Heading className={`flex flex-wrap items-baseline gap-x-2 font-semibold ${sub ? "text-base" : "text-lg"}`}>
              {title}
              {note && <span className="font-sans text-sm font-normal text-muted">{note}</span>}
            </Heading>
          )}
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

/** Only for something that needs action. Never inside another box. */
export function Box({ children }: { children: ReactNode }) {
  return <div className="rounded-md border border-field bg-white px-4 py-1">{children}</div>;
}

/** Rows that work at phone width: a title and note on the left, a value on the right. */
export function Rows({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-line border-y border-line">{children}</ul>;
}

export function Row({
  title,
  note,
  end,
  href,
  wide,
  children,
}: {
  title: ReactNode;
  note?: ReactNode;
  end?: ReactNode;
  href?: string;
  /** On computers the buttons go beside the text. */
  wide?: boolean;
  children?: ReactNode;
}) {
  const body = (
    <>
      <span className="min-w-0 flex-1">
        <span className="block font-semibold break-words">{title}</span>
        {note && <span className="block text-sm text-muted">{note}</span>}
      </span>
      {end && <span className="shrink-0 text-right tabular-nums">{end}</span>}
    </>
  );
  const look = "flex min-h-11 items-center gap-3 py-3";
  return (
    <li className={wide ? "md:flex md:items-center md:gap-10" : ""}>
      {href ? (
        <Link href={href} className={`${look} -mx-2 rounded-md px-2 hover:bg-ink/5 ${wide ? "md:flex-1" : ""}`}>
          {body}
        </Link>
      ) : (
        <div className={`${look} ${wide ? "md:flex-1" : ""}`}>{body}</div>
      )}
      {children && <div className={`-mt-1.5 flex flex-wrap items-start gap-x-6 gap-y-2 pb-3 ${wide ? "md:mt-0 md:w-64 md:pb-0" : ""}`}>{children}</div>}
    </li>
  );
}

const TONES = {
  good: "bg-emerald-50 text-emerald-800 ring-emerald-300",
  warn: "bg-amber-50 text-amber-900 ring-amber-300",
  bad: "bg-red-50 text-red-800 ring-red-300",
  info: "bg-white text-ink ring-field",
  quiet: "bg-white text-muted ring-line",
};
export type Tone = keyof typeof TONES;

export function Badge({ tone = "quiet", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-block rounded px-1.5 py-0.5 font-sans text-xs font-semibold whitespace-nowrap ring-1 ring-inset ${TONES[tone]}`}>
      {children}
    </span>
  );
}

// A dialog is a box already, so there a note gets a line at its side instead.
const inDialog = "in-[dialog]:rounded-none in-[dialog]:border-l-4 in-[dialog]:bg-transparent in-[dialog]:py-0 in-[dialog]:ring-0";

export function Notice({ tone = "info", children }: { tone?: Tone; children: ReactNode }) {
  return <div className={`rounded-md px-3 py-2.5 text-sm ring-1 ring-inset ${TONES[tone]} ${inDialog}`}>{children}</div>;
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className={`rounded-md px-3 py-2.5 text-sm ring-1 ring-inset ${TONES.bad} ${inDialog}`}>
      {children}
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="border-y border-line py-4 text-sm text-muted">{children}</p>;
}

/** Shows loading and errors, then the data. */
export function Loaded<T>({
  from,
  children,
}: {
  from: { data?: T; error?: Error; reload: () => void };
  children: (data: T) => ReactNode;
}) {
  if (from.data !== undefined) return children(from.data);
  if (from.error) {
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorNote>{from.error.message}</ErrorNote>
        <Button look="secondary" onClick={from.reload}>
          Try again
        </Button>
      </div>
    );
  }
  return (
    <p role="status" className="py-4 text-sm text-muted">
      Loading…
    </p>
  );
}

/** A temporary password. It is shown once, because nobody can look it up later. */
export function TempPassword({ name, login, password }: { name: string; login: string; password: string }) {
  return (
    <div className="flex flex-col gap-3">
      <Notice tone="warn">
        Write this down or show it to {name} now. It is shown only once, and stops working after 72 hours if unused.
      </Notice>
      <dl className="grid gap-3 border-y border-line py-3">
        <div>
          <dt className="text-sm text-muted">Signs in with</dt>
          <dd className="font-medium break-words">{login}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">Temporary password</dt>
          <dd data-testid="temp-password" className="font-mono text-xl font-semibold tracking-wide">
            {password}
          </dd>
        </div>
      </dl>
      <p className="text-sm text-muted">They choose their own password when they first sign in.</p>
    </div>
  );
}

/** Every tab is always in sight: on phones they go on to a second line. */
export function Tabs({ items, value, onChange }: { items: { value: string; label: string }[]; value: string; onChange: (value: string) => void }) {
  return (
    <div className="no-print flex flex-wrap gap-x-5">
      {items.map((item) => (
        <button
          key={item.value}
          type="button"
          aria-pressed={item.value === value}
          onClick={() => onChange(item.value)}
          className={`min-h-11 border-b-2 text-sm font-semibold whitespace-nowrap ${
            item.value === value ? "border-accent text-accent" : "border-transparent text-muted hover:text-ink"
          }`}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
