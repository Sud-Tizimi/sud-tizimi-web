import { useEffect } from 'react';
import { FileText, Mic, Scale, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink } from 'react-router-dom';
import { useCases } from '@/api/queries';
import type { Case } from '@/api/types';
import { useMe } from '@/auth/session';
import { isMyTurn } from '@/lib/rules';
import { initials } from '@/lib/text';
import { IconButton, Mark } from '@/ui';
import { Account } from './Account';
import { Notices } from './Notices';

const PAGES = [
  { to: '/cases', key: 'nav.cases', icon: Scale },
  { to: '/hearings', key: 'nav.hearings', icon: Mic },
  { to: '/documents', key: 'nav.documents', icon: FileText },
];

export function Rail({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const me = useMe();
  const { data: cases = [] } = useCases();

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const mine = cases.filter((c) => isMyTurn(c, me));
  const waiting = cases.filter((c) => !isMyTurn(c, me) && c.status !== 'approved');
  const done = cases.filter((c) => c.status === 'approved');

  return (
    <aside className={`rail ${open ? 'open' : ''}`}>
      <div className="rail-top">
        <Link to="/cases" aria-label="Faysal AI"><Mark /><span>Faysal AI</span></Link>
        {open && <IconButton icon={X} label={t('common.close')} onClick={onClose} />}
      </div>
      <nav aria-label={t('nav.menu')}>
        {PAGES.map(({ to, key, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/cases'} title={t(key)}>
            <Icon size={20} />
            <span>{t(key)}</span>
          </NavLink>
        ))}
      </nav>
      <div className="queue">
        <Group title={t('queue.mine')} cases={mine} />
        <Group title={t('queue.waiting')} cases={waiting} />
        <Group title={t('queue.done')} cases={done} />
      </div>
      <div className="rail-foot">
        <Account />
        <Notices />
      </div>
    </aside>
  );
}

function Group({ title, cases }: { title: string; cases: Case[] }) {
  if (!cases.length) return null;
  return (
    <section>
      <h2>{title}</h2>
      <ul>
        {cases.map((c) => (
          <li key={c.id}>
            <NavLink to={`/cases/${c.id}`} className={({ isActive }) => `${c.status} ${isActive ? 'active' : ''}`} title={`${c.citizenName}, ${c.caseNumber}`}>
              <span className="av" aria-hidden="true">{initials(c.citizenName)}</span>
              <span>
                <b className="cut">{c.citizenName}</b>
                <small className="cut">{c.description || c.caseNumber}</small>
              </span>
            </NavLink>
          </li>
        ))}
      </ul>
    </section>
  );
}
