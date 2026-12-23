import type { Analysis, Doc, LegalSource } from '@/api/types';
import { restoreNames } from '@/lib/text';

export interface ReasonedFact {
  id: string;
  /** The AI's words with real names put back, so it can be found in the document. */
  text: string;
  doc?: Doc;
  source?: LegalSource;
}

export interface Reasoning {
  verdict: string;
  confidence: number;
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
  const finished = analysis.finishedAt ?? analysis.startedAt;
  return {
    verdict: real(result.primaryConclusion || result.explanation || ''),
    confidence: result.confidencePercent ?? 0,
    domain: result.candidateLegalDomains?.[0]?.domain,
    amounts: (result.typedAmounts ?? []).slice(0, 3).map((a) => ({ amount: real(a.amount), type: a.amountType })),
    facts: (result.factualSynthesis?.facts ?? []).map((fact) => ({
      id: fact.factId,
      text: real(fact.statement),
      doc: docs.find((d) => fact.documentIds.includes(d.id)),
      source: sources.find((s) => s.factIds?.includes(fact.factId)),
    })),
    sources,
    gaps: (result.uncertainties ?? []).map(real),
    advice: result.humanReview && real(result.humanReview.risk),
    unread: result.subFailures?.length ?? 0,
    outdated: docs.some((d) => d.uploadedAt > finished),
  };
}
