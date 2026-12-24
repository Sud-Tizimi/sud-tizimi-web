import { useCallback, useEffect, useRef, useState } from 'react';
import { AudioLines, Loader2, Mic, Square } from 'lucide-react';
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
  const [chosen, setChosen] = useState<Provider | null>(null);
  // Prefer the court's own server; use a cloud one only when it is down.
  const provider: Provider = chosen ?? (services && !services.speech ? 'openrouter' : 'local');

  const [recorder, setRecorder] = useState<HearingRecorder | null>(null);
  const [starting, setStarting] = useState(false);
  const [pending, setPending] = useState(0);
  const [missed, setMissed] = useState(0);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [audio, setAudio] = useState<File | null>(null);
  const [saved, setSaved] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const settings = useRef({ provider, language, speakers: people });
  settings.current = { provider, language, speakers: people };
  const whole = useRef(false); // the full recording has been read, late pieces are old news
  const active = useRef<HearingRecorder | null>(null);
  useEffect(() => () => active.current?.release(), []);

  const recognise = useCallback(async ({ file, offset }: Piece, replace = false) => {
    setPending((n) => n + 1);
    try {
      const found = shift(await transcribe({ audio: file, diarize: replace || settings.current.provider !== 'local', ...settings.current }), offset).map((s) => ({
        ...s,
        // Services answer "Speaker 2" or "SPEAKER_01"; show the reader's own language.
        speaker: s.speaker.replace(/^speaker[ _-]*0*(\d+)$/i, (_, n: string) => t('transcript.speaker', { n })),
      }));
      if (replace) whole.current = true;
      else if (whole.current) return;
      // Pieces may come back out of order.
      setSegments((all) => (replace ? found : [...all, ...found].sort((a, b) => Number(a.start) - Number(b.start))));
      if (found.length) setSaved(false);
      setError(null);
    } catch (e) {
      setMissed((n) => n + 1);
      setError(errorKey(e));
    } finally {
      setPending((n) => n - 1);
    }
  }, [t]);

  const reset = () => {
    whole.current = false;
    setSegments([]);
    setMissed(0);
    setError(null);
    setSaved(true);
    setAudio(null);
  };
  const start = async () => {
    reset();
    setStarting(true);
    try {
      const next = await HearingRecorder.start(PIECE_SECONDS[provider] * 1000, (piece) => void recognise(piece));
      active.current = next;
      setRecorder(next);
    } catch (e) {
      setError(microphoneErrorKey(e));
    } finally {
      setStarting(false);
    }
  };
  const stop = async () => {
    if (!recorder) return;
    setRecorder(null);
    active.current = null;
    const file = await recorder.stop();
    setAudio(file);
    // Pieces cut words in half. Reading it all again takes the local model seconds.
    if (provider === 'local') void recognise({ file, offset: 0 }, true);
  };
  const readFile = (file: File) => {
    reset();
    setAudio(file);
    void recognise({ file, offset: 0 }, true);
  };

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
          <p>{t(recorder ? 'hearing.liveHint' : 'hearing.hint', { n: PIECE_SECONDS[provider] })}</p>
          {mode === 'live' && (
            <div className="row">
              {recorder ? (
                <Button kind="gold" icon={Square} onClick={() => void stop()}>{t('hearing.stop')}</Button>
              ) : (
                <Button kind="gold" icon={Mic} busy={starting} disabled={pending > 0} onClick={() => void start()}>{t('hearing.start')}</Button>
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
            <select className="input small" value={provider} disabled={busy} onChange={(e) => setChosen(e.target.value as Provider)}>
              <option value="local">{t('provider.local')}{services && !services.speech ? ` (${t('service.off')})` : ''}</option>
              <option value="openrouter">{t('provider.openrouter')}</option>
              <option value="aistudio">{t('provider.aistudio')}</option>
            </select>
          </Field>
        </div>
        {mode === 'file' && !busy && !segments.length && (
          <DropZone accept="audio/*,.m4a,.webm" title={t('hearing.drop')} hint={t('hearing.dropHint')} onFiles={([file]) => readFile(file)} />
        )}
        {pending > 0 && <p className="working" role="status"><Loader2 size={18} className="spin" />{t(recorder ? 'hearing.workingLive' : 'hearing.working')}</p>}
        {error && (
          <div className="note bad" role="alert" style={{ marginTop: 12 }}>
            <span>{t(error)}{missed > 0 && segments.length > 0 && ` ${t('hearing.missed', { count: missed })}`}</span>
            {audio && !busy && <Button small onClick={() => { setMissed(0); void recognise({ file: audio, offset: 0 }, true); }}>{t('hearing.again')}</Button>}
          </div>
        )}
        {segments.length > 0 ? (
          <TranscriptView
            segments={segments}
            audio={audio}
            busy={busy}
            onChange={(next) => { setSegments(next); setSaved(false); }}
            onSaved={() => setSaved(true)}
            onUnify={audio ? () => { setMissed(0); void recognise({ file: audio, offset: 0 }, true); } : undefined}
            onClear={reset}
          />
        ) : (
          mode === 'live' && !error && pending === 0 && (
            <p className="hint"><AudioLines size={22} />{t(recorder ? 'hearing.firstWords' : 'hearing.howItWorks', { n: PIECE_SECONDS[provider] })}</p>
          )
        )}
      </div>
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
