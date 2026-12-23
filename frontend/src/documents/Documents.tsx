import { useState } from 'react';
import { Download, FileText, FolderOpen, Image, MoreHorizontal, FolderInput, FolderMinus, ScanSearch, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router-dom';
import { useCases, useDeleteDoc, useDocs, useMoveDoc } from '@/api/queries';
import type { Doc } from '@/api/types';
import { useMe } from '@/auth/session';
import { DeleteDoc, download, UploadZone } from '@/cases/Files';
import { isScan } from '@/cases/Conclusion';
import { useWhen } from '@/i18n';
import { errorKey } from '@/lib/errors';
import { can } from '@/lib/rules';
import { useNarrowRail } from '@/shell/layout';
import { Bones, Button, Dialog, Empty, Field, Menu, SearchBox, Segments, toast, toastError } from '@/ui';
import { DocPane } from './DocPane';

const CATEGORIES = ['procedural', 'participant', 'evidence', 'court'];

export function Documents() {
  const { t } = useTranslation();
  const when = useWhen();
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const scope = me.role === 'judge' && params.get('scope') !== 'mine' ? 'all' : 'mine';
  const { data: docs, isError, error, refetch } = useDocs(scope);
  const { data: cases = [] } = useCases();
  const remove = useDeleteDoc();
  const move = useMoveDoc();
  const [deleting, setDeleting] = useState<Doc | null>(null);
  const [filing, setFiling] = useState<Doc | null>(null);
  const [target, setTarget] = useState('');

  const search = params.get('q') ?? '';
  const category = params.get('category') ?? '';
  const place = params.get('place') ?? '';
  const open = docs?.find((d) => d.id === params.get('doc'));
  useNarrowRail(!!open);

  const patch = (key: string, value: string | null, transition = false) => {
    const p = new URLSearchParams(params);
    if (value) p.set(key, value);
    else p.delete(key);
    setParams(p, { replace: !transition, viewTransition: transition, preventScrollReset: true });
  };
  const openDoc = (id: string | null) => patch('doc', id, !id || !open);
  const caseOf = (doc: Doc) => cases.find((c) => c.id === doc.caseId);
  const shown = (docs ?? []).filter(
    (d) =>
      (!category || d.category === category) &&
      (!place || (place === 'free') === !d.caseId) &&
      `${d.fileName} ${caseOf(d)?.citizenName ?? ''}`.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const targets = cases.filter((c) => can.changeFiles(c, me));

  return (
    <>
      <header className="band">
        <h1>{t('docs.title')}</h1>
        <p>{t('docs.hint')}</p>
        <div className="row" style={{ marginTop: 18 }}>
          <Link className="btn glass" to="/documents/scan"><ScanSearch size={18} />{t('scan.title')}</Link>
        </div>
      </header>
      <div className={`work ${open ? 'reading' : ''}`}>
        <div className="left">
          <div className="files"><UploadZone caseId={null} slim onDone={() => toast('docs.uploaded')} /></div>
          <div className="toolbar" style={{ paddingTop: 4 }}>
            <SearchBox className="small" placeholder={t('docs.search')} value={search} onChange={(e) => patch('q', e.target.value)} />
            <select className="input small" aria-label={t('docs.category')} value={category} onChange={(e) => patch('category', e.target.value)}>
              <option value="">{t('docs.allCategories')}</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{t(`group.${c}`)}</option>)}
            </select>
            <select className="input small" aria-label={t('docs.place')} value={place} onChange={(e) => patch('place', e.target.value)}>
              <option value="">{t('docs.anywhere')}</option>
              <option value="case">{t('docs.inCase')}</option>
              <option value="free">{t('docs.free')}</option>
            </select>
            {me.role === 'judge' && (
              <Segments label={t('docs.scope')} value={scope} onChange={(s) => patch('scope', s === 'mine' ? 'mine' : null)} options={[{ id: 'all', label: t('docs.myCases') }, { id: 'mine', label: t('docs.myUploads') }]} />
            )}
          </div>
          {isError ? (
            <Empty icon={FolderOpen} title={t(errorKey(error))}><Button onClick={() => void refetch()}>{t('common.retry')}</Button></Empty>
          ) : !docs ? <Bones /> : !shown.length ? (
            <Empty icon={FolderOpen} title={t(docs.length ? 'docs.nothingFound' : 'docs.empty')} />
          ) : (
            <ul className="list">
              {shown.map((doc) => {
                const parent = caseOf(doc);
                const mayChange = can.changeDoc(doc, parent, me);
                return (
                  <li key={doc.id} className="file-row" aria-current={doc.id === open?.id || undefined}>
                    <button type="button" onClick={() => openDoc(doc.id === open?.id ? null : doc.id)}>
                      {isScan(doc) ? <Image size={22} /> : <FileText size={22} />}
                      <span>
                        <b className="cut">{doc.fileName}</b>
                        <small className="cut">{t(`type.${doc.detectedType}`)}, {parent ? parent.citizenName : t('docs.free')}</small>
                      </span>
                      <small className="by">{when(doc.uploadedAt, false)}</small>
                    </button>
                    <Menu
                      label={t('case.more')}
                      icon={MoreHorizontal}
                      items={[
                        { label: t('files.download'), icon: Download, onSelect: () => void download(doc) },
                        ...(mayChange && targets.length ? [{ label: t(doc.caseId ? 'docs.moveTo' : 'docs.attach'), icon: FolderInput, onSelect: () => { setTarget(''); setFiling(doc); } }] : []),
                        ...(mayChange && doc.caseId ? [{ label: t('docs.detach'), icon: FolderMinus, onSelect: () => move.mutate({ doc, caseId: null }, { onSuccess: () => toast('docs.detached'), onError: toastError }) }] : []),
                        ...(mayChange ? [{ label: t('files.delete'), icon: Trash2, bad: true, onSelect: () => setDeleting(doc) }] : []),
                      ]}
                    />
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        {open && <DocPane key={open.id} doc={open} onDoc={openDoc} />}
      </div>
      <DeleteDoc doc={deleting} busy={remove.isPending} onClose={() => setDeleting(null)} onConfirm={(doc) => remove.mutate(doc, { onSuccess: () => { setDeleting(null); toast('files.deleted'); }, onError: toastError })} />
      <Dialog
        open={!!filing}
        title={t('docs.attach')}
        text={filing?.fileName}
        onClose={() => setFiling(null)}
        actions={
          <>
            <Button kind="quiet" onClick={() => setFiling(null)}>{t('common.cancel')}</Button>
            <Button kind="main" disabled={!target} busy={move.isPending} onClick={() => filing && move.mutate({ doc: filing, caseId: target }, { onSuccess: () => { setFiling(null); toast('docs.attached'); }, onError: toastError })}>{t('common.save')}</Button>
          </>
        }
      >
        <Field label={t('transcript.case')}>
          <select className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="" disabled>{t('transcript.chooseCase')}</option>
            {targets.filter((c) => c.id !== filing?.caseId).map((c) => <option key={c.id} value={c.id}>{c.citizenName}, {c.caseNumber}</option>)}
          </select>
        </Field>
      </Dialog>
    </>
  );
}
