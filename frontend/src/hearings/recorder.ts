import { ApiError } from '@/api/client';
import type { Segment, Transcript } from '@/api/types';
import { toSeconds } from '@/lib/text';

const TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];

/**
 * Browsers clean the sound up for a call with one person at the microphone:
 * they mute everyone further away and blur voices into one another. A courtroom
 * needs the opposite.
 */
const ROOM: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: true };

export interface Piece {
  file: File;
  offset: number;
}

const extension = (type: string) => (type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm');

function record(stream: MediaStream) {
  const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type));
  const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
  const parts: Blob[] = [];
  recorder.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
  // Also comes by itself, after the last sound, when the microphone is gone.
  const stopped = new Promise<void>((resolve) => recorder.addEventListener('stop', () => resolve(), { once: true }));
  recorder.start(1000);
  return {
    stop: async (name: string) => {
      if (recorder.state !== 'inactive') recorder.stop();
      await stopped;
      const type = recorder.mimeType || mimeType || 'audio/webm';
      return new File(parts, `${name}.${extension(type)}`, { type });
    },
  };
}

/**
 * Records a hearing. One recorder keeps the whole audio; a second one is
 * restarted every ``pieceMs``, because only a finished file can be recognised.
 */
export class HearingRecorder {
  private whole: ReturnType<typeof record>;
  private piece: ReturnType<typeof record>;
  private pieceStart = 0;
  private started = performance.now();
  private timer: number;
  private context = new AudioContext();
  private analyser = this.context.createAnalyser();
  private samples = new Uint8Array(128);

  private constructor(private stream: MediaStream, pieceMs: number, private onPiece: (piece: Piece) => void, onLost: () => void) {
    this.analyser.fftSize = 256;
    this.context.createMediaStreamSource(stream).connect(this.analyser);
    this.whole = record(stream);
    this.piece = record(stream);
    this.timer = window.setInterval(() => void this.cut(true), pieceMs);
    // Unplugged or forbidden in the middle: nothing more can be recorded.
    stream.getAudioTracks()[0]?.addEventListener('ended', () => {
      clearInterval(this.timer);
      onLost();
    }, { once: true });
  }

  static async start(pieceMs: number, onPiece: (piece: Piece) => void, onLost: () => void): Promise<HearingRecorder> {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      throw new DOMException('', 'NotSupportedError');
    }
    return new HearingRecorder(await navigator.mediaDevices.getUserMedia({ audio: ROOM }), pieceMs, onPiece, onLost);
  }

  get seconds(): number {
    return (performance.now() - this.started) / 1000;
  }

  /** Loudness right now, 0..1. */
  get level(): number {
    this.analyser.getByteFrequencyData(this.samples);
    return Math.min(1, this.samples.reduce((sum, v) => sum + v, 0) / this.samples.length / 110);
  }

  private async cut(restart: boolean) {
    const done = this.piece;
    const offset = this.pieceStart;
    // Restart first: nothing said between two pieces may be lost.
    if (restart) {
      this.pieceStart = this.seconds;
      this.piece = record(this.stream);
    }
    const file = await done.stop(`piece-${Math.round(offset)}`);
    if (file.size) this.onPiece({ file, offset });
  }

  async stop(): Promise<File> {
    clearInterval(this.timer);
    await this.cut(false);
    const audio = await this.whole.stop('majlis');
    this.release();
    return audio;
  }

  release() {
    clearInterval(this.timer);
    this.stream.getTracks().forEach((track) => track.stop());
    if (this.context.state !== 'closed') void this.context.close();
  }
}

/** Moves a piece's times to where it belongs in the whole recording. */
export function shift(transcript: Transcript, offset: number): Segment[] {
  const move = (stamp: string) => (toSeconds(stamp) + offset).toFixed(3);
  return transcript.segments.map((s) => ({
    ...s,
    start: move(s.start),
    end: move(s.end),
    overlap: s.overlap && move(s.overlap),
    words: s.words.map((w) => ({ ...w, start: move(w.start), end: move(w.end) })),
  }));
}

export function microphoneErrorKey(error: unknown): string {
  if (error instanceof ApiError || !(error instanceof Error)) return 'mic.failed';
  if (error.name === 'NotAllowedError') return 'mic.denied';
  if (error.name === 'NotFoundError') return 'mic.missing';
  if (error.name === 'NotReadableError') return 'mic.busy';
  if (error.name === 'NotSupportedError') return window.isSecureContext ? 'mic.unsupported' : 'mic.insecure';
  return 'mic.failed';
}
