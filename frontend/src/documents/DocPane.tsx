import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { CloudOff, Download, FileQuestion, ScanSearch, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useAnalysis, useAnalyze, useDocFile, useDocText } from '@/api/queries';
import type { Doc } from '@/api/types';
import { download } from '@/cases/Files';
import { isScan, Reading } from '@/cases/Conclusion';
import type { ReasonedFact } from '@/cases/reasoning';
import { errorKey } from '@/lib/errors';
import { locate, restoreNames } from '@/lib/text';
import { Bones, Button, Empty, IconButton, Segments, toastUnlessStored } from '@/ui';

type View = 'text' | 'original' | 'analysis';

interface Props {
  doc: Doc;
  /** Other files to switch to; leave out where there is only this one. */
  docs?: Doc[];
  facts?: ReasonedFact[];
  factId?: string | null;
  onDoc: (id: string | null) => void;
  onFact?: (id: string) => void;
  /** Slides up under the chain instead of standing beside the conclusion. */
  sheet?: boolean;
}

export function DocPane({ doc, docs = [], facts = [], factId = null, onDoc, onFact, sheet }: Props) {
  const { t } = useTranslation();
  const hasOriginal = doc.fileType !== 'docx';
  const [view, setView] = useState<View>(factId || !hasOriginal ? 'text' : 'original');
  // Evidence can only be shown in the text.
  useEffect(() => { if (factId) setView('text'); }, [factId]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && !document.querySelector('dialog[open]') && onDoc(null);
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onDoc]);

  return (
    <section className={`doc-pane ${sheet ? 'sheet' : ''}`} aria-label={doc.fileName}>
      <header>
        {docs.length > 1 ? (
          <select className="input small" aria-label={t('doc.switch')} value={doc.id} onChange={(e) => onDoc(e.target.value)}>
            {docs.map((d) => <option key={d.id} value={d.id}>{d.fileName}</option>)}
          </select>
        ) : (
          <b className="cut">{doc.fileName}</b>
        )}
        <IconButton icon={Download} label={t('files.download')} onClick={() => void download(doc)} />
        <IconButton icon={X} label={t('common.close')} onClick={() => onDoc(null)} />
        <Segments
          label={t('doc.view')}
          value={view}
          onChange={setView}
          options={[
            ...(hasOriginal ? [{ id: 'original' as const, label: t('doc.original') }] : []),
            { id: 'text', label: t('doc.text') },
            { id: 'analysis', label: t('doc.analysis') },
          ]}
        />
      </header>
      {view === 'text' && <TextView doc={doc} facts={facts} factId={factId} onFact={onFact} />}
      {view === 'original' && <OriginalView doc={doc} />}
      {view === 'analysis' && <AnalysisView doc={doc} />}
    </section>
  );
}

function TextView({ doc, facts, factId, onFact }: { doc: Doc; facts: ReasonedFact[]; factId: string | null; onFact?: (id: string) => void }) {
  const { t } = useTranslation();
  const { data, isPending, error } = useDocText(doc.id, true);
  const body = useRef<HTMLDivElement>(null);

  const marks = useMemo(() => {
    const text = data?.text ?? '';
    let end = 0;
    return facts
      .map((f) => ({ id: f.id, range: locate(text, f.text) }))
      .filter((m): m is { id: string; range: [number, number] } => !!m.range)
      .sort((a, b) => a.range[0] - b.range[0])
      .filter((m) => { const free = m.range[0] >= end; if (free) end = m.range[1]; return free; });
  }, [data, facts]);

  useEffect(() => {
    body.current?.querySelector('mark.hot')?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [factId, marks]);

  if (isPending) return <div className="doc-body"><Bones rows={7} height={18} />{isScan(doc) && <p className="fine">{t('doc.readingScan')}</p>}</div>;
  if (error) return <Empty icon={FileQuestion} title={t(errorKey(error))} />;
  if (!data.text) return <Empty icon={FileQuestion} title={t('doc.noText')} text={t('doc.noTextHint')} />;

  let from = 0;
  const parts = marks.map(({ id, range: [start, end] }) => {
    const before = data.text.slice(from, start);
    from = end;
    return (
      <Fragment key={id}>
        {before}
        <mark className={id === factId ? 'hot' : ''} role="button" tabIndex={0} onClick={() => onFact?.(id)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onFact?.(id); } }}>
          {data.text.slice(start, end)}
        </mark>
      </Fragment>
    );
  });
  return (
    <div className="doc-body" ref={body}>
      {data.method === 'ocr' && <p className="note"><ScanSearch size={18} />{t('doc.fromScan')}</p>}
      {factId && !marks.some((m) => m.id === factId) && facts.some((f) => f.id === factId) && <p className="note">{t('doc.rephrased')}</p>}
      <article>{parts}{data.text.slice(from)}</article>
    </div>
  );
}

function OriginalView({ doc }: { doc: Doc }) {
  const { t } = useTranslation();
  const { data, error } = useDocFile(doc.id, true);
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!data) return;
    const next = URL.createObjectURL(data);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [data]);
  if (error) return <Empty icon={CloudOff} title={t(errorKey(error))} />;
  if (!url) return <div className="doc-body"><Bones rows={7} height={18} /></div>;
  return isScan(doc) ? (
    <div className="doc-body image"><img src={url} alt={doc.fileName} /></div>
  ) : (
    <iframe src={`${url}#navpanes=0&view=FitH`} title={doc.fileName} />
  );
}

/** What the AI makes of this one file, apart from the rest of the case. */
function AnalysisView({ doc }: { doc: Doc }) {
  const { t } = useTranslation();
  const { data, isPending } = useAnalysis('documents', doc.id);
  const analyze = useAnalyze('documents', doc.id);
  const run = () => analyze.mutate(undefined, { onError: toastUnlessStored });

  if (analyze.isPending) return <div className="doc-body"><Reading docs={[doc]} /></div>;
  if (isPending) return <div className="doc-body"><Bones /></div>;
  const result = data?.status === 'done' ? data.result : null;
  if (!result) {
    return (
      <Empty icon={ScanSearch} title={t(data ? 'ai.failed' : 'doc.notAnalyzed')} text={t(data ? 'ai.failure.analysis_failed' : 'doc.notAnalyzedHint')}>
        <Button kind="main" onClick={run}>{t(data ? 'common.retry' : 'doc.analyze')}</Button>
      </Empty>
    );
  }
  const real = (value?: string | null) => (value ? restoreNames(value, result.anonymizedEntities) : '');
  const o = result.extractedObjects;
  const rows = [
    ['category', result.classification && t(`category.${result.classification.mainCategory}`)],
    ['claimant', real(o?.claimant)],
    ['respondent', real(o?.respondent)],
    ['subject', real(o?.claimSubject)],
    ['demand', real(o?.demandSummary)],
    ['contract', o?.contractNumber],
    ['sum', o?.debtAmount],
    ['dates', o?.dates.join(', ')],
    ['attachments', o?.attachments.map(real).join(', ')],
  ].filter(([, value]) => value);
  return (
    <div className="doc-body">
      <dl className="extracted">
        {rows.map(([key, value]) => <div key={key}><dt>{t(`extracted.${key}`)}</dt><dd>{value}</dd></div>)}
      </dl>
      <ul className="laws">
        {(result.matchedSources ?? []).map((s) => (
          <li key={s.law + s.article}><b>{s.article}. {s.title}</b><p>{s.excerpt}</p><small>{s.law}</small></li>
        ))}
      </ul>
      <Button small onClick={run}>{t('ai.rerun')}</Button>
    </div>
  );
}
