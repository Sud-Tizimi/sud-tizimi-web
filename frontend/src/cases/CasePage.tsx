import { useEffect, useState } from 'react';
import { useIsMutating } from '@tanstack/react-query';
import { FileQuestion } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useParams, useSearchParams } from 'react-router-dom';
import { useAnalysis, useAnalyze, useCase, useCaseDocs } from '@/api/queries';
import { useMe } from '@/auth/session';
import { DocPane } from '@/documents/DocPane';
import { errorKey } from '@/lib/errors';
import { can } from '@/lib/rules';
import { useNarrowRail } from '@/shell/layout';
import { Bones, Empty, Mark, Tabs, toastUnlessStored } from '@/ui';
import { Actions } from './Actions';
import { Chain } from './Chain';
import { Conclusion } from './Conclusion';
import { Files } from './Files';
import { History } from './History';
import { readReasoning } from './reasoning';

const TABS = ['conclusion', 'chain', 'files', 'history'] as const;
type Tab = (typeof TABS)[number];

export function CasePage() {
  const { id = '' } = useParams();
  // Remount per case: open documents and animations belong to one case only.
  return <Workspace key={id} id={id} />;
}

function Workspace({ id }: { id: string }) {
  const { t } = useTranslation();
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const { data: item, isError, error } = useCase(id);
  const { data: docs } = useCaseDocs(id);
  const { data: analysis, isPending: analysisPending } = useAnalysis('cases', id);
  const analyze = useAnalyze('cases', id);
  const analyzing = useIsMutating({ mutationKey: ['analyze', 'cases', id] }) > 0 || !!analysis?.running;
  // Set when a run finishes while the person watches; the result is then revealed step by step.
  const [justDone, setJustDone] = useState(false);

  const requested = params.get('tab') as Tab;
  const tab: Tab = TABS.includes(requested) ? requested : 'conclusion';
  const doc = docs?.find((d) => d.id === params.get('doc'));
  const factId = params.get('fact');
  const reasoning = readReasoning(analysis, docs ?? []);

  useNarrowRail(!!doc || tab === 'chain');
  useEffect(() => {
    if (item) document.title = `${item.citizenName}, Faysal AI`;
    return () => { document.title = 'Faysal AI'; };
  }, [item]);

  /** Everything on screen lives in the address, so a link or the back button restores it. */
  const go = (next: { tab?: Tab; doc?: string | null; fact?: string | null }) => {
    const p = new URLSearchParams(params);
    for (const [key, value] of Object.entries(next)) {
      if (value) p.set(key, value);
      else p.delete(key);
    }
    if (p.get('tab') === 'conclusion') p.delete('tab');
    const opensPane = !!p.get('doc') !== !!params.get('doc') || p.get('tab') !== params.get('tab');
    setParams(p, { replace: !opensPane, viewTransition: opensPane, preventScrollReset: true });
    if (next.tab) window.scrollTo(0, 0);
  };
  const openDoc = (docId: string | null) => go({ doc: docId, fact: null });
  const openFact = (fact: string) => {
    const target = reasoning?.facts.find((f) => f.id === fact);
    if (factId === fact) go({ doc: null, fact: null });
    else go({ doc: target?.doc?.id ?? null, fact });
  };
  const run = () => {
    setJustDone(false);
    go({ doc: null, fact: null });
    analyze.mutate(undefined, { onSuccess: () => setJustDone(true), onError: toastUnlessStored });
  };

  // A refresh that failed is no reason to take the case off the screen.
  if (isError && !item) return <Empty icon={FileQuestion} title={t(errorKey(error))} />;
  if (!item) return <div className="wrap"><Bones rows={5} /></div>;

  const facts = reasoning?.facts ?? [];
  const pane = doc && (
    <DocPane
      key={doc.id}
      doc={doc}
      docs={docs ?? []}
      facts={facts.filter((f) => f.doc?.id === doc.id)}
      factId={factId}
      onDoc={openDoc}
      onFact={openFact}
      sheet={tab === 'chain'}
    />
  );
  return (
    <>
      <header className={`band case-band ${item.status}`}>
        <div className="who">
          {item.status === 'approved' && <Mark closed size={46} />}
          <div>
            <h1>{item.citizenName}</h1>
            <p className="cut" title={item.description}>{[item.caseNumber, item.description].filter(Boolean).join(', ')}</p>
          </div>
        </div>
        <Actions item={item} docs={docs} />
      </header>
      <div className={`work ${pane && tab !== 'chain' ? 'reading' : ''}`}>
        <div className="left">
          {item.status === 'returned' && item.returnReason && (
            <div className="note bad reason">
              <span><b>{t('case.returned')}</b> {item.returnReason}</span>
            </div>
          )}
          <Tabs
            label={t('case.sections')}
            value={tab}
            onChange={(next) => go({ tab: next, fact: null, ...(next === 'chain' && { doc: null }) })}
            tabs={[
              { id: 'conclusion', label: t('case.tab.conclusion') },
              { id: 'chain', label: t('case.tab.chain') },
              { id: 'files', label: t('case.tab.files'), count: docs?.length },
              { id: 'history', label: t('case.tab.history') },
            ]}
          />
          <div role="tabpanel" aria-label={t(`case.tab.${tab}`)}>
            {tab === 'files' && <Files item={item} docs={docs} openId={doc?.id} onOpen={openDoc} />}
            {tab === 'history' && <History id={id} />}
            {(tab === 'conclusion' || tab === 'chain') && (
              reasoning && tab === 'chain' && !analyzing ? (
                <Chain key={analysis?.id} runId={analysis?.id ?? ''} reasoning={reasoning} docs={docs ?? []} docId={doc?.id ?? null} factId={factId} onDoc={openDoc} onFact={openFact} onClear={() => go({ doc: null, fact: null })} />
              ) : (
                <Conclusion
                  item={item}
                  docs={docs}
                  loading={analysisPending}
                  failure={analysis?.status === 'failed' ? (analysis.errorMessage ?? 'analysis_failed') : null}
                  laterFailed={!!analysis?.laterFailed}
                  reasoning={reasoning}
                  analyzing={analyzing}
                  reveal={justDone}
                  factId={factId}
                  canUpload={can.changeFiles(item, me)}
                  onRun={run}
                  onFact={openFact}
                  onChain={() => go({ tab: 'chain', doc: null, fact: null })}
                />
              )
            )}
          </div>
        </div>
        {pane}
      </div>
    </>
  );
}
