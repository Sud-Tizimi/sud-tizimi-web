import { useState } from 'react';
import { LogOut } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useServices } from '@/api/queries';
import { useMe, useSession } from '@/auth/session';
import { LANGS, setLang } from '@/i18n';
import type { Lang } from '@/i18n';
import { initials } from '@/lib/text';
import { Button, Segments, useDismiss } from '@/ui';

export function Account() {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const signOut = useSession((s) => s.signOut);
  const [open, setOpen] = useState(false);
  const ref = useDismiss(open, () => setOpen(false));
  return (
    <div ref={ref} style={{ display: 'contents' }}>
      <button type="button" className="me" aria-expanded={open} title={me.fullName} onClick={() => setOpen(!open)}>
        <span className="av" aria-hidden="true">{initials(me.fullName)}</span>
        <span style={{ minWidth: 0 }}>
          <b className="cut">{me.fullName}</b>
          <small>{t(`role.${me.role}`)}</small>
        </span>
      </button>
      {open && (
        <div className="pop account">
          <div className="group">
            <small className="cut">{me.email}</small>
            {me.court && <span>{me.court}</span>}
          </div>
          <div className="group">
            <Segments value={i18n.language as Lang} options={LANGS} onChange={setLang} label={t('account.language')} />
          </div>
          <Services />
          <Button kind="quiet" icon={LogOut} onClick={() => {
            signOut();
            // A fresh load: the next person starts at their own cases, not on this page.
            window.location.assign('/login');
          }}>{t('account.signOut')}</Button>
        </div>
      )}
    </div>
  );
}

function Services() {
  const { t } = useTranslation();
  const { data } = useServices();
  if (!data) return null;
  return (
    <div className="group">
      {(['database', 'speech', 'ocr'] as const).map((key) => (
        <p key={key} className="service">
          {t(`service.${key}`)}
          <b className={data[key] ? '' : 'off'}>{t(data[key] ? 'service.on' : 'service.off')}</b>
        </p>
      ))}
    </div>
  );
}
