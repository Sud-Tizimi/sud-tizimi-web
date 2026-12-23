import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClientProvider } from '@tanstack/react-query';
import { RouterProvider } from 'react-router-dom';
import { queryClient } from '@/api/queries';
import { useSession } from '@/auth/session';
import { Toasts } from '@/ui';
import { router } from './router';
import i18n from '@/i18n';
import '@/styles/base.css';
import '@/styles/shell.css';
import '@/styles/screens.css';
import '@/styles/case.css';

// One person's cases must never stay on screen for the next one.
useSession.subscribe((now, before) => {
  if (before.token && !now.token) queryClient.clear();
});

// The browser words its field hints in its own language; use the one chosen here.
document.addEventListener(
  'invalid',
  ({ target }) => {
    const field = target as HTMLInputElement;
    const { valueMissing, typeMismatch, tooShort } = field.validity;
    if (valueMissing) field.setCustomValidity(i18n.t('valid.required'));
    else if (typeMismatch) field.setCustomValidity(i18n.t('valid.email'));
    else if (tooShort) field.setCustomValidity(i18n.t('valid.short', { n: field.minLength }));
  },
  true,
);
for (const type of ['input', 'change']) {
  document.addEventListener(type, ({ target }) => (target as Partial<HTMLInputElement>).setCustomValidity?.(''), true);
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toasts />
    </QueryClientProvider>
  </StrictMode>,
);
