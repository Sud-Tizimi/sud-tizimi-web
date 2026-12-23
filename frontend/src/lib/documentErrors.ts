import { ApiError } from '@/lib/api';

/** Translation key for a failed document or case-analysis request. */
export function documentErrorKey(error: unknown): string {
  if (!(error instanceof ApiError)) return 'auth.login.networkError';
  if (error.detail.startsWith('case_locked')) return 'documents.errors.locked';
  if (error.status === 410 || error.detail === 'file_missing' || error.detail.endsWith('all_documents_failed')) {
    return 'documents.errors.noFile';
  }
  return 'documents.errors.failed';
}
