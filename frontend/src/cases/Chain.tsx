import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { CircleAlert, FileText, Image } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { Doc } from '@/api/types';
import { Mark } from '@/ui';
import { isScan } from './Conclusion';
import { isSettled } from './reasoning';
import type { Reasoning } from './reasoning';

interface Props {
  runId: string;
  reasoning: Reasoning;
  docs: Doc[];
  docId: string | null;
  factId: string | null;
  onDoc: (id: string) => void;
  onFact: (id: string) => void;
  onClear: () => void;
}

type Edge = [from: string, to: string];

/** Runs whose chain was already played, so coming back to the tab does not replay it. */
const played = new Set<string>();

/**
 * How the AI got from files to its conclusion. Every line is a relation the
 * server returned: file holds fact, fact raised article, article supports result.
 */
export function Chain({ runId, reasoning, docs, docId, factId, onDoc, onFact, onClear }: Props) {
  const { t } = useTranslation();
  const { verdict, questions } = reasoning;
  const gaps = [...questions.flatMap((q) => q.missing), ...reasoning.gaps];
  // The path to the conclusion runs through what answers its questions; the rest is on the first tab.
  const facts = useMemo(() => {
    const answering = new Set(questions.flatMap((q) => [...q.yes, ...q.no, ...q.witnesses]));
    return answering.size ? reasoning.facts.filter((f) => answering.has(f)) : reasoning.facts;
  }, [reasoning, questions]);
  const sources = useMemo(() => {
    const decisive = new Set(questions.flatMap((q) => q.sources));
    return decisive.size ? reasoning.sources.filter((s) => decisive.has(s)) : reasoning.sources;
  }, [reasoning, questions]);
  const settled = questions.filter(isSettled).length;
  const box = useRef<HTMLDivElement>(null);
  const [law, setLaw] = useState<number | null>(null);
  const [play] = useState(() => !played.has(runId));
  useEffect(() => { played.add(runId); }, [runId]);

  const usedDocs = useMemo(() => docs.filter((d) => facts.some((f) => f.doc?.id === d.id)), [docs, facts]);
  const edges = useMemo<Edge[]>(() => {
    const list: Edge[] = [];
    for (const f of facts) {
      if (f.doc) list.push([`d${f.doc.id}`, `f${f.id}`]);
      for (const s of f.sources) if (sources.includes(s)) list.push([`f${f.id}`, `s${sources.indexOf(s)}`]);
      if (!sources.length) list.push([`f${f.id}`, 'end']);
    }
    sources.forEach((_, i) => list.push([`s${i}`, 'end']));
    return list;
  }, [facts, sources]);
  // At rest a fact shows the one article fewest others share; all of them appear when it is picked.
  const minor = useMemo(() => new Set(facts.flatMap((f) => {
    const [, ...rest] = f.sources.filter((s) => sources.includes(s)).sort((a, b) => (a.factIds?.length ?? 0) - (b.factIds?.length ?? 0));
    return rest.map((s) => `f${f.id}>s${sources.indexOf(s)}`);
  })), [facts, sources]);

  const picked = factId ? `f${factId}` : docId ? `d${docId}` : law !== null ? `s${law}` : null;
  const lit = useMemo(() => trace(picked, edges), [picked, edges]);
  const paths = usePaths(box, edges, law);

  // Bring the picked link above the document that slides in underneath.
  useEffect(() => {
    if (!picked || !docId) return;
    box.current?.querySelector(`[data-node="${CSS.escape(picked)}"]`)?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }, [picked, docId]);
  useEffect(() => {
    if (!picked) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setLaw(null); onClear(); } };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [picked, onClear]);

  const node = (key: string, order: number, content: ReactNode, onPick?: () => void, extra = '') => {
    const props = { 'data-node': key, className: `node ${extra} ${lit?.nodes.has(key) ? 'hot' : ''}`, style: { '--i': order } as CSSProperties };
    return onPick ? (
      <button key={key} type="button" aria-pressed={picked === key} onClick={onPick} {...props}>{content}</button>
    ) : (
      <div key={key} {...props}>{content}</div>
    );
  };

  return (
    <div ref={box} className={`chain ${play ? 'play' : ''} ${lit ? 'pull' : ''} ${docId ? 'with-sheet' : ''}`}>
      <svg className="links" aria-hidden="true">
        {paths.map(({ key, d, stage }) => (
          <path key={key} d={d} pathLength={1} className={lit?.edges.has(key) ? 'hot' : minor.has(key) ? 'minor' : ''} style={{ '--i': stage } as CSSProperties} />
        ))}
      </svg>
      <section>
        <h3>{t('chain.files')}</h3>
        <div>
          {usedDocs.map((d, i) => node(`d${d.id}`, i, (
            <>
              {isScan(d) ? <Image size={19} /> : <FileText size={19} />}
              <span><b>{t(`type.${d.detectedType}`)}</b><small className="cut">{d.fileName}</small></span>
            </>
          ), () => { setLaw(null); if (docId === d.id && !factId) onClear(); else onDoc(d.id); }, 'doc'))}
        </div>
      </section>
      <section>
        <h3>{t('chain.facts')}</h3>
        <div>
          {facts.map((f, i) => node(`f${f.id}`, 4 + i, <b>{f.text}</b>, () => { setLaw(null); onFact(f.id); }, 'fact'))}
        </div>
      </section>
      {sources.length > 0 && (
        <section>
          <h3>{t('chain.laws')}</h3>
          <div>
            {sources.map((s, i) => node(`s${i}`, 8 + facts.length + i, (
              <>
                <b>{s.article}</b>
                <small>{s.law}</small>
                <span>{law === i ? s.excerpt : s.title}</span>
              </>
            ), () => { onClear(); setLaw(law === i ? null : i); }, 'law'))}
          </div>
        </section>
      )}
      <section>
        <h3>{t('chain.result')}</h3>
        <div>
          {node('end', 13 + facts.length, (
            <>
              <Mark size={48} />
              <h2>{verdict}</h2>
              {questions.length > 0 && (
                <>
                  <p><span>{t('question.settled')}</span><span className="num">{settled} / {questions.length}</span></p>
                  <div className="meter"><i style={{ '--to': settled / questions.length } as CSSProperties} /></div>
                </>
              )}
            </>
          ), undefined, 'end')}
          {gaps.slice(0, 2).map((gap, i) => <p key={gap} className="node gap" style={{ '--i': 16 + facts.length + i } as CSSProperties}><CircleAlert size={18} /><span>{gap}</span></p>)}
        </div>
      </section>
    </div>
  );
}

/** Everything a link rests on and everything it holds up. */
function trace(start: string | null, edges: Edge[]) {
  if (!start) return null;
  const nodes = new Set([start]);
  const used = new Set<string>();
  const walk = (at: string, forward: boolean) => {
    for (const [from, to] of edges) {
      if ((forward ? from : to) !== at) continue;
      used.add(`${from}>${to}`);
      const next = forward ? to : from;
      nodes.add(next);
      walk(next, forward);
    }
  };
  walk(start, true);
  walk(start, false);
  return { nodes, edges: used };
}

interface Path {
  key: string;
  d: string;
  stage: number;
}

/** Measures the cards and routes a curve between each linked pair; follows every resize. */
function usePaths(box: React.RefObject<HTMLDivElement>, edges: Edge[], revision: unknown): Path[] {
  const [paths, setPaths] = useState<Path[]>([]);
  const measure = useCallback(() => {
    const root = box.current;
    if (!root) return;
    const origin = root.getBoundingClientRect();
    // offset* ignores the entrance transform, so lines land on the resting place.
    const at = (key: string) => {
      const el = root.querySelector<HTMLElement>(`[data-node="${CSS.escape(key)}"]`);
      if (!el) return null;
      let x = 0;
      let y = 0;
      for (let n: HTMLElement | null = el; n && n !== root; n = n.offsetParent as HTMLElement | null) { x += n.offsetLeft; y += n.offsetTop; }
      return { left: x, right: x + el.offsetWidth, middle: y + el.offsetHeight / 2 };
    };
    if (!origin.width) return;
    setPaths(edges.flatMap(([from, to], i) => {
      const a = at(from);
      const b = at(to);
      if (!a || !b) return [];
      const bend = (b.left - a.right) / 2;
      const stage = from[0] === 'd' ? 2 + i / 2 : from[0] === 'f' ? 5 + i / 2 : 9 + edges.length / 2;
      return [{ key: `${from}>${to}`, stage, d: `M${a.right} ${a.middle}C${a.right + bend} ${a.middle} ${b.left - bend} ${b.middle} ${b.left} ${b.middle}` }];
    }));
  }, [box, edges]);

  useLayoutEffect(measure, [measure, revision]);
  useEffect(() => {
    const observer = new ResizeObserver(measure);
    if (box.current) observer.observe(box.current);
    void document.fonts.ready.then(measure);
    return () => observer.disconnect();
  }, [box, measure]);
  return paths;
}
