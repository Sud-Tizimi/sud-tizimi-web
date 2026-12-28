/** Wire types. Mirrors the Pydantic schemas in ``backend/app/api/schemas``. */

export type Role = 'judge' | 'assistant';

export interface User {
  id: string;
  email: string;
  fullName: string;
  role: Role;
  court?: string | null;
}

export interface LoginResponse {
  accessToken: string;
  user: User;
}

export type CaseStatus = 'draft' | 'uploaded' | 'under_review' | 'approved' | 'returned';

export interface Case {
  id: string;
  caseNumber: string;
  citizenName: string;
  description: string;
  status: CaseStatus;
  createdAt: string;
  updatedAt: string;
  assignedJudgeId: string;
  assistantId: string;
  returnReason?: string | null;
  /** Present only in the case list. */
  documentsCount?: number | null;
}

export type DocumentCategory = 'procedural' | 'participant' | 'evidence' | 'court';
export type FileType = 'pdf' | 'docx' | 'jpg' | 'png';

export interface Doc {
  id: string;
  caseId: string | null;
  fileName: string;
  fileType: FileType;
  size: number;
  category: DocumentCategory;
  detectedType: string;
  /** 0..100, how sure the server is about ``detectedType``. */
  aiConfidence: number;
  uploaderId: string;
  uploaderName?: string;
  uploadedAt: string;
}

export interface Activity {
  id: string;
  type: string;
  at: string;
  actorName: string;
  messageKey: string;
  meta?: Record<string, string | number | boolean> | null;
}

export interface Notice {
  id: string;
  caseId: string;
  messageKey: string;
  read: boolean;
  at: string;
}

export interface Article {
  law: string;
  article: string;
  title: string;
  chapter: string;
  text: string;
  url: string;
  amended: string | null;
  edition: string;
}

export interface LegalSource {
  law: string;
  article: string;
  title: string;
  excerpt: string;
  /** "FK:735": the code and the number, to read the whole article. */
  sourceId?: string | null;
  sourceUrl?: string | null;
  /** The situation in the case that calls for this article. */
  reason?: string | null;
  /** Facts that raised it. */
  factIds?: string[];
}

export interface Fact {
  factId: string;
  statement: string;
  documentIds: string[];
  /** Whose word it is; in a hearing record also who spoke, when, and to what question. */
  role?: Voice | null;
  speaker?: string | null;
  time?: string | null;
  answers?: string | null;
}

export type Voice = 'claimant' | 'respondent' | 'witness' | 'judge' | 'document' | 'other';
export type QuestionStatus = 'agreed' | 'consented' | 'partly' | 'documented' | 'disputed' | 'claimed' | 'unproven';

/** A question the judge has to settle; sides are fact ids. */
export interface CaseQuestion {
  name: string;
  status: QuestionStatus;
  yes: string[];
  no: string[];
  witnesses: string[];
  /** "FK:257"; the texts are in the matched sources. */
  articles?: string[];
  amount?: string | null;
  missing: string[];
  note?: string | null;
}

export interface Amount {
  amount: string;
  amountType: string;
}

export interface AnalysisResult {
  metadata?: { pages: number; ocrUsed?: boolean };
  anonymizedEntities?: Array<{ original: string; placeholder: string }>;
  extractedObjects?: {
    claimant?: string | null;
    respondent?: string | null;
    claimSubject?: string | null;
    demandSummary?: string | null;
    contractNumber?: string | null;
    debtAmount?: string | null;
    dates: string[];
    attachments: string[];
  };
  classification?: { mainCategory: string; confidence: number };
  matchedSources?: LegalSource[];
  explanation?: string;
  confidencePercent?: number;
  humanReview?: { status: string; recommendation: string; risk: string };
  factualSynthesis?: { documentIds?: string[]; facts: Fact[]; questions?: CaseQuestion[] } | null;
  primaryConclusion?: string | null;
  typedAmounts?: Amount[];
  candidateLegalDomains?: Array<{ domain: string; confidence: number; rationale: string }>;
  uncertainties?: string[];
  subFailures?: Array<{ documentId: string; error: string }>;
}

export interface Analysis {
  id: string;
  caseId: string | null;
  documentId?: string | null;
  status: 'pending' | 'running' | 'done' | 'failed';
  startedAt: string;
  finishedAt?: string | null;
  errorMessage?: string | null;
  result?: AnalysisResult | null;
  /** A newer run is still going, or has failed, while this result is shown. Set by ``useAnalysis``. */
  running?: boolean;
  laterFailed?: boolean;
}

export interface Word {
  word: string;
  start: string;
  end: string;
  confidence: number;
  overlap?: boolean;
}

export interface Segment {
  id: number;
  speaker: string;
  start: string;
  end: string;
  text: string;
  words: Word[];
  /** When someone else starts talking over this phrase, until a person has checked it. */
  overlap?: string | null;
}

export interface Transcript {
  provider: string;
  model: string;
  speakersCount: number;
  language: string;
  duration: string;
  fullTranscript: string;
  processingTimeS: number;
  segments: Segment[];
}

export interface OcrPage {
  text: string;
  confidence: number;
  engine: string;
  page_number: number;
}
