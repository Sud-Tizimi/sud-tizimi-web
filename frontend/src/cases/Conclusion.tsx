import { useEffect, useState } from 'react';
import type { CSSProperties } from 'react';
import { CircleAlert, FileText, FolderOpen, Image, RefreshCw, ScanSearch, Waypoints } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { Case, Doc } from '@/api/types';
import { clock } from '@/lib/text';
import { Bones, Button, Empty } from '@/ui';
import { UploadZone } from './Files';
import { Laws } from './Laws';
import { Questions } from './Questions';
import { isSettled } from './reasoning';
import type { Reasoning } from './reasoning';

interface Props {
  item: Case;
  docs?: Doc[];
  loading: boolean;
  failure: string | null;
  /** The newest run failed; the result is from an earlier one. */
  laterFailed: boolean;
  reasoning: Reasoning | null;
  analyzing: boolean;
  reveal: boolean;
  factId: string | null;
  canUpload: boolean;
  onRun: () => void;
  onFact: (id: string) => void;
  onChain: () => void;
}

export function Conclusion({ item, docs, loading, failure, laterFailed, reasoning, analyzing, reveal, factId, canUpload, onRun, onFact, onChain }: Props) {
  const { t } = useTranslation();
  const [uploading, setUploading] = useState(false);
  if (!docs || loading) return <Bones />;
  if (analyzing) return <Reading docs={docs} />;
  // The first stored file must not take the rest of the batch off the screen.
  if (!docs.length || uploading) {
    return canUpload ? (
      <div className="start">
        <h2>{t('ai.noDocs')}</h2>
        <p>{t('ai.noDocsHint')}</p>
        <UploadZone caseId={item.id} onBusy={setUploading} />
      </div>
    ) : (
      <Empty icon={FolderOpen} title={t('files.empty')} />
    );
  }
  if (!reasoning) {
    return (
      <Empty icon={ScanSearch} title={t(failure ? 'ai.failed' : 'ai.ready', { count: docs.length })} text={t(failure ? `ai.failure.${FAILURES.includes(failure) ? failure : 'analysis_failed'}` : 'ai.readyHint')}>
        <Button kind="main" icon={failure ? RefreshCw : ScanSearch} onClick={onRun}>{t(failure ? 'common.retry' : 'ai.run')}</Button>
      </Empty>
    );
  }

  const { verdict, questions, domain, amounts, facts, sources, gaps, advice, unread, outdated } = reasoning;
  const answering = new Set(questions.flatMap((q) => [...q.yes, ...q.no, ...q.witnesses]));
  const others = facts.filter((f) => !answering.has(f));
  const open = questions.filter((q) => !isSettled(q)).length;
  return (
    <div className={`conclusion ${reveal ? 'reveal' : ''}`}>
      {(laterFailed || outdated || unread > 0) && (
        <div className="note" style={{ marginTop: 20 }}>
          <CircleAlert size={18} />
          <span>{laterFailed ? t('ai.laterFailed') : outdated ? t('ai.outdated') : t('ai.unread', { count: unread })}</span>
          <Button small onClick={onRun}>{t('ai.rerun')}</Button>
        </div>
      )}
      <section className="verdict">
        <h2>{verdict}</h2>
        <dl>
          {domain && domain !== 'unknown' && <div><dt>{t('ai.kind')}</dt><dd>{t(`domain.${domain}`)}</dd></div>}
          {amounts.map((a) => <div key={a.amount + a.type}><dt>{t(`amount.${a.type}`)}</dt><dd className="num">{a.amount}</dd></div>)}
          {questions.length > 0 && <div><dt>{t('question.open')}</dt><dd className="num">{open} / {questions.length}</dd></div>}
        </dl>
        <div className="row">
          {facts.length > 0 && <Button icon={Waypoints} onClick={onChain}>{t('ai.showChain')}</Button>}
          <Button kind="quiet" icon={RefreshCw} onClick={onRun}>{t('ai.rerun')}</Button>
        </div>
      </section>

      {questions.length > 0 && (
        <section>
          <h3>{t('question.title')}</h3>
          <Questions questions={questions} factId={factId} onFact={onFact} />
        </section>
      )}
      {others.length > 0 && (
        <section>
          <h3>{t(questions.length ? 'ai.otherEvidence' : 'ai.evidence')}</h3>
          <ul className="facts">
            {others.map((fact, i) => (
              <li key={fact.id} style={{ '--i': i } as CSSProperties}>
                <button type="button" aria-current={fact.id === factId || undefined} disabled={!fact.doc} onClick={() => onFact(fact.id)}>
                  {fact.doc && isScan(fact.doc) ? <Image size={20} /> : <FileText size={20} />}
                  <b>{fact.text}</b>
                  <small className="cut">{[fact.doc?.fileName, ...fact.sources.map((s) => s.article)].filter(Boolean).join(', ')}</small>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {gaps.length > 0 && (
        <section>
          <h3>{t('ai.gaps')}</h3>
          <ul className="gaps">{gaps.map((gap) => <li key={gap} className="note"><CircleAlert size={18} />{gap}</li>)}</ul>
        </section>
      )}
      <section>
        <h3>{t('ai.laws')}</h3>
        {sources.length === 0 && <p className="note"><CircleAlert size={18} />{t('ai.noLaws')}</p>}
        <Laws sources={sources} />
      </section>
      {advice && <p className="fine">{advice}</p>}
    </div>
  );
}

const FAILURES = ['document_text_is_empty', 'ocr_text_is_empty', 'all_documents_failed'];
export const isScan = (doc: Doc) => doc.fileType === 'jpg' || doc.fileType === 'png';

/** The server answers once, at the end, so this shows real files and real time and no invented percent. */
export function Reading({ docs }: { docs: Doc[] }) {
  const { t } = useTranslation();
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds((Date.now() - started) / 1000), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="reading-now" role="status">
      <h2>{t('ai.reading')}</h2>
      <p>{t('ai.readingHint')} <span className="num">{clock(seconds)}</span></p>
      <ul>
        {docs.map((d, i) => (
          <li key={d.id} style={{ '--i': i } as CSSProperties}>
            {isScan(d) ? <Image size={20} /> : <FileText size={20} />}
            <span className="cut">{d.fileName}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
