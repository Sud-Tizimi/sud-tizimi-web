import type { Case } from '@/types/domain';

/**
 * Case permissions for the current user. Mirrors the server rules in
 * ``case_service.py`` and ``document_service.py``; the server has the final say.
 */
type CaseRef = Pick<Case, 'status' | 'assistantId' | 'assignedJudgeId'>;

export function canEditCase(c: CaseRef, userId: string): boolean {
  return c.assistantId === userId && ['draft', 'uploaded', 'returned'].includes(c.status);
}

export function canDeleteCase(c: CaseRef, userId: string): boolean {
  return c.assistantId === userId && ['draft', 'uploaded'].includes(c.status);
}

/** Approved cases are read-only; during review only the judge may add or remove files. */
export function canChangeCaseDocuments(c: CaseRef, userId: string): boolean {
  if (c.status === 'approved') return false;
  if (c.assignedJudgeId === userId) return true;
  return c.assistantId === userId && c.status !== 'under_review';
}
