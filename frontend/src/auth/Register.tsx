import { useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, Navigate } from 'react-router-dom';
import { api } from '@/api/client';
import { errorKey } from '@/lib/errors';
import { Button, Field } from '@/ui';
import { Frame } from './Frame';
import { signIn } from './Login';
import { useSession } from './session';

/** Creates an assistant. Judge accounts are not open for sign-up; see ALLOW_JUDGE_REGISTRATION. */
export function Register() {
  const { t } = useTranslation();
  const token = useSession((s) => s.token);
  const [form, setForm] = useState({ fullName: '', email: '', password: '' });
  const create = useMutation({
    mutationFn: async () => {
      await api('/api/auth/register', { method: 'POST', body: { ...form, role: 'assistant' } });
      await signIn(form.email, form.password);
    },
  });

  if (token) return <Navigate to="/cases" replace />;
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate();
  };
  return (
    <Frame title={t('register.title')}>
      <form onSubmit={submit}>
        <Field label={t('register.name')}>
          <input className="input" autoComplete="name" required autoFocus value={form.fullName} onChange={set('fullName')} />
        </Field>
        <Field label={t('login.email')}>
          <input className="input" type="email" autoComplete="email" required value={form.email} onChange={set('email')} />
        </Field>
        <Field label={t('login.password')} hint={t('register.passwordHint')} error={create.isError ? t(errorKey(create.error)) : null}>
          <input className="input" type="password" autoComplete="new-password" required minLength={8} value={form.password} onChange={set('password')} />
        </Field>
        <Button type="submit" kind="main" busy={create.isPending}>{t('register.action')}</Button>
        <p>{t('register.hasAccount')} <Link to="/login">{t('login.action')}</Link></p>
      </form>
    </Frame>
  );
}
