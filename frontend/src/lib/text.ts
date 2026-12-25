/** Characters that differ between extracted text and the AI's copy of it. */
const IGNORED = /[\s\u00ad]/;

/**
 * Find ``quote`` in ``text`` regardless of line breaks and soft hyphens.
 * Returns ``[start, end)`` in ``text``, or null when the AI rephrased it.
 * ``after``: words it follows, to tell one "No." from another.
 */
export function locate(text: string, quote: string, after?: string | null): [number, number] | null {
  const squeeze = (s: string) => [...s].filter((c) => !IGNORED.test(c)).join('');
  const needle = squeeze(quote);
  if (!needle) return null;
  const positions: number[] = [];
  let plain = '';
  for (let i = 0; i < text.length; i += 1) {
    if (!IGNORED.test(text[i])) {
      plain += text[i];
      positions.push(i);
    }
  }
  const at = plain.indexOf(needle, after ? Math.max(0, plain.indexOf(squeeze(after))) : 0);
  return at < 0 ? null : [positions[at], positions[at + needle.length - 1] + 1];
}

/**
 * The AI only ever sees placeholders such as ``[FISH_1]``. People who may open
 * the case get the real names back.
 */
export function restoreNames(
  text: string,
  entities: Array<{ original: string; placeholder: string }> = [],
): string {
  const names = new Map(entities.map((e) => [e.placeholder, e.original.replace(/\s+/g, ' ')]));
  return text.replace(/\[[A-Z]+_\d+\]/g, (placeholder) => names.get(placeholder) ?? placeholder);
}

/** Transcript timestamps come as ``MM:SS.mmm`` or ``HH:MM:SS.mmm``. */
export function toSeconds(stamp: string): number {
  return stamp
    .replace(',', '.')
    .split(':')
    .reduce((total, part) => total * 60 + (Number(part) || 0), 0);
}

export function clock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const pad = (n: number) => String(n).padStart(2, '0');
  const hours = Math.floor(s / 3600);
  return `${hours ? `${pad(hours)}:` : ''}${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}`;
}

export function fileSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function initials(name: string): string {
  const words = name.replace(/^Hon\.\s*/i, '').replace(/[^\p{L}\s.'ʻ’]/gu, '').split(/[\s.]+/).filter(Boolean);
  return words.slice(0, 2).map((w) => w[0]).join('').toUpperCase() || '?';
}

export function saveFile(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
