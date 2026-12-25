// Puts the deck into one file, pitch/index.html, that opens without a server or the internet.
//   node pitch/build.mjs
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, join, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url)), src = join(here, 'src');
const TYPES = { '.woff2': 'font/woff2', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png' };
const text = (f) => readFileSync(join(src, f), 'utf8');
const uri = (f) => `data:${TYPES[extname(f)]};base64,${readFileSync(join(src, f)).toString('base64')}`;
const ICONS = { // lucide, ISC licence
  scale: '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10M12 3v18M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>',
  mic: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3"/>',
  'scan-text': '<path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 8h8M7 12h10M7 16h6"/>',
  'layout-dashboard': '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  presentation: '<path d="M2 3h20M21 3v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V3M7 21l5-5 5 5"/>',
  check: '<path d="M20 6 9 17l-5-5" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>',
};
const icon = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;
const photo = (n) => ['jpg', 'jpeg', 'png', 'webp'].map((e) => `team/${n}.${e}`).find((f) => existsSync(join(src, f)));
let html = text('index.html');
html = html
  .replace(/\{\{i:([\w-]+)\}\}/g, (_, n) => icon(n))
  .replace(/\{\{p:(\w+):([\w-]+)\}\}/g, (_, who, n) => (photo(who) ? `<img src="${uri(photo(who))}" alt="">` : icon(n)))
  .replace(/<link rel="stylesheet" href="([^"]+)">/, (_, f) => `<style>\n${text(f).replace(/url\((fonts\/[^)]+)\)/g, (_, u) => `url(${uri(u)})`)}</style>`)
  .replace(/(src|href)="((?:img\/|\.\.\/)[^"]+)"/g, (_, a, f) => `${a}="${uri(f)}"`)
  .replace(/<script src="([^"]+)"><\/script>/g, (_, f) => `<script>\n${text(f)}</script>`);
// Numbers never break in the middle: 15 000 000, $4 mln.
html = html.replace(/>[^<]+</g, (t) => (/[{};]/.test(t) ? t : t.replace(/(\d) (?=\d{3}(?!\d))/g, '$1\u00a0').replace(/(\d) (?=mln|ta |s\b)/g, '$1\u00a0')));
writeFileSync(join(here, 'index.html'), html);
console.log(`pitch/index.html, ${(html.length / 1024).toFixed(0)} KB`);
