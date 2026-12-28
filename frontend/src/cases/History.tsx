import { useTranslation } from 'react-i18next';
import { useActivity } from '@/api/queries';
import { useWhen } from '@/i18n';
import { Bones } from '@/ui';

export function History({ id }: { id: string }) {
  const { t } = useTranslation();
  const when = useWhen();
  const { data: events } = useActivity(id);
  if (!events) return <Bones />;
  return (
    <ol className="history">
      {events.map((e) => (
        <li key={e.id}>
          <time dateTime={e.at}>{when(e.at)}</time>
          <span>
            <b>{t(e.messageKey)}</b>
            <small>{[e.actorName, e.meta?.fileName, e.meta?.reason].filter(Boolean).join(', ')}</small>
          </span>
        </li>
      ))}
    </ol>
  );
}
