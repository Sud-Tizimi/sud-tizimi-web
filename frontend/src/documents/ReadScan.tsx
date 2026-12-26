import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Check, Copy, Download, RotateCcw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { recognize } from '@/api/queries';
import { errorKey } from '@/lib/errors';
import { saveFile } from '@/lib/text';
import { Bones, Button, DropZone } from '@/ui';

const ACCEPT = '.pdf,.png,.jpg,.jpeg,.webp,.docx,.xlsx,.pptx,.txt,.rtf';
const MAX_BYTES = 50 * 1024 * 1024;

/** Text out of a photo or scan, without storing anything. */
export function ReadScan() {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [copied, setCopied] = useState(false);
  const [lang, setLang] = useState('uzb+uzb_cyrl+rus+eng');
  const read = useMutation({ mutationFn: (next: File) => recognize(next, lang) });

  const pages = read.data ?? [];
  const text = pages.map((p) => p.text).filter(Boolean).join('\n\n');
  const confidence = pages.length ? Math.round((pages.reduce((sum, p) => sum + p.confidence, 0) / pages.length) * 100) : 0;
  const tooLarge = !!file && file.size > MAX_BYTES;
  const take = ([next]: File[]) => {
    setFile(next);
    read.reset();
    if (next.size <= MAX_BYTES) read.mutate(next);
  };
  return (
    <>
      <header className="band">
        <h1>{t('scan.title')}</h1>
        <p>{t('scan.hint')}</p>
      </header>
      <div className="wrap scan">
        {!read.isPending && !read.isSuccess && (
          <>
            <div className="toolbar">
              <select className="input small" aria-label={t('scan.language')} value={lang} onChange={(e) => setLang(e.target.value)}>
                <option value="uzb+uzb_cyrl+rus+eng">{t('scan.anyLanguage')}</option>
                <option value="uzb+uzb_cyrl">{t('speech.Uzbek')}</option>
                <option value="rus">{t('speech.Russian')}</option>
                <option value="eng">{t('speech.English')}</option>
              </select>
            </div>
            <DropZone accept={ACCEPT} title={t('scan.drop')} hint={t('scan.dropHint')} onFiles={take} />
          </>
        )}
        {(read.isError || tooLarge) && <p className="note bad" role="alert" style={{ marginTop: 14 }}>{t(tooLarge ? 'error.tooLarge' : errorKey(read.error))}</p>}
        {read.isPending && <div role="status"><p className="working">{t('scan.working', { name: file?.name })}</p><Bones rows={6} height={20} /></div>}
        {read.isSuccess && (
          <>
            <div className="toolbar">
              <h2 className="cut">{file?.name}</h2>
              <span className="end" />
              <Button kind="quiet" small icon={RotateCcw} onClick={() => { read.reset(); setFile(null); }}>{t('scan.another')}</Button>
              <Button kind="quiet" small icon={Download} disabled={!text} onClick={() => saveFile(new Blob([text], { type: 'text/plain;charset=utf-8' }), `${file?.name.replace(/\.[^.]+$/, '')}.txt`)}>TXT</Button>
              <Button kind="main" small icon={copied ? Check : Copy} disabled={!text} onClick={() => void navigator.clipboard.writeText(text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1600); })}>{t(copied ? 'scan.copied' : 'scan.copy')}</Button>
            </div>
            {text ? <><p className="fine" style={{ marginTop: 0 }}>{t('scan.confidence', { percent: confidence })}</p><article>{text}</article></> : <p className="note">{t('doc.noText')}</p>}
          </>
        )}
      </div>
    </>
  );
}
