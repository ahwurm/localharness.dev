#!/usr/bin/env python3
"""Turn a capture-rig take directory into a terminal-pane data file (src/data/terminal/<name>.json)."""
import argparse, getpass, json, re, socket, unicodedata
from pathlib import Path

SGR = re.compile(r"\x1b\[([0-9;:]*)m")
# ANSI 0-15 are the terminal's theme, not in the stream: One Dark, as the rig's render.py.
BASE16 = ["#1c1f26", "#e06c75", "#98c379", "#e5c07b", "#61afef", "#c678dd", "#56b6c2", "#abb2bf",
          "#5c6370", "#ef7d86", "#a9d48a", "#f0cf8f", "#7cc0f5", "#d595e6", "#6fcad6", "#e6e9ef"]
SHORT_ROWS = 60
# events the fig. 03 ticker box shows at once: its page carries this final window for no-JS and reduced motion
TICKER_ROWS = 6
BOX_END = "│╮╯┤┃║╗╝"


def xterm256(n):
    if n < 16:
        return BASE16[n]
    if n < 232:
        n -= 16; v = [0, 95, 135, 175, 215, 255]
        return "#%02x%02x%02x" % (v[n // 36], v[n // 6 % 6], v[n % 6])
    return "#%02x%02x%02x" % ((8 + (n - 232) * 10,) * 3)


def sgr(params, st):
    p = [int(x) if x else 0 for x in re.split(r"[;:]", params)] if params else [0]
    i = 0
    while i < len(p):
        c = p[i]
        if c == 0: st.clear()
        elif c in (1, 2, 3, 4, 7): st[{1: "b", 2: "d", 3: "i", 4: "u", 7: "rev"}[c]] = 1
        elif c == 22: st.pop("b", None); st.pop("d", None)
        elif c in (23, 24, 27): st.pop({23: "i", 24: "u", 27: "rev"}[c], None)
        elif 30 <= c <= 37 or 90 <= c <= 97: st["fg"] = xterm256(c - 30 if c < 90 else c - 82)
        elif 40 <= c <= 47 or 100 <= c <= 107: st["bg"] = xterm256(c - 40 if c < 100 else c - 92)
        elif c in (39, 49): st.pop("fg" if c == 39 else "bg", None)
        elif c in (38, 48) and i + 1 < len(p):
            key = "fg" if c == 38 else "bg"
            if p[i + 1] == 5: st[key] = xterm256(p[i + 2]); i += 2
            elif p[i + 1] == 2: st[key] = "#%02x%02x%02x" % tuple(p[i + 2:i + 5]); i += 4
        i += 1


def parse(text):
    """ANSI capture -> rows of [char(s), cell width, style] cells; SGR state carries across rows like tmux emits it."""
    rows, st = [], {}
    for line in text.split("\n"):
        row, pos = [], 0
        for m in list(SGR.finditer(line)) + [None]:
            for ch in line[pos:m.start() if m else len(line)]:
                if row and (unicodedata.combining(ch) or ch in "‍️"):
                    row[-1][0] += ch
                else:
                    row.append([ch, 2 if unicodedata.east_asian_width(ch) in "WF" else 1, tuple(sorted(st.items()))])
            if m:
                sgr(m.group(1), st); pos = m.end()
        rows.append(row)
    while rows and not rows[-1]:
        rows.pop()
    return rows


plain = lambda cells: "".join(c[0] for c in cells).rstrip()
width = lambda cells: sum(c[1] for c in cells)


def normalise(cells, targets):
    """Each target path -> `~` (styled as the path's first cell); returns (cells, cells removed)."""
    out, i, cut = [], 0, 0
    while i < len(cells):
        hit = next((t for t in targets if "".join(c[0] for c in cells[i:i + len(t)]) == t), None)
        if hit:
            out.append(["~", 1, cells[i][2]]); cut += len(hit) - 1; i += len(hit)
        else:
            out.append(cells[i]); i += 1
    return out, cut


def reflow(cells, cols):
    """A logical line as the terminal shows it: rows of at most `cols` cells (a wide glyph that would straddle moves down)."""
    rows, w = [[]], 0
    for c in cells:
        if w + c[1] > cols:
            rows.append([]); w = 0
        rows[-1].append(c); w += c[1]
    return rows


ART = set("█╗╔═║╝╚ ")


def keep_border(cells, cut):
    """A box row a path shortened gets the lost cells back as spaces before its right border, so the border keeps its column."""
    p = plain(cells)
    if not cut or not p or p[-1] not in BOX_END:
        return cells
    k = max(i for i, c in enumerate(cells) if c[0] == p[-1])
    return cells[:k] + [[" ", 1, cells[k - 1][2]] for _ in range(cut)] + cells[k:]


# the plate's actors (TraceFlow data-node) and numbered hops (data-edge 0-8), read off what each event is
NODE = {"orchestrator": "agent", "web-researcher": "researcher", "search-verifier": "verifier"}
WEB = ("web_search", "web_fetch", "web_page_query")


def hop(e):
    a, t, tool = e["agent_id"], e["event_type"], e.get("tool_name")
    callee = (e.get("tool_params") or {}).get("agent_id") if tool == "agent" else None
    if t == "UserMessage":
        return 0
    if t == "Action" and callee == "web-researcher" and a == "orchestrator":
        return 1
    if a == "web-researcher" and tool in WEB:
        return 2 if t == "Action" else 3
    if t == "Action" and callee == "search-verifier":
        return 4
    if a == "search-verifier" and tool in WEB and t == "Action":
        return 5
    if a == "search-verifier" and t == "TaskComplete":
        return 6
    if a == "web-researcher" and t == "TaskComplete":
        return 7
    if a == "orchestrator" and t == "TaskComplete":
        return 8
    return None


def bus_events(take, lines, targets):
    """The orchestrator's bus events on replay time: anchored where the UserMessage meets the committed prompt row."""
    from datetime import datetime
    path = next(take.glob("records/**/agents/orchestrator/bus-events.jsonl"))
    E = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    ts = lambda e: datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00")).timestamp()
    t0 = ts(next(e for e in E if e["event_type"] == "UserMessage")) - next(l["t"] for l in lines if l["k"] == "prompt")
    out = []
    E = E[next(i for i, e in enumerate(E) if e["event_type"] == "UserMessage"):]
    for e in E:
        a, t = e["agent_id"], e["event_type"]
        detail = (f"{e.get('action_type')} {e.get('tool_name') or ''}".strip() if t == "Action"
                  else e.get("tool_name") or "" if t == "Observation"
                  else f"ctx {e['context_utilization_pct']:.1f}%" if t == "Heartbeat"
                  else f"{e['duration_seconds']:.1f}s" if t == "TaskComplete" and e.get("duration_seconds") else "")
        label = f"{e['seq']:03d} · {'' if a == 'orchestrator' else f'[{a}] '}{t}{' — ' + detail if detail else ''}"
        for tgt in targets:
            label = label.replace(tgt, "~")
        h = hop(e)
        node = "web" if h in (2, 5) else NODE.get(a)
        out.append(dict(t=round(ts(e) - t0, 3), label=label, node=node, edge=h))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("take", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--replay", type=Path, required=True,
                    help="public/… JSON the replay fetches (rows not in the page, frames); not written, and removed, when the page holds every row")
    ap.add_argument("--events", action="store_true", help="map the orchestrator's bus-events.jsonl onto replay time (fig. 03's plate and ticker)")
    # presentation edits, each off by default and recorded in the data file's header when used
    ap.add_argument("--blank-after", metavar="REGEX", help="insert one blank row after the first row matching REGEX")
    ap.add_argument("--hide-row", metavar="REGEX", help="do not show rows matching REGEX")
    ap.add_argument("--blank-text", metavar="TEXT", help="replace TEXT with spaces wherever it is drawn (cells and borders keep their columns)")
    ap.add_argument("--blank-legend", action="store_true",
                    help="blank the footer's italic key legend on its left (the model chip and meters keep their columns)")
    ap.add_argument("--start", choices=["prompt"], help="begin at the committed question row (replay from the take's 'ready' mark)")
    ap.add_argument("--end", help="mark name or frame file whose screen ends the pane (default: the last frame)")
    a = ap.parse_args()
    take = a.take
    meta = json.loads((take / "meta.json").read_text())
    cols, nrows = meta["geometry"]["cols"], meta["geometry"]["rows"]
    frames = json.loads((take / "frames.json").read_text())
    if a.end:
        end = next(i for i, f in enumerate(frames) if a.end in (f.get("mark"), f["file"]))
        frames = frames[:end + 1]

    sandbox_home = next(l.split(None, 1)[1].strip() for l in (take / "world.txt").read_text().splitlines() if l.startswith("HOME"))
    targets = sorted({sandbox_home, str(Path(sandbox_home).parent), str(Path.home())}, key=len, reverse=True)
    forbidden = {"/home/", getpass.getuser(), socket.gethostname(), socket.gethostname().split(".")[0]}

    S = parse((take / "scrollback.ans").read_text())
    Sp = [plain(r) for r in S]
    # logical lines = tmux -J joins of soft-wrapped rows
    T = (take / "scrollback.txt").read_text().rstrip("\n").split("\n")
    spans, i = [], 0
    for tl in T:
        j = i
        while True:
            acc = "".join("".join(c[0] for c in S[k]) + " " * (cols - width(S[k])) for k in range(i, j)) + Sp[j]
            if acc.rstrip() == tl.rstrip():
                break
            if j + 1 >= len(S) or len(acc.rstrip()) > len(tl.rstrip()):
                raise SystemExit(f"row {i}: scrollback.ans rows do not join to scrollback.txt line {tl[:60]!r}")
            j += 1
        spans.append((i, j + 1)); i = j + 1
        if i >= len(S):
            break

    index = {}
    for n, p in enumerate(Sp):
        if p:
            index.setdefault(p, []).append(n)
    states, prev = [], 0
    for f in frames:
        F = parse((take / "frames" / f["file"]).read_text())
        Fp = [plain(r) for r in F]
        cur_row = f["cursor"][1] if f.get("cursor") else None
        cands = {prev}
        for r, p in enumerate(Fp[:nrows]):
            cands.update(n - r for n in index.get(p, []) if n >= r)
        def prefix(o):
            L = 0
            cap = min(cur_row, len(Fp)) if cur_row is not None else len(Fp)
            while L < cap and o + L < len(Sp) and Fp[L] == Sp[o + L]:
                L += 1
            return L
        o = max(sorted(c for c in cands if c >= prev), key=prefix, default=prev)
        cur = f.get("cursor")
        L = prefix(o)
        last = max((r for r, p in enumerate(Fp) if p), default=-1)
        commit = max(o + L, states[-1]["commit"] if states else 0)
        states.append(dict(t=f["t"], commit=commit, live=F[L:last + 1],
                           cur=[cur[1] - L, cur[0]] if cur and L <= cur[1] <= last else None))
        prev = o

    lines, touched, joins = [], 0, []
    end_commit = states[-1]["commit"]
    for a0, b0 in spans:
        if b0 > end_commit:
            break
        # a soft-wrapped row is full width; tmux trims the trailing blanks of its capture, so they come back here
        rows_ = [r + [[" ", 1, ()]] * (cols - width(r)) for r in S[a0:b0 - 1]] + [S[b0 - 1]]
        joins.extend((len(lines), plain(r[-3:]) if r[-1][0] != " " else "".join(c[0] for c in r[-3:]), "".join(c[0] for c in nxt[:3]))
                     for r, nxt in zip(rows_, S[a0 + 1:b0]))
        cells, cut = normalise([c for r in rows_ for c in r], targets)
        touched += bool(cut)
        if b0 - a0 == 1:
            cells = keep_border(cells, cut)
        lines.append(dict(t=next(s["t"] for s in states if s["commit"] >= b0), cells=cells, a=a0, b=b0))

    # kinds: prompt (submitted input) and answer (agent panel) stay snippet-eligible; rows of a turn do not
    kind, in_turn, in_panel = None, False, False
    for ln in lines:
        p = plain(ln["cells"])
        if p.startswith("❯ "):
            kind, in_turn = "prompt", True
        elif in_turn and p.startswith("╭"):
            kind, in_panel = "answer", True
        elif in_panel:
            kind = "answer"
            in_panel = not p.startswith("╰")
        elif kind == "prompt" and p and not p.startswith((" ", "◆", "╭", "·")):
            kind = "prompt"
        else:
            kind = "turn" if in_turn else None
        ln["k"] = kind
    hidden = lambda cells: bool(a.hide_row and re.search(a.hide_row, plain(cells)))
    def blank(cells):
        t = "".join(c[0] for c in cells)
        k = t.find(a.blank_text) if a.blank_text else -1
        return cells if k < 0 or any(len(c[0]) != 1 for c in cells) else \
            cells[:k] + [[" ", c[1], c[2]] for c in cells[k:k + len(a.blank_text)]] + cells[k + len(a.blank_text):]
    legends = set()
    def legend(cells):
        if not a.blank_legend or not re.match(r"\s+(tab commands|!text)", plain(cells)):
            return cells
        k = next((i for i, c in enumerate(cells) if not dict(c[2]).get("i")), len(cells))
        legends.add("".join(c[0] for c in cells[:k]).strip())
        return [[" ", c[1], ()] for c in cells[:k]] + cells[k:]
    lines = [ln for ln in lines if not hidden(ln["cells"])]
    for ln in lines:
        ln["cells"] = blank(ln["cells"])
    if a.blank_after:
        k = next(i for i, ln in enumerate(lines) if re.search(a.blank_after, plain(ln["cells"])))
        lines.insert(k + 1, dict(lines[k], cells=[], k=None))
    if a.start:
        lines = lines[next(i for i, ln in enumerate(lines) if ln["k"] == "prompt"):]
        ready = next(f["t"] for f in frames if f.get("mark") == "ready")
        states = [s_ for s_ in states if s_["t"] >= ready]

    styles, sidx = [], {}
    def runs(cells):
        out = []
        for ch, _, st in cells:
            if st not in sidx:
                sidx[st] = len(styles); styles.append(dict(st))
            s = sidx[st]
            if out and out[-1][1] == s:
                out[-1][0] += ch
            else:
                out.append([ch, s])
        return out

    out_lines = []
    for i, ln in enumerate(lines):
        d = dict(i=i, t=round(ln["t"], 3), rows=[runs(r) for r in reflow(ln["cells"], cols)])
        if ln["k"]:
            d["k"] = ln["k"]
        out_lines.append(d)
    count = lambda commit: sum(1 for ln in lines if ln["b"] <= commit)
    MAX_WAIT_FRAMES = 12
    dedup, last_key = [], None
    for s in states:
        n = count(s["commit"])
        a0 = next((a for a, b in spans if a < s["commit"] < b), s["commit"])
        live = [runs(legend(blank(keep_border(*normalise(r, targets))))) for r in S[a0:s["commit"]] + s["live"] if not hidden(r)]
        cur = [s["cur"][0] + s["commit"] - a0, s["cur"][1]] if s["cur"] else None
        key = json.dumps([n, live, cur])
        if key != last_key:
            dedup.append(dict(t=round(s["t"], 3), n=n, live=live, cur=cur))
            last_key = key
    # a wait (frames that commit nothing) keeps its first, its last and evenly spaced frames between, at most MAX_WAIT_FRAMES
    kept, i = [], 0
    while i < len(dedup):
        j = i
        while j + 1 < len(dedup) and dedup[j + 1]["n"] == dedup[i]["n"]:
            j += 1
        span = j - i
        kept += [dedup[i + round(k * span / (MAX_WAIT_FRAMES - 1))] for k in range(MAX_WAIT_FRAMES)] if span >= MAX_WAIT_FRAMES else dedup[i:j + 1]
        i = j + 1
    kept = [f for k, f in enumerate(kept) if not k or f is not kept[k - 1]]
    live_rows, row_idx = [], {}
    for f in kept:
        ids = []
        for r in f["live"]:
            k = json.dumps(r, ensure_ascii=False)
            if k not in row_idx:
                row_idx[k] = len(live_rows); live_rows.append(r)
            ids.append(row_idx[k])
        f["live"] = ids
    out_frames = kept

    # in the page: everything when the scrollback is short; else the prompt, the answer panel and the final screen (the last viewport)
    height = lambda cells: len(reflow(cells, cols))
    final = out_frames[-1]
    if sum(height(ln["cells"]) for ln in lines) <= SHORT_ROWS:
        paged = set(range(len(lines)))
    else:
        paged, used = {i for i, ln in enumerate(lines) if ln["k"] in ("prompt", "answer")}, len(final["live"])
        for i in range(len(lines) - 1, -1, -1):
            if used >= nrows:
                break
            paged.add(i); used += height(lines[i]["cells"])
    screen_rows = (["".join(c[0] for c in r) for ln in lines for r in reflow(ln["cells"], cols)]
                   + ["".join(t for t, _ in live_rows[k]) for k in final["live"]])
    end = frames[-1]
    doc = dict(
        header=dict(
            source=take.name, take=f".planning/captures/{take.name}",
            **({"scripted": (f"Scripted model ({meta.get('model_reported')}): its words come from the storyboard "
                             f"{meta.get('storyboard')}; the CLI and the tools it calls are real.")} if meta.get("scripted") else {}), recorded_utc=meta.get("started_utc"), product_commit=meta.get("product_commit"),
            model=meta.get("model_reported"), geometry=dict(cols=cols, rows=nrows),
            end=dict(frame=end["file"], t=end["t"], mark=end.get("mark")),
            normalisation=("The one content change: the capture sandbox root, the sandbox HOME and the real home directory "
                           f"became ~ ({touched} lines). Every logical line is re-flowed into rows of at most {cols} cells, as the "
                           "terminal wraps it, and the page never wraps a row; a box row a path shortened gets the lost cells back as "
                           "spaces before its right border, so the border keeps its column."),
            cut=("Lines are the scrollback committed by the end frame, in order; the bottom chrome is that frame's own "
                 "live region. Later frames are not shown."),
            page=(f"The page carries every line when the scrollback is at most {SHORT_ROWS} rows; otherwise the prompt, "
                  "the answer panel and the final screen, and the replay file carries the rest (with every row in the page, the "
                  "recorded frames ride in this file and there is no replay file)."),
            frames=(f"Replay frames: every recorded frame that commits a line; a wait between commits keeps at most "
                    f"{MAX_WAIT_FRAMES} of its frames, evenly spaced, with their recorded times."),
            converter="scripts/demos/take2pane.py",
            **({"presentation edits (owner 2026-11-17)": [e for e in (
                a.blank_after and f"one blank row inserted after the row matching {a.blank_after!r}",
                a.hide_row and f"rows matching {a.hide_row!r} not shown",
                a.blank_text and f"the text {a.blank_text!r} replaced by spaces, its cells kept so borders keep their columns",
                a.blank_legend and "the footer's key legend blanked (" + "; ".join(sorted(legends)) + "); the chip and meters keep their columns") if e]}
               if a.blank_after or a.hide_row or a.blank_text or a.blank_legend else {})),
        cols=cols, rows=nrows, styles=styles, total=len(out_lines),
        view_rows=min(nrows, len(screen_rows)),
        rows_above=max(0, len(screen_rows) - nrows),
        # banner rows at the top of the resting view: the "more above" fade clears them, so the first legible row is real text
        fade_clear=next((k for k, r in enumerate(screen_rows[-nrows:]) if not (r and set(r) <= ART)), 0)
        if len(screen_rows) > nrows else 0,
        lines=[l for l in out_lines if l["i"] in paged],
        final=dict(rows=[live_rows[k] for k in final["live"]], cur=final["cur"]),
        replay=None if len(paged) == len(lines) and not a.events else "/" + a.replay.as_posix().split("public/", 1)[1])
    replay = dict(lines=[l for l in out_lines if l["i"] not in paged], live_rows=live_rows, frames=out_frames)
    if a.events:
        events = bus_events(take, lines, targets)
        doc["events_total"] = len(events)
        doc["events_tail"] = [e["label"] for e in events[-TICKER_ROWS:]]
        replay["events"] = [[e["label"], e["node"], e["edge"]] for e in events]
        for f in out_frames:
            f["e"] = sum(1 for e in events if e["t"] <= f["t"])
        out_frames[-1]["e"] = len(events)
    if doc["replay"] is None:
        doc.update(live_rows=live_rows, frames=out_frames)
    for d in (doc, replay):
        text = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
        for bad in forbidden:
            if bad and bad in text:
                raise SystemExit(f"FAIL: a data file would contain a private string ({len(bad)} chars) after normalisation")
    # nothing that names the machine's endpoints or serving setup goes out, outside an answer panel's prose
    leak = re.compile(r"https?://|127\.0\.0\.1|localhost|(?<![\w.]):\d{2,5}\b|\w:\d{2,5}\b|\.gguf|\.service|llama-server|Context budget")
    emitted = [(f"line {ln['i']}", "".join(t for r in ln["rows"] for t, _ in r), ln.get("k")) for ln in out_lines]
    emitted += [(f"live row {k}", "".join(t for t, _ in r), None) for k, r in enumerate(live_rows)]
    hits = [(where, m.group(0), text) for where, text, k in emitted for m in [leak.search(text)]
            if m and not (k == "answer" and m.group(0).startswith("http"))]
    if hits:
        raise SystemExit("FAIL: endpoint/serving details in emitted rows:\n" + "\n".join(f"  {w}: {g!r} in {t[:90]!r}" for w, g, t in hits))
    for n, ln in enumerate(lines):
        for bad in forbidden:
            if bad and bad in plain(ln["cells"]):
                raise SystemExit(f"FAIL: line {n} still contains a private string after normalisation: {plain(ln['cells'])!r}")
    for n, left, right in joins:
        print(f"join line {n}: {left!r} | {right!r}")
    if legends:
        print("legend strings blanked:", sorted(legends))
    a.replay.unlink(missing_ok=True)
    for path, d in ((a.out, doc), (a.replay, replay))[:1 if doc["replay"] is None else 2]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"{a.out}: {len(doc['lines'])}/{len(out_lines)} lines in the page, {len(out_frames)} frames ({a.replay if doc['replay'] else 'inline'}), {touched} lines normalised")


if __name__ == "__main__":
    main()
