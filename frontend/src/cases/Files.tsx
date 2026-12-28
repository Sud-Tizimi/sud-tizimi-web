import { useState } from 'react';
import { Download, FileText, FolderOpen, Image, Loader2, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { apiBlob } from '@/api/client';
import { uploadDoc, useDeleteDoc } from '@/api/queries';
import type { Case, Doc } from '@/api/types';
import { useMe } from '@/auth/session';
import { useWhen } from '@/i18n';
import { errorKey } from '@/lib/errors';
import { can } from '@/lib/rules';
import { fileSize, saveFile } from '@/lib/text';
import { Bones, Button, Dialog, DropZone, Empty, IconButton, toast, toastError } from '@/ui';
import { isScan } from './Conclusion';

const ACCEPT = '.pdf,.docx,.jpg,.jpeg,.png';
const MAX_BYTES = 25 * 1024 * 1024;
/** Below this the type is a guess and a person should check it. */
const SURE = 60;

export const download = (doc: Doc) =>
  apiBlob(`/api/documents/${doc.id}/download`).then((blob) => saveFile(blob, doc.fileName)).catch(toastError);

interface Upload {
  id: number;
  name: string;
  error?: string;
}
let uploadId = 0;

export function UploadZone({ caseId, slim, onDone, onBusy }: { caseId: string | null; slim?: boolean; onDone?: (doc: Doc) => void; onBusy?: (busy: boolean) => void }) {
  const { t } = useTranslation();
  const [uploads, setUploads] = useState<Upload[]>([]);
  const busy = uploads.some((u) => !u.error);

  const send = async (files: File[]) => {
    const batch = files.map((file) => {
      const allowed = ACCEPT.split(',').some((ext) => file.name.toLowerCase().endsWith(ext));
      const error = !allowed ? 'error.fileType' : file.size > MAX_BYTES ? 'error.tooLarge' : undefined;
      return { file, id: (uploadId += 1), name: file.name, error };
    });
    setUploads(batch.map(({ id, name, error }) => ({ id, name, error })));
    onBusy?.(true);
    // One at a time: the first file also moves the case out of draft.
    for (const { file, id, error } of batch) {
      if (error) {
        toast(error, true, file.name);
        continue;
      }
      try {
        const doc = await uploadDoc(file, caseId);
        setUploads((all) => all.filter((u) => u.id !== id));
        onDone?.(doc);
      } catch (e) {
        setUploads((all) => all.map((u) => (u.id === id ? { ...u, error: errorKey(e) } : u)));
        toast(errorKey(e), true, file.name);
      }
    }
    onBusy?.(false);
  };
  return (
    <div className="uploads">
      <DropZone accept={ACCEPT} multiple slim={slim} disabled={busy} title={t('files.drop')} hint={t('files.dropHint')} onFiles={(files) => void send(files)} />
      {uploads.map((u) => (
        <p key={u.id} className={u.error ? 'bad' : ''} role={u.error ? 'alert' : 'status'}>
          {!u.error && <Loader2 size={17} className="spin" />}
          <span className="cut">{u.name}</span>
          <small>{t(u.error ?? 'files.uploading')}</small>
        </p>
      ))}
    </div>
  );
}

export function Files({ item, docs, openId, onOpen }: { item: Case; docs?: Doc[]; openId?: string; onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  const me = useMe();
  const when = useWhen();
  const remove = useDeleteDoc();
  const [target, setTarget] = useState<Doc | null>(null);
  const canUpload = can.changeFiles(item, me);
  if (!docs) return <Bones />;
  return (
    <div className="files">
      {canUpload && <UploadZone caseId={item.id} slim={docs.length > 0} />}
      {!docs.length && !canUpload && <Empty icon={FolderOpen} title={t('files.empty')} />}
      <ul className="list">
        {docs.map((doc) => (
          <li key={doc.id} className="file-row" aria-current={doc.id === openId || undefined}>
            <button type="button" onClick={() => onOpen(doc.id)}>
              {isScan(doc) ? <Image size={22} /> : <FileText size={22} />}
              <span>
                <b className="cut">{doc.fileName}</b>
                <small>{t(`type.${doc.detectedType}`)}{doc.aiConfidence < SURE && ` (${t('files.guess')})`}, {fileSize(doc.size)}</small>
              </span>
              <small className="by">{doc.uploaderName}, {when(doc.uploadedAt, false)}</small>
            </button>
            <IconButton icon={Download} label={t('files.download')} onClick={() => void download(doc)} />
            {can.changeDoc(doc, item, me) && <IconButton icon={Trash2} label={t('files.delete')} onClick={() => setTarget(doc)} />}
          </li>
        ))}
      </ul>
      <DeleteDoc doc={target} onClose={() => setTarget(null)} busy={remove.isPending} onConfirm={(doc) => remove.mutate(doc, { onSuccess: () => { setTarget(null); toast('files.deleted'); }, onError: toastError })} />
    </div>
  );
}

export function DeleteDoc({ doc, busy, onClose, onConfirm }: { doc: Doc | null; busy: boolean; onClose: () => void; onConfirm: (doc: Doc) => void }) {
  const { t } = useTranslation();
  return (
    <Dialog
      open={!!doc}
      title={t('files.deleteTitle')}
      text={doc ? t('files.deleteText', { name: doc.fileName }) : ''}
      onClose={onClose}
      actions={
        <>
          <Button kind="quiet" onClick={onClose}>{t('common.cancel')}</Button>
          <Button kind="bad" busy={busy} onClick={() => doc && onConfirm(doc)}>{t('files.delete')}</Button>
        </>
      }
    />
  );
}
