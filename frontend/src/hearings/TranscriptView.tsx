import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Download, FolderInput, MessagesSquare, Pencil, Play, Trash2, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { apiBlob } from '@/api/client';
import { uploadDoc, useCases } from '@/api/queries';
import type { Doc, Segment } from '@/api/types';
import { useMe } from '@/auth/session';
import { errorKey } from '@/lib/errors';
import { can } from '@/lib/rules';
import { clock, saveFile, toSeconds } from '@/lib/text';
import { Button, Dialog, Field, toastError } from '@/ui';

interface Props {
  segments: Segment[];
  audio: File | null;
  busy: boolean;
  onChange: (segments: Segment[]) => void;
  onSaved: () => void;
  /** Re-reads the whole recording so one person keeps one name throughout. */
  onUnify?: () => void;
  onClear: () => void;
}

/** Below this a word is marked for checking. */
const UNSURE = 0.7;
const textOf = (s: Segment) => s.text || s.words.map((w) => w.word).join(' ');

const makeDocx = async (segments: Segment[]) => {
  const blob = await apiBlob('/api/asr/export/docx', {
    method: 'POST',
    body: { segments: segments.map((s) => ({ speaker: s.speaker, time: clock(toSeconds(s.start)), text: textOf(s), overlap: !!s.overlap })), meta: {} },
  });
  const day = new Date().toLocaleDateString('sv');
  return new File([blob], `Majlis_bayonnomasi_${day}.docx`, { type: blob.type });
};

export function TranscriptView({ segments, audio, busy, onChange, onSaved, onUnify, onClear }: Props) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [filed, setFiled] = useState<Doc | null>(null);
  const player = useRef<HTMLAudioElement>(null);
  const list = useRef<HTMLOListElement>(null);
  const [url, setUrl] = useState<string>();
  const [now, setNow] = useState(-1);

  useEffect(() => {
    if (!audio) return setUrl(undefined);
    const next = URL.createObjectURL(audio);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [audio]);

  const speakers = useMemo(() => [...new Set(segments.map((s) => s.speaker))], [segments]);
  // The first "Speaker N" nobody has yet, for a voice not in the list.
  const nextSpeaker = useMemo(() => {
    let n = speakers.length;
    let name: string;
    do name = t('transcript.speaker', { n: ++n }); while (speakers.includes(name));
    return name;
  }, [speakers, t]);
  const patch = (index: number, change: Partial<Segment>) => {
    setFiled(null);
    onChange(segments.map((s, i) => (i === index ? { ...s, ...change } : s)));
  };
  const rename = (from: string, to: string) => {
    setFiled(null);
    onChange(segments.map((s) => (s.speaker === from ? { ...s, speaker: to } : s)));
  };
  const playFrom = (stamp: string) => {
    if (!player.current || !url) return;
    player.current.currentTime = toSeconds(stamp);
    void player.current.play();
  };

  // A little earlier, to hear who was talking before.
  const playOverlap = (stamp: string) => playFrom(String(Math.max(0, toSeconds(stamp) - 1)));
  // One interruption marks the phrases on both sides of it.
  const unchecked = new Set(segments.map((s) => s.overlap).filter(Boolean)).size;
  const checkOverlap = (stamp: string) => {
    setFiled(null);
    onChange(segments.map((s) => (s.overlap === stamp ? { ...s, overlap: null } : s)));
  };
  const showUnchecked = () => list.current?.querySelector('.overlap')?.scrollIntoView({ block: 'center', behavior: 'smooth' });

  return (
    <section className="transcript">
      <div className="toolbar">
        <h2>{t('transcript.title')}</h2>
        <span className="end" />
        <Button kind="quiet" small icon={Pencil} aria-pressed={editing} disabled={busy} onClick={() => setEditing(!editing)}>{t(editing ? 'transcript.finish' : 'transcript.edit')}</Button>
        {onUnify && <Button kind="quiet" small icon={Users} disabled={busy} title={t('transcript.unifyHint')} onClick={onUnify}>{t('transcript.unify')}</Button>}
        <Button kind="quiet" small icon={Download} disabled={busy} onClick={() => void makeDocx(segments).then((f) => saveFile(f, f.name)).catch(toastError)}>Word</Button>
        <Button kind="quiet" small icon={Trash2} disabled={busy} onClick={onClear}>{t('transcript.clear')}</Button>
        <Button kind="main" small icon={FolderInput} disabled={busy} onClick={() => setSaving(true)}>{t('transcript.save')}</Button>
      </div>
      {filed && <p className="note ok" role="status"><span>{t('transcript.saved')}</span><Link className="btn soft small" to={`/cases/${filed.caseId}?tab=files&doc=${filed.id}`}>{t('transcript.open')}</Link></p>}
      {editing && (
        <div className="speakers">
          {/* The analysis tells the parties apart by these words. */}
          <datalist id="voices">{t('transcript.voices').split(', ').map((v) => <option key={v} value={v} />)}</datalist>
          {speakers.map((name, i) => (
            <Field key={i} label={t('transcript.speaker', { n: i + 1 })}>
              <input className="input small" list="voices" defaultValue={name} onBlur={(e) => { const to = e.target.value.trim(); if (to && to !== name) rename(name, to); }} />
            </Field>
          ))}
        </div>
      )}
      {url && !busy && <audio ref={player} src={url} controls onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} onEnded={() => setNow(-1)} />}
      {unchecked > 0 && !busy && (
        <div className="note" role="status">
          <MessagesSquare size={18} />
          <span>{t('transcript.overlaps', { count: unchecked })}</span>
          <Button small onClick={showUnchecked}>{t('transcript.show')}</Button>
        </div>
      )}
      <ol ref={list}>
        {segments.map((s, i) => (
          <li key={`${s.start}-${i}`} className={now >= toSeconds(s.start) && now < toSeconds(s.end) ? 'now' : ''}>
            <div>
              {s.speaker && <b style={{ '--hue': (speakers.indexOf(s.speaker) * 67 + 215) % 360 } as React.CSSProperties}>{s.speaker}</b>}
              <button type="button" className="num" disabled={!url || busy} title={t('transcript.play')} onClick={() => playFrom(s.start)}>{clock(toSeconds(s.start))}</button>
            </div>
            {editing ? (
              <div className="phrase">
                <select className="input small" aria-label={t('transcript.who')} value={s.speaker} onChange={(e) => patch(i, { speaker: e.target.value })}>
                  {speakers.map((name) => <option key={name}>{name}</option>)}
                  <option>{nextSpeaker}</option>
                </select>
                <textarea className="input" aria-label={s.speaker} value={textOf(s)} onChange={(e) => patch(i, { text: e.target.value, words: [] })} />
              </div>
            ) : (
              <p>
                {s.words.length
                  ? s.words.map((w, k) => <span key={k}><span className={w.confidence < UNSURE || (w.overlap && s.overlap) ? 'unsure' : ''} title={w.confidence < UNSURE ? t('transcript.unsure', { percent: Math.round(w.confidence * 100) }) : undefined} onClick={() => playFrom(w.start)}>{w.word}</span> </span>)
                  : s.text}
              </p>
            )}
            {s.overlap && (
              <p className="overlap">
                <MessagesSquare size={16} />
                <span>{t('transcript.overlap')}</span>
                <Button kind="quiet" small icon={Play} disabled={!url || busy} onClick={() => playOverlap(s.overlap!)}>{t('transcript.listen')}</Button>
                <Button kind="quiet" small icon={Check} disabled={busy} onClick={() => checkOverlap(s.overlap!)}>{t('transcript.checked')}</Button>
              </p>
            )}
          </li>
        ))}
      </ol>
      <SaveToCase open={saving} segments={segments} onClose={() => setSaving(false)} onDone={(doc) => { setSaving(false); setFiled(doc); onSaved(); }} />
    </section>
  );
}

function SaveToCase({ open, segments, onClose, onDone }: { open: boolean; segments: Segment[]; onClose: () => void; onDone: (doc: Doc) => void }) {
  const { t } = useTranslation();
  const me = useMe();
  const { data: cases = [] } = useCases();
  const options = cases.filter((c) => can.changeFiles(c, me));
  const [caseId, setCaseId] = useState('');
  const save = useMutation({ mutationFn: async () => uploadDoc(await makeDocx(segments), caseId), onSuccess: onDone });
  return (
    <Dialog
      open={open}
      title={t('transcript.saveTitle')}
      text={t(options.length ? 'transcript.saveText' : 'transcript.noCases')}
      onClose={onClose}
      actions={
        <>
          <Button kind="quiet" onClick={onClose}>{t('common.cancel')}</Button>
          <Button kind="main" disabled={!caseId} busy={save.isPending} onClick={() => save.mutate()}>{t('common.save')}</Button>
        </>
      }
    >
      {options.length > 0 && (
        <Field label={t('transcript.case')} error={save.isError ? t(errorKey(save.error)) : null}>
          <select className="input" value={caseId} onChange={(e) => setCaseId(e.target.value)}>
            <option value="" disabled>{t('transcript.chooseCase')}</option>
            {options.map((c) => <option key={c.id} value={c.id}>{c.citizenName}, {c.caseNumber}</option>)}
          </select>
        </Field>
      )}
    </Dialog>
  );
}
