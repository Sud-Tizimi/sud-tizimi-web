import type { Case, CaseStatus, Doc, User } from '@/api/types';

/**
 * Who may do what. Mirrors ``case_service.py`` and ``document_service.py``;
 * the server has the final say.
 */
const owns = (c: Case, me: User) => c.assistantId === me.id;
const judges = (c: Case, me: User) => c.assignedJudgeId === me.id;
const within = (c: Case, ...statuses: CaseStatus[]) => statuses.includes(c.status);

export const can = {
  edit: (c: Case, me: User) => owns(c, me) && within(c, 'draft', 'uploaded', 'returned'),
  submit: (c: Case, me: User) => owns(c, me) && within(c, 'draft', 'uploaded', 'returned'),
  remove: (c: Case, me: User) => owns(c, me) && within(c, 'draft', 'uploaded'),
  approve: (c: Case, me: User) => judges(c, me) && within(c, 'under_review'),
  return: (c: Case, me: User) => judges(c, me) && within(c, 'under_review', 'approved'),
  reopen: (c: Case, me: User) => judges(c, me) && within(c, 'returned', 'approved'),
  /** Approved cases are read-only; during review only the judge changes files. */
  changeFiles: (c: Case, me: User) =>
    !within(c, 'approved') && (judges(c, me) || (owns(c, me) && !within(c, 'under_review'))),
  changeDoc: (doc: Doc, c: Case | undefined, me: User) =>
    doc.caseId
      ? !!c && can.changeFiles(c, me) && (doc.uploaderId === me.id || judges(c, me))
      : doc.uploaderId === me.id,
};

/** Cases where the next step is this person's. */
export const isMyTurn = (c: Case, me: User) => can.approve(c, me) || can.submit(c, me);
