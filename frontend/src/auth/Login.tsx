import { useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { api, formOf } from '@/api/client';
import type { LoginResponse } from '@/api/types';
import { errorKey } from '@/lib/errors';
import { Button, Field } from '@/ui';
import { Frame } from './Frame';
import { useSession } from './session';

export const signIn = async (email: string, password: string) => {
  const { accessToken, user } = await api<LoginResponse>('/api/auth/login', {
    method: 'POST',
    body: formOf({ username: email, password }),
  });
  useSession.getState().signIn(accessToken, user);
};

export function Login() {
  const { t } = useTranslation();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const token = useSession((s) => s.token);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const enter = useMutation({ mutationFn: () => signIn(email, password) });

  if (token) return <Navigate to={from ?? '/cases'} replace />;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    enter.mutate();
  };
  return (
    <Frame title={t('login.title')}>
      <form onSubmit={submit}>
        <Field label={t('login.email')}>
          <input className="input" type="email" autoComplete="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label={t('login.password')} error={enter.isError ? t(errorKey(enter.error)) : null}>
          <input className="input" type="password" autoComplete="current-password" required value={password} aria-invalid={enter.isError} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" kind="main" busy={enter.isPending}>{t('login.action')}</Button>
        <p>{t('login.noAccount')} <Link to="/register">{t('register.action')}</Link></p>
      </form>
    </Frame>
  );
}
