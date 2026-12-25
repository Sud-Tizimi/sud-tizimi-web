import { useState } from 'react';
import { BookOpen, ExternalLink } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useArticle } from '@/api/queries';
import type { LegalSource } from '@/api/types';
import { useWhen } from '@/i18n';
import { errorKey } from '@/lib/errors';
import { Bones, Button, Dialog } from '@/ui';

/** Articles the case turns on: why each is here, its words, and the whole text on demand. */
export function Laws({ sources }: { sources: LegalSource[] }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<LegalSource | null>(null);
  return (
    <>
      <ul className="laws">
        {sources.map((s) => (
          <li key={s.law + s.article}>
            <b>{s.article}. {s.title}</b>
            <small>{s.law}</small>
            {s.reason && <p className="why">{s.reason}</p>}
            <blockquote>{s.excerpt}</blockquote>
            {s.sourceId && <Button kind="quiet" small icon={BookOpen} onClick={() => setOpen(s)}>{t('law.read')}</Button>}
          </li>
        ))}
      </ul>
      <FullArticle source={open} onClose={() => setOpen(null)} />
    </>
  );
}

export function FullArticle({ source, onClose }: { source: LegalSource | null; onClose: () => void }) {
  const { t } = useTranslation();
  const when = useWhen();
  const { data, error } = useArticle(source?.sourceId, !!source);
  // The part quoted in the conclusion, to find it again in a long article.
  const quoted = new Set(source?.excerpt.split('\n'));
  return (
    <Dialog
      open={!!source}
      title={source ? `${source.article}. ${source.title}` : ''}
      text={data && [data.law, data.chapter].filter(Boolean).join(', ')}
      onClose={onClose}
      actions={
        <>
          <a className="btn quiet" href={source?.sourceUrl ?? undefined} target="_blank" rel="noreferrer"><ExternalLink size={18} />{t('ai.openLaw')}</a>
          <Button kind="main" onClick={onClose}>{t('common.close')}</Button>
        </>
      }
    >
      <div className="article" tabIndex={0}>
        {error ? <p>{t(errorKey(error))}</p> : !data ? <Bones /> : data.text.split('\n').map((line, i) => <p key={i}>{quoted.has(line) ? <mark>{line}</mark> : line}</p>)}
      </div>
      {data && (
        <p className="fine">
          {t('law.edition', { date: when(data.edition, false) })}
          {data.amended && ` ${t('law.amended', { date: when(data.amended, false) })}`}
        </p>
      )}
    </Dialog>
  );
}
