/** Every server read and write. Components never call ``api`` for shared data. */
import { QueryClient, useMutation, useQuery } from '@tanstack/react-query';
import { api, apiBlob, ApiError, formOf } from './client';
import type { Activity, Analysis, Article, Case, Doc, Notice, OcrPage, Transcript, User } from './types';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Retrying a refusal only delays the message.
      retry: (count, error) => count < 1 && !(error instanceof ApiError && error.status < 500),
    },
  },
});

const refresh = (...keys: unknown[][]) =>
  Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));

/** A case change touches its page, the list in the rail, and the document library. */
export const refreshCase = (id: string | null) =>
  refresh(['cases'], ['documents'], ...(id ? [['case', id]] : []));

// --- Cases ---------------------------------------------------------------

export const useCases = () =>
  useQuery({
    queryKey: ['cases'],
    queryFn: async () => (await api<{ cases: Case[] }>('/api/cases')).cases,
    refetchInterval: 60_000,
  });

export const useCase = (id: string) =>
  // The judge and the assistant work on it at the same time.
  useQuery({ queryKey: ['case', id], queryFn: () => api<Case>(`/api/cases/${id}`), refetchInterval: 10_000 });

export const useCaseDocs = (id: string) =>
  useQuery({
    queryKey: ['case', id, 'documents'],
    queryFn: async () => (await api<{ documents: Doc[] }>(`/api/cases/${id}/documents`)).documents,
    refetchInterval: 20_000,
  });

export const useActivity = (id: string) =>
  useQuery({
    queryKey: ['case', id, 'activity'],
    queryFn: async () => (await api<{ events: Activity[] }>(`/api/activity?caseId=${id}`)).events,
  });

export const usePeople = (role: 'judges' | 'assistants') =>
  useQuery({
    queryKey: ['people', role],
    queryFn: async () => (await api<Record<string, User[]>>(`/api/users/${role}`))[role],
    staleTime: 5 * 60_000,
  });

export interface CaseInput {
  caseNumber: string;
  citizenName: string;
  description: string;
  assignedJudgeId: string;
}

export const useSaveCase = (id?: string) =>
  useMutation({
    mutationFn: (body: CaseInput) =>
      api<Case>(id ? `/api/cases/${id}` : '/api/cases', { method: id ? 'PATCH' : 'POST', body }),
    onSuccess: (saved) => refreshCase(saved.id),
  });

export type Move = 'submit' | 'approve' | 'return' | 'reopen';

export const useMoveCase = (id: string) =>
  useMutation({
    mutationFn: ({ move, reason }: { move: Move; reason?: string }) =>
      api<{ case: Case }>(`/api/cases/${id}/${move}`, {
        method: 'POST',
        body: reason === undefined ? undefined : { reason },
      }),
    onSuccess: (response) => {
      queryClient.setQueryData(['case', id], response.case);
      return refreshCase(id);
    },
    // Most often somebody else was faster; show where the case is now.
    onError: () => refreshCase(id),
  });

export const useDeleteCase = (id: string) =>
  useMutation({
    mutationFn: () => api<void>(`/api/cases/${id}`, { method: 'DELETE' }),
    onSuccess: () => refresh(['cases'], ['documents']),
  });

// --- Documents -----------------------------------------------------------

export const useDocs = (scope: 'mine' | 'all') =>
  useQuery({
    queryKey: ['documents', scope],
    queryFn: async () => (await api<{ documents: Doc[] }>(`/api/documents?scope=${scope}`)).documents,
  });

export const uploadDoc = async (file: File, caseId: string | null): Promise<Doc> => {
  const path = caseId ? `/api/cases/${caseId}/documents` : '/api/documents';
  const doc = await api<Doc>(path, { method: 'POST', body: formOf({ file }) });
  await refreshCase(caseId);
  return doc;
};

export const useDeleteDoc = () =>
  useMutation({
    mutationFn: (doc: Doc) => api<void>(`/api/documents/${doc.id}`, { method: 'DELETE' }),
    onSuccess: (_, doc) => refreshCase(doc.caseId),
  });

export const useMoveDoc = () =>
  useMutation({
    mutationFn: ({ doc, caseId }: { doc: Doc; caseId: string | null }) =>
      api<Doc>(`/api/documents/${doc.id}/${caseId ? 'attach' : 'detach'}`, {
        method: 'POST',
        body: caseId ? { caseId } : undefined,
      }),
    onSuccess: (_, { doc, caseId }) => refreshCase(caseId ?? doc.caseId),
  });

// A stored file never changes, so its bytes and text are fetched once.
export const useDocFile = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: ['document', id, 'file'],
    queryFn: () => apiBlob(`/api/documents/${id}/download`),
    enabled,
    staleTime: Infinity,
  });

export const useDocText = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: ['document', id, 'text'],
    queryFn: () => api<{ text: string; method: 'text' | 'ocr' }>(`/api/documents/${id}/text`),
    enabled,
    staleTime: Infinity,
  });

// --- AI analysis ---------------------------------------------------------

type Target = 'cases' | 'documents';
const analysisKey = (target: Target, id: string) => ['analysis', target, id];

/** A run that is silent this long died with its server. */
const LONGEST_RUN_MS = 15 * 60_000;

/** The run to show, newest first: a failed or unfinished one never hides an earlier result. */
function current(records: Analysis[]): Analysis | null {
  const [newest] = records;
  if (!newest) return null;
  const working = newest.status === 'running' || newest.status === 'pending';
  const running = working && Date.now() - Date.parse(newest.startedAt) < LONGEST_RUN_MS;
  const shown: Analysis = working && !running ? { ...newest, status: 'failed', errorMessage: 'analysis_failed' } : newest;
  const done = records.find((r) => r.status === 'done');
  return done && done !== newest ? { ...done, running, laterFailed: !running } : { ...shown, running };
}

export const useAnalysis = (target: Target, id: string, enabled = true) =>
  useQuery({
    queryKey: analysisKey(target, id),
    queryFn: async () =>
      current((await api<{ records: Analysis[] }>(`/api/${target}/${id}/analysis`)).records),
    enabled,
    // Started in another window or by the other person.
    refetchInterval: (query) => (query.state.data?.running ? 3_000 : false),
  });

export const useAnalyze = (target: Target, id: string) =>
  useMutation({
    mutationKey: ['analyze', target, id],
    mutationFn: () => api<Analysis>(`/api/${target}/${id}/analysis`, { method: 'POST' }),
    onSuccess: (record) => {
      queryClient.setQueryData(analysisKey(target, id), record);
      if (record.caseId) void refresh(['case', record.caseId, 'activity']);
    },
    // A failed run is stored too; show its reason instead of the old result.
    onError: () => refresh(analysisKey(target, id)),
  });

// --- Notifications -------------------------------------------------------

export const useNotices = () =>
  useQuery({
    queryKey: ['notices'],
    queryFn: async () => (await api<{ notifications: Notice[] }>('/api/notifications')).notifications,
    refetchInterval: 30_000,
  });

export const useReadNotice = () =>
  useMutation({
    mutationFn: (id: string | 'all') =>
      api(id === 'all' ? '/api/notifications/read-all' : `/api/notifications/${id}/read`, { method: 'POST' }),
    onSuccess: () => refresh(['notices']),
  });

// --- Speech and text recognition ------------------------------------------

export interface TranscribeInput {
  audio: File;
  provider: string;
  language: string;
  speakers?: string;
  /** Off for short live pieces: voices can only be compared across a whole recording. */
  diarize: boolean;
}

export const transcribe = ({ audio, provider, language, speakers, diarize }: TranscribeInput) =>
  api<Transcript>('/api/asr/transcribe', {
    method: 'POST',
    body: formOf({ audio, provider, language, speakers, diarize: String(diarize) }),
  });

export const recognize = async (file: File, lang: string): Promise<OcrPage[]> =>
  (await api<{ pages: OcrPage[] }>('/api/ocr/process', { method: 'POST', body: formOf({ file, lang }) })).pages;

/** The whole article, word for word from lex.uz. "FK:735" */
export const useArticle = (id: string | null | undefined, enabled: boolean) =>
  useQuery({
    queryKey: ['article', id],
    queryFn: () => api<Article>(`/api/laws/${id!.split(':').map(encodeURIComponent).join('/')}`),
    enabled: enabled && !!id,
    staleTime: Infinity,
  });

/** Which optional services are down. The app works without them, so failures stay quiet. */
export const useServices = () =>
  useQuery({
    queryKey: ['services'],
    queryFn: async () => {
      const [database, speech, ocr] = await Promise.allSettled([
        api('/api/health/ready'),
        api('/api/asr/local/health'),
        api<{ real_engine: boolean }>('/api/ocr/engine'),
      ]);
      return {
        database: database.status === 'fulfilled',
        speech: speech.status === 'fulfilled',
        ocr: ocr.status === 'fulfilled' && ocr.value.real_engine,
      };
    },
    refetchInterval: 60_000,
  });
