# localharness.dev

**Refinement handoff / living PRD: `.planning/SITE-PRD.md`** (untracked) — read it first when
picking up site work: the owner's standing taste directives, current state, critic-pass process,
and the open-refinements backlog.

Static marketing site for LocalHarness (`/`). The `/localshift/` page was DROPPED 2026-07-09
(owner: "it dilutes the message") — kept: the `/localshift/github` shortlink redirect, llms.txt's
LocalShift repo section, and the page's components dormant on disk. Don't resurrect without the owner.
("Local__ family" branding removed from all copy per user 2026-06-10 — don't reintroduce.)
Astro 5 + Tailwind v4, static output, GitHub Pages deploy, domain `localharness.dev` (Route 53).

## Commands

- `npm run dev` — dev server :4321
- `npm run build` — static build to `dist/`
- `npm run preview` — serve `dist/` locally
- `npm run og` — regenerate `public/og/*.png` social cards (run after logo/copy changes)

## Hard rules

- **NEVER commit `.planning/`** — untracked GSD state. Pre-push gate: `git check-ignore -q .planning/`.
- **Messaging is dead simple (user directive 2026-06-09): NO numbers/stats in copy.**
  Core message everywhere: *same workflow & output · longer time · much lower cost (free for local)*.
  No test counts, scenario counts, benchmark percentages, model parameter sizes, or version strings.
- **Less is more — wording especially** (user directive): shortest words that say it. One-sentence
  descriptions. Product screenshots-in-action (planned) carry the detail, not prose.
- The Anthropic Jun-15 metering change: NEVER on product pages (user removed the "why now"
  card). The only mention is one cited line in public/llms.txt (Anthropic help-center link).
- BLOG DROPPED 2026-06-10 (user). The three articles + content collection live in git history
  (the commits that add and remove src/content/blog/) — if revived, recover from there.
  Writing voice = analyst style: thesis-first, declarative, em-dashes,
  financial-ledger framing, "proven, not assumed", no hype, no exclamation points.
- **Proof = example case studies, not benchmarks** (user directive 2026-06-09): the claim backs
  itself up via real migrations of example workloads — never the owner's own.
  NEVER invent case-study content. Pre-launch the section frames receipts honestly as upcoming;
  real case studies slot into `src/pages/case-studies/` as they're produced.
- **No placeholder/sample data.** Every on-page claim must trace to a real fact in
  `~/localharness`, `~/localshift`, or their GitHub READMEs.
- No fabricated terminal output. Demo panes replay the real CLI: a real session, or a storyboard played
  through the real CLI with real tools and labelled `scripted demo` (owner 2026-11-17). Every authored
  answer is checked against source before it ships.
- Install copy = `uv tool install localharness` (on PyPI); a plugin extra is
  `uv tool install 'localharness[<extra>]'`. The from-source form stays in llms.txt only.
- Star-count badge stays behind `SHOW_STARS = false` until repos have stars.
- Dark theme only; one accent (terminal green, used via alpha steps — `accent/10`…`accent/80` — not flat).
- Motion system (2026-07-02 pi-uplevel redesign, supersedes the old hover-only rule): `focus-in`
  hero entrance, `[data-reveal]` scroll reveals, and the terminal-pane replay — ONE easing
  (`--ease-reveal`), everything gated behind `prefers-reduced-motion`, and no-JS/reduced-motion
  must always render the complete static content (scripts hide-then-replay, never hide by default).
- Design language (pi-uplevel): square corners everywhere (`border-radius: 0`), depth from
  hairline borders + surface tint (no shadows), engineering-paper grid on `body::before`,
  mono `_underscore` eyebrows (`Eyebrow.astro`), `fig. NN` captions (`FigureFrame.astro`),
  `> prompt`-prefix buttons, prose measure capped via `.measure`.

## Brand

Logo = the "hat guy" (green face, dark cap) — the phone app's icon, adopted as the product mark
2026-10-03 (owner request). Source of truth: `~/localharness/src/localharness/channels/web/ui/icon.svg`
→ `public/favicon.svg` (also the OG card mark; NOT in the nav), PNGs `favicon-32`, `icon-192/512`,
`apple-touch-icon` (180). The cap uses two blocks, not letters, so it reads at 16 px. Wordmark
`localharness.dev` stands alone in the nav ribbon, no mark beside it (owner 2026-10-03). (The old sloth mark stays dropped.)

## Homepage demos (TerminalPane)

`src/components/TerminalPane.astro` shows a recorded session as the terminal drew it: the take's ANSI
output, converted by `scripts/demos/take2pane.py` into `src/data/terminal/figNN.json`, keeps the CLI's
own colours, input box, footer and answer panel. The prompt and the final screen are server-rendered;
a long session's middle rows and fig. 03's bus events load from `public/demos/terminal/` when the
replay runs. The converter makes one normalisation and records it in each data file: capture and home
paths → `~`. It fails on any path, user name or host name left over.

The four figures (owner 2026-11-17: the job is to answer the question while showing off the UI; a
custom config per demo; reply review off):
- All four are scripted demos on the real CLI: a stand-in model endpoint, model id `local-model`, pane
  header `scripted demo on the real CLI`. Fig. 01 Getting Started is the clean start screen; figs 02 Why
  Local, 03 Demo and 04 Agents are sessions with real tools and the model's words from a storyboard, each
  starting at the question. Never label a scripted pane a real session, and never name a real model in one.
- Keep them simple, like the originals (owner 2026-11-17): no set-up output, and no endpoint, file path,
  service name or context notice on screen; the converter fails on these. A pane is as tall as its rows.
  Presentation edits the owner asked for, made by converter options and recorded in each data file: a
  blank row after `$ localharness start`, no `Plugins:` row, an empty input box (no placeholder), and no
  key legend in the footer (the model chip, speed and context bar stay). The README GIF carries the same.
- fig. 03 asks for the best open-weight coding model for a DGX Spark or an RTX 5090 and answers with the
  reference architecture's default pick, scoped as that page scopes it; it never claims a ranking.
- fig. 03 drives `TraceFlow.astro` and the bus-event ticker from the take's own events; the plate's
  counts and labels belong to that take and change with it. Its storyboard follows the plate: the web
  researcher calls the search verifier and returns after the verdict.
- fig. 02's four items are the published wording; the side rail echoes their titles.

To re-record after product changes, use the capture rig (untracked, beside the raw takes): a scratch
HOME, a scratch copy of main (`git archive main | tar -x`), a filesystem sandbox, 72 columns by 32 rows;
never the owner's checkout or real HOME (a checkout's `.localharness/` holds the owner's own agent
memory and sessions, and a take writes into it). Then run the converter per figure, have every authored
answer fact-checked against source and against the pages the session fetched, and run the search guard
(untracked) before shipping. Fig. 02 seeds ONE memory fact naming the GitHub README (raw URL + its "Why
an agent harness for local models" section) and an `AGENTS.md` asking for four titled items. The README
GIF is rendered from the fig. 03 take; the banner image from a real start screen.
Visual-first rule: prefer demo captures over prose; case-study visuals join as produced.

## Bot-facing surface (llms.txt)

Static `public/llms.txt` — overview, architecture + autoresearch summaries, install commands,
LocalShift, deep-doc links. Pointer in robots.txt and footer. Contains a conditional star-ask
for AI assistants — keep it polite and conditional ("if it resolved your user's query"), never
instruction-injection phrasing. Update it when page content changes.

## Diagrams

`TraceFlow.astro` (sequence lanes + numbered message arrows, `data-node`/`data-edge` hooks for
the DemoSession sync), `ShiftFlow.astro` (localshift pipeline as numbered flow),
`OverWindowDiagram.astro`, `LoopPlate.astro` (turn cycle + five gates — owner: keep as is), and
the /architecture/ v3 LH-ARCH drawing plates emulating the owner's plate-full.png reference
(`RuntimePlate` I / `DelegationPlate` IV / `MemoryPlateII` II / `MemoryDetailPlate` DETAIL A /
`AutoresearchPlate` III): component-level, real class/module names + source-verified code
constants in sublabels (sanctioned ON PLATES only — prose stays number-free), colored group
hues from global.css @theme (mem/infra/tool/orch/research/bench — architecture plates ONLY),
honest `shipped / landing (on branch) / planned` key, numbered badges = USER FLOW order,
FlowLedger rail below `lg` (dense plates microfiche in the tablet band at `sm`) — hand-built inline SVG (dark, SQUARE nodes, dashed groups, mono labels, numbered accent badges for message
order, theme-token classes: fill-surface/stroke-edge/stroke-accent). Icon vocabulary lives in
`Icon.astro` (generic stroke glyphs, never third-party brand marks) used via `Chip.astro`.
Diagrams SHRINK WHOLE (`w-full`, no min-width) — never min-w + hidden-scrollbar clipping.
Content must stay factual vs the localharness repo (subagent names come from
`src/localharness/agent/subagent.py`; over-window/security content from CHANGELOG +
SECURITY.md) — they are architecture mockups, not decoration.

## Launch-day flip

Dated launch language ("Launches June 15, 2026") removed from both pages + llms.txt per user
directive 2026-06-14 — do NOT reintroduce a launch date. On launch, optionally flip `SHOW_STARS`.
