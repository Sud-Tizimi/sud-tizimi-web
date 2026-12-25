import { useState } from 'react';
import { ChevronDown, CircleAlert, Equal } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { LegalSource } from '@/api/types';
import { FullArticle } from './Laws';
import { isSettled } from './reasoning';
import type { ReasonedFact, ReasonedQuestion } from './reasoning';

interface Props {
  questions: ReasonedQuestion[];
  factId: string | null;
  onFact: (id: string) => void;
}

/** What the judge has to settle: who says yes, who says no, what proves it, which law. */
export function Questions({ questions, factId, onFact }: Props) {
  const { t } = useTranslation();
  const [article, setArticle] = useState<LegalSource | null>(null);
  const side = (facts: ReasonedFact[], label: string) =>
    facts.length > 0 && (
      <div className="side">
        <h5>{label}</h5>
        <ul>
          {facts.map((f) => (
            <li key={f.id}>
              <button type="button" aria-current={f.id === factId || undefined} disabled={!f.doc} onClick={() => onFact(f.id)}>
                <small><Who fact={f} /></small>
                {f.asked && <i>{f.asked}</i>}
                <span>{f.text}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    );

  return (
    <>
      <ol className="questions">
        {questions.map((q) => (
          <li key={q.name}>
            <details open={!isSettled(q)}>
            <summary>
              <h4>{q.name}</h4>
              <span className={`tag q-${q.status}`}>{t(`question.${q.status}`)}</span>
              {q.amount && <b className="num">{q.amount}</b>}
              <ChevronDown size={20} />
            </summary>
            <div className="sides">
              {side(q.yes, t('question.yes'))}
              {side(q.no, t('question.no'))}
              {side(q.witnesses, t('voice.witness'))}
            </div>
            {q.missing.map((gap) => <p key={gap} className="missing"><CircleAlert size={17} />{gap}</p>)}
            {q.note && <p className="so"><Equal size={17} />{q.note}</p>}
            {q.sources.length > 0 && (
              <p className="refs">
                {q.sources.map((s) => (
                  <button key={s.law + s.article} type="button" title={`${s.law}. ${s.title}`} onClick={() => setArticle(s)}>{s.article}</button>
                ))}
              </p>
            )}
            </details>
          </li>
        ))}
      </ol>
      <FullArticle source={article} onClose={() => setArticle(null)} />
    </>
  );
}

/** "Javobgar, 01:31" for the hearing, "Daʼvogar, Davo_arizasi.pdf" for a paper. */
function Who({ fact }: { fact: ReasonedFact }) {
  const { t } = useTranslation();
  const who = fact.role && fact.role !== 'document' && fact.role !== 'other' ? t(`voice.${fact.role}`) : fact.speaker;
  return <>{[who, fact.time ?? fact.doc?.fileName].filter(Boolean).join(', ')}</>;
}
