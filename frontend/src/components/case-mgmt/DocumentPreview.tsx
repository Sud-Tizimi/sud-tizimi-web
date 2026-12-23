import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { FileText, FileX, Download, Eye, Sparkles, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { documentErrorKey } from '@/lib/documentErrors';
import { downloadDocument } from '@/lib/download';
import { isEnabled } from '@/lib/featureFlags';
import { useAnalyzeDocument, useDocumentFile, useDocumentText } from '@/hooks/queries';
import type { CaseDocument } from '@/types/domain';

interface Props {
  document: CaseDocument | null;
  /** Lets the "Analyze" mutation refresh the case-level AI panel. */
  caseId?: string | null;
}

export function DocumentPreview({ document, caseId }: Props) {
  const { t } = useTranslation();
  const analyzeMut = useAnalyzeDocument();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setError(null), [document?.id]);

  if (!document) {
    return (
      <div className="h-full flex flex-col items-center justify-center text-center py-16 px-6 rounded-md border border-dashed border-outline-soft bg-surface-container-low">
        <div className="h-12 w-12 rounded-full bg-primary-50 text-primary-500 inline-flex items-center justify-center mb-3">
          <Eye className="h-5 w-5" />
        </div>
        <p className="text-title-lg text-ink mb-1">
          {t('caseMgmt.detail.documents.previewEmpty')}
        </p>
        <p className="text-body-md text-ink-muted max-w-sm">
          {t('caseMgmt.detail.documents.previewPlaceholder')}
        </p>
      </div>
    );
  }

  const fail = (e: unknown) => setError(t(documentErrorKey(e)));

  return (
    <div className="flex flex-col h-full">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-outline-soft bg-white">
        <div className="flex items-center gap-3 min-w-0">
          <div className="h-8 w-8 rounded-md bg-primary-50 text-primary-500 inline-flex items-center justify-center shrink-0">
            <FileText className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-body-md font-medium text-ink truncate">{document.fileName}</p>
            <p className="text-caption font-mono text-ink-muted">
              {document.fileType.toUpperCase()} · {t(`documentType.${document.detectedType}`)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            leftIcon={<Download className="h-4 w-4" />}
            onClick={() => {
              setError(null);
              downloadDocument(document.id, document.fileName).catch(fail);
            }}
          >
            {t('documents.action.download')}
          </Button>
          {isEnabled('aiAnalysis') && (
            <Button
              size="sm"
              variant="secondary"
              leftIcon={
                analyzeMut.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Sparkles className="h-4 w-4" />
                )
              }
              disabled={analyzeMut.isPending}
              onClick={() => {
                setError(null);
                analyzeMut.mutate(
                  { documentId: document.id, caseId: caseId ?? null },
                  { onError: fail },
                );
              }}
            >
              {t('aiAnalysis.buttonShort')}
            </Button>
          )}
        </div>
      </div>

      {error && (
        <p role="alert" className="px-4 py-2 text-body-md text-error bg-red-50 border-b border-red-200">
          {error}
        </p>
      )}

      <div className="flex-1 min-h-0 flex flex-col bg-surface-container-low">
        <PreviewSurface key={document.id} doc={document} />
      </div>
    </div>
  );
}

function PreviewSurface({ doc }: { doc: CaseDocument }) {
  const { t } = useTranslation();
  const isDocx = doc.fileType === 'docx';
  const file = useDocumentFile(doc.id, !isDocx);
  const text = useDocumentText(doc.id, isDocx);
  const url = useObjectUrl(file.data);

  const error = isDocx ? text.error : file.error;
  if (error) {
    return (
      <Message icon={<FileX className="h-8 w-8" />}>{t(documentErrorKey(error))}</Message>
    );
  }
  if (isDocx ? text.isLoading : !url) {
    return (
      <Message icon={<Loader2 className="h-6 w-6 animate-spin" />}>{t('common.loading')}</Message>
    );
  }
  if (isDocx) {
    return (
      <div className="flex-1 overflow-auto p-6">
        <article className="mx-auto max-w-3xl bg-white border border-outline-soft rounded-md p-10 text-body-lg text-ink whitespace-pre-wrap break-words">
          {text.data || t('caseMgmt.detail.documents.previewUnsupported')}
        </article>
      </div>
    );
  }
  if (doc.fileType === 'pdf') {
    return <iframe src={url!} title={doc.fileName} className="flex-1 w-full border-0" />;
  }
  return (
    <div className="flex-1 overflow-auto p-6">
      <img
        src={url!}
        alt={doc.fileName}
        className="mx-auto max-w-full bg-white border border-outline-soft rounded-md"
      />
    </div>
  );
}

function Message({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex-1 flex flex-col items-center justify-center gap-3 p-6 text-center text-ink-muted">
      {icon}
      <p className="text-body-md max-w-sm">{children}</p>
    </div>
  );
}

function useObjectUrl(blob: Blob | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob) return;
    const next = URL.createObjectURL(blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  return url;
}
