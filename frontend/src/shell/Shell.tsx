import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Menu as MenuIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, Outlet, useLocation } from 'react-router-dom';
import { api } from '@/api/client';
import type { User } from '@/api/types';
import { useSession } from '@/auth/session';
import { Button, Empty, IconButton, Mark } from '@/ui';
import { errorKey } from '@/lib/errors';
import { CloudOff } from 'lucide-react';
import { useLayout } from './layout';
import { Rail } from './Rail';

export function Shell() {
  const { t } = useTranslation();
  const location = useLocation();
  const { token, user, setUser } = useSession();
  const narrow = useLayout((s) => s.narrow);
  const [open, setOpen] = useState(false);

  const me = useQuery({
    queryKey: ['me', token],
    queryFn: async () => (await api<{ user: User }>('/api/auth/me')).user,
    enabled: !!token && !user,
  });
  useEffect(() => {
    if (me.data) setUser(me.data);
  }, [me.data, setUser]);
  useEffect(() => setOpen(false), [location.pathname]);

  if (!token) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  if (!user) {
    // A server that is down is not a reason to sign the person out.
    return me.isError ? (
      <Empty icon={CloudOff} title={t(errorKey(me.error))}>
        <Button kind="main" onClick={() => void me.refetch()}>{t('common.retry')}</Button>
      </Empty>
    ) : null;
  }

  return (
    <div className={`app ${narrow ? 'narrow' : ''}`}>
      <a href="#page" className="btn main skip">{t('nav.skip')}</a>
      <header className="topbar">
        <IconButton icon={MenuIcon} label={t('nav.menu')} aria-expanded={open} onClick={() => setOpen(true)} />
        <Link to="/cases"><Mark />Faysal AI</Link>
      </header>
      {open && <div className="veil" onClick={() => setOpen(false)} />}
      <Rail open={open} onClose={() => setOpen(false)} />
      <main id="page" className="page">
        <Outlet />
      </main>
    </div>
  );
}
