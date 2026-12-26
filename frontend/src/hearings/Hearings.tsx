import { useCallback, useEffect, useRef, useState } from 'react';
import { AudioLines, Loader2, Mic, Pause, Play, Square, Users } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useBlocker } from 'react-router-dom';
import { transcribe, useServices } from '@/api/queries';
import type { Segment } from '@/api/types';
import { errorKey } from '@/lib/errors';
import { clock } from '@/lib/text';
import { Button, Dialog, DropZone, Field, Segments } from '@/ui';
import { HearingRecorder, microphoneErrorKey, shift } from './recorder';
import type { Piece } from './recorder';
import { TranscriptView } from './TranscriptView';

type Mode = 'live' | 'file';
type Provider = 'local' | 'openrouter' | 'aistudio';
const LANGUAGES = ['Uzbek', 'UzbekCyrillic', 'Russian', 'English'];
/** The local model reads faster than people speak; cloud ones are paid per request. */
const PIECE_SECONDS: Record<Provider, number> = { local: 8, openrouter: 30, aistudio: 30 };

export function Hearings() {
  const { t, i18n } = useTranslation();
  const services = useServices().data;
  const [mode, setMode] = useState<Mode>('live');
  const [language, setLanguage] = useState(i18n.language === 'ru' ? 'Russian' : 'Uzbek');
  const [people, setPeople] = useState('');
  // Audio leaves the building only when a person chooses that, never because something is down.
  const [provider, setProvider] = useState<Provider>('local');
  const localDown = provider === 'local' && !!services && !services.speech;

  const [recorder, setRecorder] = useState<HearingRecorder | null>(null);
  const [paused, setPaused] = useState(false);
  const [starting, setStarting] = useState(false);
  const [pending, setPending] = useState(0);
  const [missed, setMissed] = useState(0);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [audio, setAudio] = useState<File | null>(null);
  const [saved, setSaved] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lost, setLost] = useState(false);
  /** What to do once the person agrees to lose the unsaved recording. */
  const [losing, setLosing] = useState<(() => void) | null>(null);

  const settings = useRef({ provider, language, speakers: people });
  settings.current = { provider, language, speakers: people };
  const whole = useRef(false); // the full recording has been read, late pieces are old news
  const active = useRef<HearingRecorder | null>(null);
  const here = useRef(true);
  useEffect(() => {
    here.current = true;
    return () => { here.current = false; active.current?.release(); };
  }, []);

  const withVoices = useCallback(
    (all: Segment[]) => all.map((s) => (s.speaker ? s : { ...s, speaker: t('transcript.speaker', { n: 1 }) })),
    [t],
  );
  const recognise = useCallback(async ({ file, offset }: Piece, replace = false) => {
    setPending((n) => n + 1);
    try {
      const named = replace || settings.current.provider !== 'local';
      const found = shift(await transcribe({ audio: file, diarize: named, ...settings.current }), offset).map((s) => ({
        ...s,
        // Who speaks is only known from the whole recording. Services answer "Speaker 2" or "SPEAKER_01"; show the reader's own language.
        speaker: named ? s.speaker.replace(/^speaker[ _-]*0*(\d+)$/i, (_, n: string) => t('transcript.speaker', { n })) : '',
      }));
      if (replace) whole.current = true;
      else if (whole.current) return;
      if (replace && !found.length) {
        // Silence, or nothing the model understands: what is on the screen is still worth more.
        setSegments(withVoices);
        setError('hearing.noSpeech');
        return;
      }
      // Pieces may come back out of order.
      setSegments((all) => (replace ? found : [...all, ...found].sort((a, b) => Number(a.start) - Number(b.start))));
      if (found.length) setSaved(false);
      setError(null);
    } catch (e) {
      setMissed((n) => n + 1);
      setError(errorKey(e));
      // Nobody will tell the voices apart now, so the reader does it by hand.
      if (replace) setSegments(withVoices);
    } finally {
      setPending((n) => n - 1);
    }
  }, [t, withVoices]);

  const reset = () => {
    whole.current = false;
    setSegments([]);
    setMissed(0);
    setError(null);
    setLost(false);
    setSaved(true);
    setAudio(null);
  };
  /** The recording lives only in this page, so nothing throws it away unasked. */
  const unlessUnsaved = (action: () => void) => (saved ? action() : setLosing(() => action));
  const start = async () => {
    setStarting(true);
    try {
      const next = await HearingRecorder.start(
        PIECE_SECONDS[provider] * 1000,
        (piece) => void recognise(piece),
        () => { setLost(true); void stop(next); },
      );
      if (!here.current) return next.release(); // left the page while the browser was asking
      reset();
      active.current = next;
      setPaused(false);
      setRecorder(next);
    } catch (e) {
      setError(microphoneErrorKey(e));
    } finally {
      setStarting(false);
    }
  };
  const stop = async (from: HearingRecorder) => {
    if (active.current !== from) return;
    setRecorder(null);
    active.current = null;
    const file = await from.stop();
    setAudio(file);
    setSaved(false);
    // Pieces cut words in half. Reading it all again takes the local model seconds.
    if (provider === 'local') void recognise({ file, offset: 0 }, true);
  };
  const togglePause = (current: HearingRecorder) => {
    if (paused) current.resume();
    else current.pause();
    setPaused(!paused);
  };
  const readFile = (file: File) => {
    reset();
    setAudio(file);
    void recognise({ file, offset: 0 }, true);
  };

  /** Reads everything again knowing how many people spoke. */
  const readFor = (count: string) => {
    if (!audio) return;
    setPeople(count);
    settings.current = { ...settings.current, speakers: count };
    setMissed(0);
    void recognise({ file: audio, offset: 0 }, true);
  };
  const oneVoice = !people && segments.length >= 3 && new Set(segments.map((s) => s.speaker)).size === 1 && !!segments[0].speaker;

  const atRisk = !!recorder || !saved;
  const blocker = useBlocker(({ currentLocation, nextLocation }) => atRisk && currentLocation.pathname !== nextLocation.pathname);
  useEffect(() => {
    if (!atRisk) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [atRisk]);

  const busy = !!recorder || pending > 0;
  return (
    <>
      <header className={`band stage ${recorder ? 'live' : ''}`}>
        <div className="stage-text">
          <h1>{recorder ? <Timer recorder={recorder} /> : t('hearing.title')}</h1>
          <p role={recorder ? 'status' : undefined}>{t(!recorder ? 'hearing.hint' : paused ? 'hearing.pausedHint' : 'hearing.liveHint', { n: PIECE_SECONDS[provider] })}{recorder && !paused && provider === 'local' && ` ${t('hearing.liveVoices')}`}</p>
          {mode === 'live' && (
            <div className="row">
              {recorder ? (
                <>
                  <Button kind="gold" icon={Square} onClick={() => void stop(recorder)}>{t('hearing.stop')}</Button>
                  <Button kind="glass" icon={paused ? Play : Pause} onClick={() => togglePause(recorder)}>{t(paused ? 'hearing.resume' : 'hearing.pause')}</Button>
                </>
              ) : (
                <Button kind="gold" icon={Mic} busy={starting} disabled={pending > 0} onClick={() => unlessUnsaved(() => void start())}>{t('hearing.start')}</Button>
              )}
            </div>
          )}
        </div>
        <Wave recorder={recorder} />
      </header>
      <div className="wrap">
        <div className="toolbar">
          <Segments label={t('hearing.source')} value={mode} disabled={busy} onChange={setMode} options={[{ id: 'live', label: t('hearing.live') }, { id: 'file', label: t('hearing.file') }]} />
          <span className="end" />
          <Field label={t('hearing.language')}>
            <select className="input small" value={language} disabled={busy} onChange={(e) => setLanguage(e.target.value)}>
              {LANGUAGES.map((l) => <option key={l} value={l}>{t(`speech.${l}`)}</option>)}
            </select>
          </Field>
          <Field label={t('hearing.people')}>
            <select className="input small" value={people} disabled={busy} onChange={(e) => setPeople(e.target.value)}>
              <option value="">{t('hearing.peopleAuto')}</option>
              {[2, 3, 4, 5, 6, 7, 8].map((n) => <option key={n}>{n}</option>)}
            </select>
          </Field>
          <Field label={t('hearing.provider')}>
            <select className="input small" value={provider} disabled={busy} onChange={(e) => setProvider(e.target.value as Provider)}>
              <option value="local">{t('provider.local')}{services && !services.speech ? ` (${t('service.off')})` : ''}</option>
              <option value="openrouter">{t('provider.openrouter')}</option>
              <option value="aistudio">{t('provider.aistudio')}</option>
            </select>
          </Field>
        </div>
        {mode === 'file' && !busy && !segments.length && (
          <DropZone accept="audio/*,.m4a,.webm" title={t('hearing.drop')} hint={t('hearing.dropHint')} onFiles={([file]) => unlessUnsaved(() => readFile(file))} />
        )}
        {localDown && <p className="note" role="status" style={{ marginTop: 12 }}>{t('hearing.localDown')}</p>}
        {lost && <p className="note bad" role="alert" style={{ marginTop: 12 }}>{t('mic.lost')}</p>}
        {pending > 0 && <p className="working" role="status"><Loader2 size={18} className="spin" />{t(recorder ? 'hearing.workingLive' : 'hearing.working')}</p>}
        {error && (
          <div className="note bad" role="alert" style={{ marginTop: 12 }}>
            <span>{t(error)}{missed > 0 && segments.length > 0 && ` ${t('hearing.missed', { count: missed })}`}</span>
            {audio && !busy && <Button small onClick={() => { setMissed(0); void recognise({ file: audio, offset: 0 }, true); }}>{t('hearing.again')}</Button>}
          </div>
        )}
        {oneVoice && audio && pending === 0 && (
          <div className="note" role="status" style={{ marginTop: 12 }}>
            <Users size={18} />
            <span>{t('hearing.oneVoice')}</span>
            <Button small onClick={() => readFor('2')}>{t('hearing.wereTwo')}</Button>
          </div>
        )}
        {segments.length > 0 ? (
          <TranscriptView
            segments={segments}
            audio={audio}
            busy={busy}
            onChange={(next) => { setSegments(next); setSaved(false); }}
            onSaved={() => setSaved(true)}
            onUnify={audio ? () => readFor(people) : undefined}
            onClear={() => unlessUnsaved(reset)}
          />
        ) : (
          mode === 'live' && !error && pending === 0 && !(recorder && paused) && (
            <p className="hint"><AudioLines size={22} />{t(recorder ? 'hearing.firstWords' : 'hearing.howItWorks', { n: PIECE_SECONDS[provider] })}</p>
          )
        )}
      </div>
      <Dialog
        open={!!losing}
        title={t('hearing.leaveUnsaved')}
        text={t('hearing.dropText')}
        onClose={() => setLosing(null)}
        actions={
          <>
            <Button kind="quiet" onClick={() => setLosing(null)}>{t('common.cancel')}</Button>
            <Button kind="bad" onClick={() => { setLosing(null); losing?.(); }}>{t('hearing.dropAction')}</Button>
          </>
        }
      />
      <Dialog
        open={blocker.state === 'blocked'}
        title={t(recorder ? 'hearing.leaveLive' : 'hearing.leaveUnsaved')}
        text={t('hearing.leaveText')}
        onClose={() => blocker.reset?.()}
        actions={
          <>
            <Button kind="quiet" onClick={() => blocker.proceed?.()}>{t('hearing.leave')}</Button>
            <Button kind="main" onClick={() => blocker.reset?.()}>{t('hearing.stay')}</Button>
          </>
        }
      />
    </>
  );
}

function Timer({ recorder }: { recorder: HearingRecorder }) {
  const [now, setNow] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setNow(recorder.seconds), 250);
    return () => clearInterval(timer);
  }, [recorder]);
  return <span className="num">{clock(now)}</span>;
}

const BARS = 64;

/** The room's real loudness, newest on the right. Flat when nobody records. */
function Wave({ recorder }: { recorder: HearingRecorder | null }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext('2d');
    if (!el || !ctx) return;
    const levels = new Array<number>(BARS).fill(0);
    let frame = 0;
    let last = 0;
    const draw = () => {
      const scale = Math.min(2, devicePixelRatio);
      const { clientWidth: w, clientHeight: h } = el;
      if (el.width !== w * scale) { el.width = w * scale; el.height = h * scale; }
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = getComputedStyle(el).color;
      const step = w / BARS;
      levels.forEach((level, i) => {
        const height = Math.max(3, level * h);
        ctx.globalAlpha = 0.25 + 0.75 * (i / BARS);
        ctx.beginPath();
        ctx.roundRect(i * step, (h - height) / 2, Math.max(2, step * 0.5), height, 3);
        ctx.fill();
      });
    };
    if (!recorder) {
      draw();
      const observer = new ResizeObserver(draw);
      observer.observe(el);
      return () => observer.disconnect();
    }
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - last < 60) return;
      last = now;
      levels.shift();
      levels.push(recorder.level);
      draw();
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [recorder]);
  return <canvas ref={canvas} className="wave" aria-hidden="true" />;
}
