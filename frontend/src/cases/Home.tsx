import { ArrowRight, FolderOpen, Plus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useCases, usePeople } from '@/api/queries';
import type { CaseStatus } from '@/api/types';
import { useMe } from '@/auth/session';
import { useWhen } from '@/i18n';
import { errorKey } from '@/lib/errors';
import { isMyTurn } from '@/lib/rules';
import { Bones, Button, Empty, SearchBox } from '@/ui';

const STATUSES: CaseStatus[] = ['under_review', 'returned', 'uploaded', 'draft', 'approved'];

export function Home() {
  const { t } = useTranslation();
  const when = useWhen();
  const me = useMe();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { data: cases = [], isPending, isError, error, refetch } = useCases();
  const others = usePeople(me.role === 'judge' ? 'assistants' : 'judges').data ?? [];

  const status = params.get('status') ?? '';
  const search = params.get('q') ?? '';
  const patch = (key: string, value: string) =>
    setParams((p) => { if (value) p.set(key, value); else p.delete(key); return p; }, { replace: true });

  const mine = cases.filter((c) => isMyTurn(c, me));
  const needle = search.trim().toLowerCase();
  const shown = cases.filter(
    (c) => (!status || c.status === status) && `${c.citizenName} ${c.caseNumber} ${c.description}`.toLowerCase().includes(needle),
  );
  const partner = (id: string) => others.find((p) => p.id === id)?.fullName ?? '';
  const isAssistant = me.role === 'assistant';

  return (
    <>
      <header className="band hero">
        <h1>{isPending ? t('common.loading') : mine.length ? t(`home.turn.${me.role}`, { count: mine.length }) : t('home.clear')}</h1>
        <p>{t(mine.length ? `home.hint.${me.role}` : 'home.clearHint')}</p>
        <div className="row">
          {mine[0] && <Button kind="gold" onClick={() => navigate(`/cases/${mine[0].id}`)}>{t('home.openFirst')}<ArrowRight size={18} /></Button>}
          {isAssistant && <Button kind={mine.length ? 'glass' : 'gold'} icon={Plus} onClick={() => navigate('/cases/new')}>{t('home.newCase')}</Button>}
        </div>
      </header>
      <div className="wrap">
        <div className="toolbar">
          <SearchBox className="small" placeholder={t('home.search')} value={search} onChange={(e) => patch('q', e.target.value)} />
          <select className="input small" aria-label={t('home.status')} value={status} onChange={(e) => patch('status', e.target.value)}>
            <option value="">{t('home.allStatuses')}</option>
            {STATUSES.map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
          </select>
        </div>
        {isPending ? <Bones rows={6} /> : isError ? (
          <Empty icon={FolderOpen} title={t(errorKey(error))}><Button onClick={() => void refetch()}>{t('common.retry')}</Button></Empty>
        ) : !shown.length ? (
          <Empty icon={FolderOpen} title={t(cases.length ? 'home.nothingFound' : 'home.noCases')} text={t(cases.length ? 'home.nothingFoundHint' : `home.noCasesHint.${me.role}`)} />
        ) : (
          <ul className="list">
            {shown.map((c) => (
              <li key={c.id}>
                <Link to={`/cases/${c.id}`} className="case-row">
                  <span>
                    <b>{c.citizenName}</b>
                    <small className="cut">{c.description || c.caseNumber}</small>
                  </span>
                  <span className="side">
                    <small className="cut">{partner(isAssistant ? c.assignedJudgeId : c.assistantId)}</small>
                    <small>{t('home.files', { count: c.documentsCount ?? 0 })}</small>
                  </span>
                  <time dateTime={c.updatedAt}>{when(c.updatedAt, false)}</time>
                  <span className={`tag ${c.status}`}>{t(`status.${c.status}`)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
