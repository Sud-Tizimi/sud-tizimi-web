import type { Analysis, Doc, LegalSource, QuestionStatus, Voice } from '@/api/types';
import { restoreNames } from '@/lib/text';

export interface ReasonedFact {
  id: string;
  /** The AI's words with real names put back, so it can be found in the document. */
  text: string;
  doc?: Doc;
  sources: LegalSource[];
  role?: Voice | null;
  speaker?: string | null;
  time?: string | null;
  /** The question a short answer replies to. */
  asked?: string;
}

export interface ReasonedQuestion {
  name: string;
  status: QuestionStatus;
  amount?: string;
  yes: ReasonedFact[];
  no: ReasonedFact[];
  witnesses: ReasonedFact[];
  missing: string[];
  note?: string | null;
  sources: LegalSource[];
}

/** Nothing left to argue about. */
export const isSettled = (q: ReasonedQuestion) => q.status === 'agreed' || q.status === 'consented' || q.status === 'documented';

export interface Reasoning {
  verdict: string;
  questions: ReasonedQuestion[];
  domain?: string;
  amounts: Array<{ amount: string; type: string }>;
  facts: ReasonedFact[];
  sources: LegalSource[];
  gaps: string[];
  advice?: string;
  unread: number;
  /** Files were added after this run, so it does not cover the whole case. */
  outdated: boolean;
}

/** Shapes a stored case analysis for the screen. Adds nothing the server did not say. */
export function readReasoning(analysis: Analysis | null | undefined, docs: Doc[]): Reasoning | null {
  const result = analysis?.status === 'done' ? analysis.result : null;
  if (!analysis || !result) return null;
  // Sums stay on one line: "45 000 000" must not break after "45 000".
  const real = (text: string) =>
    restoreNames(text, result.anonymizedEntities).replace(/(\d) (?=\d{3}(?!\d))/g, '$1\u00a0');
  const sources = result.matchedSources ?? [];
  // Files the run has seen, the unreadable ones too.
  const seen = new Set([...(result.factualSynthesis?.documentIds ?? []), ...(result.subFailures ?? []).map((f) => f.documentId)]);
  const facts: ReasonedFact[] = (result.factualSynthesis?.facts ?? []).map((fact) => ({
    id: fact.factId,
    text: real(fact.statement),
    doc: docs.find((d) => fact.documentIds.includes(d.id)),
    sources: sources.filter((s) => s.factIds?.includes(fact.factId)),
    role: fact.role,
    speaker: fact.speaker && real(fact.speaker),
    time: fact.time,
    asked: fact.answers ? real(fact.answers) : undefined,
  }));
  const pick = (ids: string[]) => facts.filter((f) => ids.includes(f.id));
  const questions = (result.factualSynthesis?.questions ?? []).map((q) => (
    {
      name: q.name,
      status: q.status,
      amount: q.amount ? real(q.amount) : undefined,
      yes: pick(q.yes),
      no: pick(q.no),
      witnesses: pick(q.witnesses),
      missing: q.missing.map(real),
      note: q.note && real(q.note),
      sources: (q.articles ?? []).flatMap((key) => sources.filter((s) => s.sourceId === key)),
    }
  ));
  // What is still open comes first; the server's order holds within each part.
  questions.sort((a, b) => Number(isSettled(a)) - Number(isSettled(b)));
  const shown = new Set(questions.flatMap((q) => q.missing));
  return {
    verdict: real(result.primaryConclusion || result.explanation || ''),
    questions,
    domain: result.candidateLegalDomains?.[0]?.domain,
    // A payment somebody claims is a question, not a fact about the case.
    amounts: (result.typedAmounts ?? []).filter((a) => a.amountType !== 'payment' || !questions.length).slice(0, 3).map((a) => ({ amount: real(a.amount), type: a.amountType })),
    facts,
    sources,
    // What is missing for a question is said next to it.
    gaps: (result.uncertainties ?? []).map(real).filter((gap) => !shown.has(gap)),
    advice: result.humanReview && real(result.humanReview.risk),
    unread: result.subFailures?.length ?? 0,
    outdated: seen.size !== docs.length || docs.some((d) => !seen.has(d.id)),
  };
}
