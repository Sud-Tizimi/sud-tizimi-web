import { useState } from 'react';
import { Bell } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { refreshCase, useCases, useNotices, useReadNotice } from '@/api/queries';
import { useWhen } from '@/i18n';
import { Button, IconButton, useDismiss } from '@/ui';

export function Notices() {
  const { t } = useTranslation();
  const when = useWhen();
  const navigate = useNavigate();
  const { data: notices = [] } = useNotices();
  const { data: cases = [] } = useCases();
  const read = useReadNotice();
  const [open, setOpen] = useState(false);
  const ref = useDismiss(open, () => setOpen(false));
  const unread = notices.filter((n) => !n.read).length;

  return (
    <div ref={ref} style={{ display: 'contents' }}>
      <IconButton icon={Bell} label={t('notices.title')} className="bell" aria-expanded={open} onClick={() => setOpen(!open)}>
        {unread > 0 && <i>{unread}</i>}
      </IconButton>
      {open && (
        <div className="pop notices">
          <header>
            <h2>{t('notices.title')}</h2>
            {unread > 0 && <Button kind="quiet" small style={{ width: 'auto' }} onClick={() => read.mutate('all')}>{t('notices.readAll')}</Button>}
          </header>
          {notices.length === 0 && <p style={{ padding: '4px 12px 16px', color: 'var(--ink-2)' }}>{t('notices.empty')}</p>}
          {notices.map((n) => (
            <button
              key={n.id}
              type="button"
              className={`item ${n.read ? 'read' : ''}`}
              onClick={() => {
                if (!n.read) read.mutate(n.id);
                setOpen(false);
                void refreshCase(n.caseId);
                navigate(`/cases/${n.caseId}`);
              }}
            >
              <b>{t(n.messageKey)}</b>
              <small>{[cases.find((c) => c.id === n.caseId)?.citizenName, when(n.at)].filter(Boolean).join(', ')}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
