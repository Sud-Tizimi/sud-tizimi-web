import { ApiError } from '@/api/client';

/** Translation key that tells the person what went wrong and what to do. */
export function errorKey(error: unknown): string {
  if (!(error instanceof ApiError)) return 'error.network';
  const { status, detail } = error;
  if (detail === 'invalid_credentials') return 'error.credentials';
  if (detail === 'email_taken') return 'error.emailTaken';
  if (detail === 'case_number_taken') return 'error.numberTaken';
  if (detail === 'case_was_submitted') return 'error.wasSubmitted';
  if (detail === 'audio_empty') return 'hearing.noSpeech';
  if (detail === 'ocr_language_missing') return 'error.scanLanguage';
  if (detail.startsWith('case_locked')) return 'error.locked';
  if (detail.startsWith('file_too_large') || status === 413) return 'error.tooLarge';
  if (status === 410 || detail === 'file_missing' || detail.endsWith('all_documents_failed')) return 'error.noFile';
  if (detail === 'file_unreadable') return 'error.unreadable';
  if (detail.endsWith('_api_key_missing')) return 'error.noKey';
  if (detail.startsWith('asr_') || detail.includes('_unavailable:')) return 'error.speechDown';
  if (status === 404) return 'error.notFound';
  return 'error.failed';
}
