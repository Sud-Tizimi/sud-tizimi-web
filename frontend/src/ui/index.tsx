import { useEffect, useRef, useState } from 'react';
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react';
import { Loader2, Search, UploadCloud } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { create } from 'zustand';
import { ApiError } from '@/api/client';
import { errorKey } from '@/lib/errors';

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: 'main' | 'soft' | 'quiet' | 'gold' | 'glass' | 'bad';
  small?: boolean;
  icon?: LucideIcon;
  busy?: boolean;
};

export function Button({ kind = 'soft', small, icon: Icon, busy, disabled, children, className = '', ...rest }: ButtonProps) {
  return (
    <button type="button" className={`btn ${kind} ${small ? 'small' : ''} ${className}`} disabled={disabled || busy} aria-busy={busy} {...rest}>
      {busy ? <Loader2 size={18} className="spin" /> : Icon && <Icon size={18} />}
      {children}
    </button>
  );
}

export function IconButton({ icon: Icon, label, className = '', children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button type="button" className={`icon-btn ${className}`} aria-label={label} title={label} {...rest}>
      <Icon size={20} />
      {children}
    </button>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string | null; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {error ? <small className="err" role="alert">{error}</small> : hint && <small>{hint}</small>}
    </label>
  );
}

export function SearchBox({ className = '', ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="search">
      <Search size={18} />
      <input type="search" className={`input ${className}`} aria-label={rest.placeholder} {...rest} />
    </label>
  );
}

export function Dialog({ open, title, text, onClose, children, actions }: { open: boolean; title: string; text?: ReactNode; onClose: () => void; children?: ReactNode; actions: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const pressedOutside = useRef(false);
  /** The dialog's own margin has the same target as the backdrop, so only the place tells. */
  const outside = (e: { target: EventTarget; clientX: number; clientY: number }) => {
    const r = ref.current!.getBoundingClientRect();
    return e.target === ref.current && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom);
  };
  useEffect(() => {
    const el = ref.current!;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);
  // In the body, so it never inherits colours or stacking from where it was opened.
  return createPortal(
    <dialog ref={ref} aria-label={title} onClose={onClose} onPointerDown={(e) => { pressedOutside.current = outside(e); }} onClick={(e) => pressedOutside.current && outside(e) && onClose()}>
      <h2>{title}</h2>
      {text && <p>{text}</p>}
      {children}
      <footer>{actions}</footer>
    </dialog>,
    document.body,
  );
}

/** Closes a floating panel on Escape or a click outside. */
export function useDismiss(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  const latest = useRef(close);
  latest.current = close;
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => !ref.current?.contains(e.target as Node) && latest.current();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && latest.current();
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);
  return ref;
}

export interface MenuItem {
  label: string;
  icon: LucideIcon;
  onSelect: () => void;
  bad?: boolean;
}

export function Menu({ label, icon, items, className }: { label: string; icon: LucideIcon; items: MenuItem[]; className?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useDismiss(open, () => setOpen(false));
  if (!items.length) return null;
  return (
    <div className="menu" ref={ref}>
      <IconButton icon={icon} label={label} className={className} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} />
      {open && (
        <ul role="menu">
          {items.map(({ label: text, icon: Icon, onSelect, bad }) => (
            <li key={text} role="none">
              <button type="button" role="menuitem" className={bad ? 'bad' : ''} onClick={() => { setOpen(false); onSelect(); }}>
                <Icon size={18} />
                {text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function Tabs<T extends string>({ value, tabs, onChange, label }: { value: T; tabs: Array<{ id: T; label: string; count?: number }>; onChange: (id: T) => void; label: string }) {
  return (
    <div
      className="tabs"
      role="tablist"
      aria-label={label}
      onKeyDown={(e) => {
        const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (!step) return;
        const next = tabs[(tabs.findIndex((t) => t.id === value) + step + tabs.length) % tabs.length];
        onChange(next.id);
        e.currentTarget.querySelector<HTMLElement>(`[data-tab="${next.id}"]`)?.focus();
      }}
    >
      {tabs.map((tab) => (
        <button key={tab.id} type="button" role="tab" data-tab={tab.id} aria-selected={tab.id === value} tabIndex={tab.id === value ? 0 : -1} onClick={() => onChange(tab.id)}>
          {tab.label}
          {tab.count !== undefined && <sup className="num">{tab.count}</sup>}
        </button>
      ))}
    </div>
  );
}

export function Segments<T extends string>({ value, options, onChange, label, disabled }: { value: T; options: Array<{ id: T; label: string }>; onChange: (id: T) => void; label: string; disabled?: boolean }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.id} type="button" aria-pressed={o.id === value} disabled={disabled} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Empty({ icon: Icon, title, text, children }: { icon: LucideIcon; title: string; text?: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <Icon size={36} strokeWidth={1.4} />
      <h2>{title}</h2>
      {text && <p>{text}</p>}
      {children}
    </div>
  );
}

export function Bones({ rows = 4, height = 56 }: { rows?: number; height?: number }) {
  const { t } = useTranslation();
  return (
    <div role="status" aria-label={t('common.loading')} style={{ display: 'grid', gap: 12, paddingBlock: 20 }}>
      {Array.from({ length: rows }, (_, i) => <div key={i} className="bone" style={{ height, animationDelay: `${i * 90}ms` }} />)}
    </div>
  );
}

export function DropZone({ accept, multiple, title, hint, slim, disabled, onFiles }: { accept: string; multiple?: boolean; title: string; hint: string; slim?: boolean; disabled?: boolean; onFiles: (files: File[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const take = (list: FileList | null) => {
    // The list is live: clearing the input empties it, so copy first.
    const files = [...(list ?? [])];
    if (input.current) input.current.value = '';
    if (files.length) onFiles(multiple ? files : files.slice(0, 1));
  };
  return (
    <>
      <button
        type="button"
        className={`drop ${over ? 'over' : ''} ${slim ? 'slim' : ''}`}
        disabled={disabled}
        onClick={() => input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files); }}
      >
        <UploadCloud size={slim ? 26 : 34} strokeWidth={1.5} />
        <b>{title}</b>
        <span>{hint}</span>
      </button>
      <input ref={input} type="file" hidden accept={accept} multiple={multiple} onChange={(e) => take(e.target.files)} />
    </>
  );
}

/** The ring is open while a case is open and closes on approval. */
export function Mark({ closed, size }: { closed?: boolean; size?: number }) {
  return (
    <svg className={`mark ${closed ? 'closed' : ''}`} viewBox="0 0 512 512" width={size} aria-hidden="true">
      <path d="M230 54A202 202 0 0 0 54 256a202 202 0 0 0 176 202M282 54a202 202 0 0 1 176 202 202 202 0 0 1-176 202" />
      <path className="in" d="M230 78A178 178 0 0 0 78 256a178 178 0 0 0 152 178M282 78a178 178 0 0 1 152 178 178 178 0 0 1-152 178" />
      <path className="gap" pathLength={1} d="M228 54.4Q256 50 284 54.4" />
      <path className="f" d="M174 145h178v58H242v52h91v57h-91v73h-68z" />
      <circle cx="256" cy="458" r="18" />
    </svg>
  );
}

// --- Toasts ---------------------------------------------------------------

interface ToastState {
  items: Array<{ id: number; text: string; bad: boolean; about?: string }>;
}
const useToasts = create<ToastState>(() => ({ items: [] }));
let nextId = 0;

/** For results with no place of their own on screen. ``key`` is a translation key, ``about`` a file name. */
export function toast(key: string, bad = false, about?: string) {
  const id = (nextId += 1);
  useToasts.setState((s) => ({ items: [...s.items.slice(-2), { id, text: key, bad, about }] }));
  setTimeout(() => useToasts.setState((s) => ({ items: s.items.filter((i) => i.id !== id) })), bad ? 6000 : 3200);
}

export const toastError = (error: unknown) => toast(errorKey(error), true);

/** A failed analysis is stored and explained on the page; only other failures need a toast. */
export const toastUnlessStored = (error: unknown) => {
  if (!(error instanceof ApiError && error.detail.startsWith('ai_analysis_failed'))) toastError(error);
};

export function Toasts() {
  const { t } = useTranslation();
  const items = useToasts((s) => s.items);
  return (
    <div className="toasts" role="status">
      {items.map((i) => <p key={i.id} className={i.bad ? 'bad' : ''}>{i.about && `${i.about}: `}{t(i.text)}</p>)}
    </div>
  );
}
