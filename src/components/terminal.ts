// Shared by TerminalPane's server render and its replay script.
export type Run = [string, number];
export interface TermStyle { fg?: string; bg?: string; b?: 1; d?: 1; i?: 1; u?: 1; rev?: 1 }
/** `e`: bus events that have happened by this frame (sessions converted with --events) */
export interface TermFrame { t: number; n: number; live: number[]; cur: [number, number] | null; e?: number }
/** `rows`: the line as the terminal wrapped it, each row at most `cols` cells */
export interface TermLine { i: number; t: number; k?: 'prompt' | 'answer' | 'turn'; rows: Run[][] }
/** src/data/terminal/<fig>.json: what the page carries. */
export interface PageData {
  header: Record<string, unknown>;
  cols: number;
  rows: number;
  styles: TermStyle[];
  total: number;
  /** rows the view shows: the recorded height, or the whole session when it is shorter */
  view_rows: number;
  /** rows of the resting screen scrolled off above the view */
  rows_above: number;
  /** banner rows at the top of the resting view, cleared by the fade */
  fade_clear: number;
  lines: TermLine[];
  final: { rows: Run[][]; cur: [number, number] | null };
  /** null when the page holds every row; the frames then ride in the page data */
  replay: string | null;
  live_rows?: Run[][];
  frames?: TermFrame[];
  events_total?: number;
}
/** public/demos/terminal/<fig>.json: the rows the page leaves out, and the recorded frames. */
export interface ReplayData {
  lines: TermLine[];
  live_rows: Run[][];
  frames: TermFrame[];
  /** [ticker label, plate node or null, plate hop (data-edge) or null] in bus order */
  events?: [string, string | null, number | null][];
}

// The terminal's own default colours, as measured by the capture rig (render.py).
export const TERM_BG = '#181b22';
export const TERM_FG = '#c4c4c4';

// Code points Geist Mono's shipped subsets draw (fontsource unicode-range); anything else falls back to
// another font with another advance, so it gets a fixed cell box to keep the grid.
const geist = (c: number) =>
  c < 0x250 || (c >= 0x300 && c < 0x370) || (c >= 0x400 && c < 0x530) || (c >= 0x1e00 && c < 0x1f00) ||
  (c >= 0x2000 && c < 0x2070) || (c >= 0x20a0 && c < 0x20d0) || (c >= 0x2500 && c < 0x25a0) ||
  [0x2122, 0x2191, 0x2193, 0x2212, 0x2215].includes(c);
const wide = (c: number) => (c >= 0x1100 && c <= 0x115f) || (c >= 0x2e80 && c <= 0xa4cf) || (c >= 0xac00 && c <= 0xd7a3) ||
  (c >= 0xf900 && c <= 0xfaff) || (c >= 0xfe30 && c <= 0xfe4f) || (c >= 0xff00 && c <= 0xff60) || (c >= 0x1f300 && c <= 0x1faff);
const joiner = (ch: string) => /[̀-ͯ‍️]/.test(ch);

/** One run's text as [text, cell box width or 0 for plain grid text]. */
export function segments(text: string): [string, number][] {
  const out: [string, number][] = [];
  for (const ch of text) {
    const c = ch.codePointAt(0)!;
    const last = out[out.length - 1];
    if (last && joiner(ch)) last[0] += ch;
    else if (geist(c) && !wide(c)) last && last[1] === 0 ? (last[0] += ch) : out.push([ch, 0]);
    else out.push([ch, wide(c) ? 2 : 1]);
  }
  return out;
}

const mix = (a: string, b: string) =>
  '#' + [1, 3, 5].map((i) => Math.round((parseInt(a.slice(i, i + 2), 16) + parseInt(b.slice(i, i + 2), 16)) / 2).toString(16).padStart(2, '0')).join('');

/** CSS for a data file's style table: dim = halfway to the background, as the rig renders it. */
export function styleCss(scope: string, styles: TermStyle[]) {
  return styles
    .map((s, i) => {
      let fg = s.fg ?? TERM_FG;
      let bg = s.bg;
      if (s.rev) [fg, bg] = [bg ?? TERM_BG, fg];
      if (s.d) fg = mix(fg, bg ?? TERM_BG);
      const decl = [`color:${fg}`, bg && `background:${bg}`, s.b && 'font-weight:700', s.i && 'font-style:italic', s.u && 'text-decoration:underline']
        .filter(Boolean)
        .join(';');
      return `${scope} .s${i}{${decl}}`;
    })
    .join('');
}

/** A row's runs split at the cursor column, so the cursor cell gets its own span. */
export function withCursor(runs: Run[], col: number | null): [string, number, boolean][] {
  if (col === null) return runs.map(([t, s]) => [t, s, false]);
  const out: [string, number, boolean][] = [];
  let x = 0;
  let hit = false;
  for (const [t, s] of runs) {
    const chars = [...t];
    let i = 0;
    for (; i < chars.length && !hit; i++) {
      if (x === col) {
        if (i) out.push([chars.slice(0, i).join(''), s, false]);
        out.push([chars[i], s, true]);
        if (i + 1 < chars.length) out.push([chars.slice(i + 1).join(''), s, false]);
        hit = true;
      }
      if (!joiner(chars[i])) x++;
    }
    if (!hit || i === 0) out.push([t, s, false]);
  }
  if (!hit) out.push([' '.repeat(Math.max(0, col - x)), -1, false], [' ', -1, true]);
  return out;
}

/** Playback offsets in ms: each wait (frames that commit no line) plays in at most `maxWait`, text is never sped. */
export function schedule(frames: TermFrame[], maxWait = 1500) {
  const total = new Map<number, number>();
  frames.forEach((f, k) => k && total.set(frames[k - 1].n, (total.get(frames[k - 1].n) ?? 0) + (f.t - frames[k - 1].t) * 1000));
  let at = 0;
  return frames.map((f, k) => {
    if (k) {
      const g = total.get(frames[k - 1].n)!;
      at += (f.t - frames[k - 1].t) * 1000 * Math.min(1, maxWait / g);
    }
    return at;
  });
}
