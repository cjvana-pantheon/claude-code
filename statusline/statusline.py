#!/usr/bin/env python3
"""Status line for Claude Code.

Claude Code pipes a JSON description of the session to this script on stdin
and shows what it prints under the prompt. Three lines:

  1. model + effort badge, advisor, directory, git branch and changes
  2. context-window gauge, session cost, lines changed, time, prompt cache,
     plan limits (when Claude Code sends them)
  3. monthly spend vs the seat's cap: average per day, how long the rest lasts at
     that pace, and the per-day spend that stays under the cap (see "budget")

Palette: yellow #FFCA28 does one job (the model badge, black type on it),
ink #1A1A1A, sand #EBE6DC, stone #D4D0C8, concrete #8E9094, and terracotta
#C95A3D for warnings.

Env overrides: STATUSLINE_NERD_FONT=0|1 forces the powerline glyphs off/on.
Docs for the input: https://code.claude.com/docs/en/statusline
"""
import datetime
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata

YELLOW = (0xFF, 0xCA, 0x28)
INK = (0x1A, 0x1A, 0x1A)
SAND = (0xEB, 0xE6, 0xDC)
STONE = (0xD4, 0xD0, 0xC8)
CONCRETE = (0x8E, 0x90, 0x94)
TERRACOTTA = (0xC9, 0x5A, 0x3D)
WHITE = (0xFF, 0xFF, 0xFF)

TRUECOLOR = os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")
_nerd = os.environ.get("STATUSLINE_NERD_FONT")
GLYPHS = (_nerd == "1") if _nerd in ("0", "1") else (
    os.environ.get("TERM_PROGRAM", "") in ("ghostty", "iTerm.app", "WezTerm", "kitty"))

SLANT = "" if GLYPHS else ""    # powerline upper-left triangle: a "/" edge
BOLT = "" if GLYPHS else "ϟ"  # nerd-font bolt, else Greek koppa
BRANCH = " " if GLYPHS else ""
RESET, BOLD = "\033[0m", "\033[1m"
DEFAULT_FG = "\033[39m"


_CUBE = (0, 95, 135, 175, 215, 255)


def _xterm256(rgb):
    """Nearest xterm-256 colour: the 6x6x6 cube or the 24-step grey ramp."""
    idx = [min(range(6), key=lambda i: abs(_CUBE[i] - c)) for c in rgb]
    cube = tuple(_CUBE[i] for i in idx)
    grey_i = max(0, min(23, int(round((sum(rgb) / 3 - 8) / 10))))
    grey = (8 + 10 * grey_i,) * 3
    dist = lambda a: sum((x - y) ** 2 for x, y in zip(a, rgb))
    if dist(grey) < dist(cube):
        return 232 + grey_i
    return 16 + 36 * idx[0] + 6 * idx[1] + idx[2]


def _code(rgb):
    if TRUECOLOR:
        return "2;%d;%d;%d" % rgb
    return "5;%d" % _xterm256(rgb)


def fg(rgb):
    return "\033[38;%sm" % _code(rgb)


def bg(rgb):
    return "\033[48;%sm" % _code(rgb)


# ---------------------------------------------------------------- text utils
_UNSAFE = ("Cc", "Cs", "Zl", "Zp")   # controls, surrogates, line/paragraph separators
_BIDI = frozenset(list(range(0x202A, 0x202F)) + list(range(0x2066, 0x206A)) + [0x061C, 0x200E, 0x200F])
_ANSI = re.compile(r"\033\[[0-9;]*m")


def clean(value):
    """Make an outside string safe to print on one line: no escapes, no newlines,
    no direction overrides."""
    s = "".join(" " if unicodedata.category(ch) in _UNSAFE or ord(ch) in _BIDI else ch for ch in str(value))
    return s.strip()


def width(s):
    w, prev = 0, 0
    for ch in _ANSI.sub("", s):
        if ch == "\N{VARIATION SELECTOR-16}":   # emoji presentation: two columns
            w, prev = w + (1 if prev == 1 else 0), 2
            continue
        if unicodedata.combining(ch) or unicodedata.category(ch) == "Cf" or ch == "\N{VARIATION SELECTOR-15}":
            continue
        prev = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        w += prev
    return w


def cut_right(s, n):
    if width(s) <= n:
        return s
    out = ""
    for ch in s:
        if width(out + ch) > n - 1:
            break
        out += ch
    return out + "…"


def cut_left(s, n):
    if width(s) <= n:
        return s
    out = ""
    for ch in reversed(s):
        if width(ch + out) > n - 1:
            break
        out = ch + out
    return "…" + out


def get(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def num(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if f == f and abs(f) != float("inf") else None


def fmt_tokens(n):
    if n >= 1_000_000:
        s = "%.1f" % (n / 1_000_000)
        return (s[:-2] if s.endswith(".0") else s) + "M"
    if n >= 1000:
        return "%dk" % round(n / 1000)
    return "%d" % n


def fmt_secs(s):
    s = max(0, int(s))
    if s < 60:
        return "%ds" % s
    m = s // 60
    if m < 60:
        return "%dm" % m
    h, m = divmod(m, 60)
    if h < 24:
        return "%dh%02dm" % (h, m)
    d, h = divmod(h, 24)
    return "%dd%dh" % (d, h) if d < 1000 else ">999d"


def fmt_usd(x):
    return "$%.2f" % x if x < 100 else "$%d" % round(x)


def epoch_secs(v):
    v = num(v)
    if v is None:
        return None
    return v / 1000 if v > 1e12 else v  # tolerate milliseconds (1e12 s is year 33658)


# ------------------------------------------------------------- subprocesses
_CHILDREN = set()   # process-group ids of running children
_EXIT_SIGNALS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)


def _on_exit_signal(signum, frame):
    """Claude Code cancels a run that a newer update supersedes. Take our
    children (each in its own process group) down with us. Takes no locks."""
    for pgid in list(_CHILDREN):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError:
            pass
    os._exit(128 + signum)


def _unblock_exit_signals():
    signal.pthread_sigmask(signal.SIG_UNBLOCK, _EXIT_SIGNALS)


def run(argv, timeout, cwd=None):
    """Run argv; on timeout kill its whole process group. Returns stdout or None."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    # Start and register with exit signals blocked, so a cancel can't land between.
    old = signal.pthread_sigmask(signal.SIG_BLOCK, _EXIT_SIGNALS)
    try:
        p = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, env=env, start_new_session=True,
                             preexec_fn=_unblock_exit_signals)
        _CHILDREN.add(p.pid)
    except OSError:
        return None
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)
    try:
        return _wait(p, timeout)
    finally:
        _CHILDREN.discard(p.pid)


def _wait(p, timeout):
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            p.communicate(timeout=0.2)
        except subprocess.TimeoutExpired:
            pass
        return None
    if p.returncode != 0:
        return None
    return out.decode("utf-8", "replace")


def git_info(cwd):
    if not cwd or not os.path.isdir(cwd):
        return None
    out = run(["git", "status", "--porcelain=v2", "--branch"], 1.0, cwd)
    if out is None:  # slow repo or not a repo: fall back to just the branch
        head = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], 0.5, cwd)
        return {"branch": clean(head)} if head and head.strip() else None
    info = {"branch": "", "oid": "", "ahead": 0, "behind": 0,
            "staged": 0, "changed": 0, "untracked": 0, "conflicts": 0}
    for line in out.splitlines():
        if line.startswith("# branch.head "):
            info["branch"] = clean(line[14:])
        elif line.startswith("# branch.oid "):
            info["oid"] = line[13:].strip()
        elif line.startswith("# branch.ab "):
            m = re.match(r"# branch\.ab \+(\d+) -(\d+)", line)
            if m:
                info["ahead"], info["behind"] = int(m.group(1)), int(m.group(2))
        elif line[:2] in ("1 ", "2 "):
            xy = line[2:4]
            info["staged"] += xy[0] != "."
            info["changed"] += xy[1] != "."
        elif line.startswith("u "):
            info["conflicts"] += 1
        elif line.startswith("? "):
            info["untracked"] += 1
    if info["branch"] in ("", "(detached)"):
        oid = info["oid"]
        info["branch"] = oid[:7] if oid and oid != "(initial)" else "detached"
    return info


_CLAUDE = re.compile(r"(^|/)claude(\s|$)")


def _advisor_from_cmd(cmd):
    """advisorModel from a --settings argument on a command line (inline JSON or
    a settings file). ps joins argv with spaces, so parse JSON where it starts."""
    for m in re.finditer(r"(?:^|\s)--settings(?:=|\s+)", cmd):
        rest = cmd[m.end():]
        value = None
        if rest.startswith("{"):
            try:
                value, _ = json.JSONDecoder().raw_decode(rest)
            except ValueError:
                continue
        else:
            path = rest.split(" ", 1)[0]
            if path.endswith(".json"):
                value = _read_json(os.path.expanduser(path))
        model = get(value, "advisorModel")
        if isinstance(model, str) and model:
            return model
    return None


def claude_process():
    """Walk up from our parent to the claude process running this status line.
    Returns (its pid or None, the advisor model in its --settings flag or None)."""
    out = run(["ps", "-A", "-o", "pid=,ppid=,command="], 1.0)
    if not out:
        return None, None
    procs = {}
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            procs[int(parts[0])] = (int(parts[1]), parts[2])
    pid = os.getppid()
    for _ in range(6):
        if pid not in procs:
            break
        ppid, cmd = procs[pid]
        if _CLAUDE.search(cmd):
            return pid, _advisor_from_cmd(cmd)
        pid = ppid
    return None, None


def advisor_model(from_flag):
    """The session's advisor: the --settings flag on claude (the c alias passes it
    there), else advisorModel in ~/.claude/settings.json."""
    if from_flag:
        return from_flag
    value = get(_read_json(os.path.expanduser("~/.claude/settings.json")), "advisorModel")
    return value if isinstance(value, str) else None


def pretty_model(name):
    name = clean(name)
    m = re.match(r"^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?$", name)
    if m:
        return "%s %s" % (m.group(1).capitalize(), m.group(2) + ("." + m.group(3) if m.group(3) else ""))
    return name[:1].upper() + name[1:]


def short_dir(path, mode):
    home = os.path.expanduser("~")
    p = clean(path)
    if p == home:
        p = "~"
    elif p.startswith(home + "/"):
        p = "~" + p[len(home):]
    if mode == "base":
        return os.path.basename(p.rstrip("/")) or p
    return cut_left(p, 32)


# ------------------------------------------------------------------- render
def segments(segs):
    """Powerline row. segs: list of (text, bg_rgb, fg_rgb, bold)."""
    out = ""
    for i, (text, b, f, bold) in enumerate(segs):
        out += bg(b) + fg(f) + (BOLD if bold else "") + text + RESET
        if SLANT:
            nxt = segs[i + 1][1] if i + 1 < len(segs) else None
            out += (bg(nxt) if nxt else "") + fg(b) + SLANT + RESET
    return out


def line1(d, git, advisor, level):
    segs = []
    model = clean(get(d, "model", "display_name") or get(d, "model", "id") or "Claude")
    segs.append((" %s %s " % (BOLT, cut_right(model, 20)), YELLOW, INK, True))

    effort = get(d, "effort", "level")
    mid = []
    if isinstance(effort, str) and level < 6:
        mid.append(clean(effort))
    if advisor and level < 2:
        mid.append("%s advisor" % pretty_model(advisor))
    if get(d, "fast_mode") is True and level < 1:
        mid.append("fast")
    if mid:
        segs.append((" " + " · ".join(mid) + " ", INK, WHITE, False))

    cwd = get(d, "workspace", "current_dir") or get(d, "cwd")
    if cwd and level < 4:
        segs.append((" %s " % short_dir(cwd, "base" if level >= 3 else "full"), SAND, INK, False))

    if git and level < 5:
        text = BRANCH + cut_right(git["branch"], 24 if level < 3 else 16)
        if level < 3:
            marks = [("↑%d", "ahead"), ("↓%d", "behind"), ("+%d", "staged"),
                     ("~%d", "changed"), ("?%d", "untracked"), ("!%d", "conflicts")]
            extra = " ".join(fmt % git[k] for fmt, k in marks if git.get(k))
            if extra:
                text += " " + extra
        segs.append((" %s " % text, STONE, INK, False))

    out = segments(segs)
    if level < 1:
        tail = []
        wt = get(d, "worktree", "name") or get(d, "workspace", "git_worktree")
        if isinstance(wt, str) and wt:
            tail.append("worktree " + cut_right(clean(wt), 20))
        pr = num(get(d, "pr", "number"))
        if pr is not None:
            state = clean(get(d, "pr", "review_state") or "").replace("_", " ")
            kind = "!" if get(d, "pr", "kind") == "mr" else "#"
            tail.append("%s%d%s" % (kind, pr, " " + state if state else ""))
        agent = get(d, "agent", "name")
        if isinstance(agent, str) and agent:
            tail.append("agent " + cut_right(clean(agent), 20))
        vim = get(d, "vim", "mode")
        if isinstance(vim, str) and vim:
            tail.append(clean(vim))
        if tail:
            out += " " + fg(CONCRETE) + " · ".join(tail) + RESET
    return out


def gauge(pct, cells):
    filled = int(round(max(0.0, min(100.0, pct)) / 100 * cells))
    hot = pct >= 70
    color = fg(TERRACOTTA) if hot else DEFAULT_FG
    return color + "━" * filled + fg(STONE) + "━" * (cells - filled) + RESET


def line2(d, level, now):
    label = lambda s: fg(CONCRETE) + s + RESET
    warn = lambda s: fg(TERRACOTTA) + s + RESET
    items = []

    cw = get(d, "context_window") or {}
    size = num(get(cw, "context_window_size"))
    cur = get(cw, "current_usage")
    used = None
    if isinstance(cur, dict):
        parts = [num(cur.get(k)) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
        if any(p is not None for p in parts):
            used = sum(p or 0 for p in parts)
    pct = num(get(cw, "used_percentage"))
    if pct is None and used is not None and size:
        pct = used / size * 100
    if pct is None:
        items.append(label("ctx ") + gauge(0, 10 if level < 3 else 5) + label(" —"))
    else:
        txt = "%d%%" % round(pct)
        if used is not None and size and level < 3:
            txt += label(" %s/%s" % (fmt_tokens(used), fmt_tokens(size)))
        bar = gauge(pct, 10 if level < 3 else 5) + " " if level < 7 else ""
        items.append(label("ctx ") + bar + (warn(txt) if pct >= 70 else txt))

    cost = num(get(d, "cost", "total_cost_usd"))
    if cost is not None:
        items.append(fmt_usd(cost))

    added, removed = num(get(d, "cost", "total_lines_added")), num(get(d, "cost", "total_lines_removed"))
    if level < 2 and (added or removed):
        items.append("+%d %s" % (added or 0, label("−%d" % (removed or 0))))

    dur = num(get(d, "cost", "total_duration_ms"))
    if level < 1 and dur:
        items.append(label("up ") + fmt_secs(dur / 1000))

    pc = get(d, "prompt_cache")
    if level < 4 and isinstance(pc, dict) and (pc.get("warm") is not None):
        exp = epoch_secs(pc.get("expires_at"))
        left = exp - now if exp is not None else None
        if pc.get("warm") is True and (left is None or left > 0):
            if left is None or left > 86400:
                items.append(label("cache ") + "warm")
            else:
                t = fmt_secs(left)
                items.append(label("cache ") + (warn(t) if left < 300 else t))
        elif pc.get("caching_observed"):
            items.append(label("cache ") + warn("cold"))

    rl = get(d, "rate_limits")
    if isinstance(rl, dict):
        for key, name in (("five_hour", "5h"), ("seven_day", "7d")):
            p = num(get(rl, key, "used_percentage"))
            if p is None:
                continue
            if p < 70 and level >= 5:
                continue  # a limit nearing its cap outranks everything but ctx and cost
            txt = "%d%%" % round(p)
            if p >= 70:
                reset = epoch_secs(get(rl, key, "resets_at"))
                if reset and reset > now and level < 6:
                    txt += " ↻" + fmt_secs(reset - now)
                txt = warn(txt)
            items.append(label(name + " ") + txt)
        sp = get(rl, "spend_limit")
        sp_hot = isinstance(sp, dict) and (num(sp.get("used_percentage")) or 0) >= 80
        if isinstance(sp, dict) and (level < 5 or sp_hot):
            u, lim, p = num(sp.get("used_usd")), num(sp.get("limit_usd")), num(sp.get("used_percentage"))
            if u is not None and lim and not (level >= 6 and p is not None):
                txt = "%s/%s" % (fmt_usd(u), fmt_usd(lim))
            elif p is not None:
                txt = "%d%%" % round(p)
            else:
                txt = None
            if txt:
                items.append(label("spend ") + (warn(txt) if (p or 0) >= 80 else txt))

    return label(" · ").join(items)


# ------------------------------------------------------------------- budget
# The seat's monthly spend cap and server-side spend come from the copy Claude
# Code keeps in ~/.claude.json, which it refreshes when /usage is opened. Between
# refreshes, each session's own cost (cost.total_cost_usd, list price) is added
# on top. Each claude process keeps one small state file per session, written
# only by that process's runs (under a lock, via temp file + rename).
STATE_DIR = os.path.expanduser("~/.claude/statusline-state")
SESSIONS_DIR = os.path.join(STATE_DIR, "sessions")
_SID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
PRUNE_AFTER = 40 * 86400


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path, obj):
    """Write via temp file + rename, so a killed run never leaves half a file."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _money(m):
    amount, exp = num(get(m, "amount_minor")), num(get(m, "exponent"))
    if amount is None or exp is None or not 0 <= exp <= 6:
        return None
    return amount / 10 ** int(exp)


def load_anchor():
    """{"used", "cap", "at_ms"} from the last /usage fetch, or None. Keeps its own
    copy so a half-written ~/.claude.json doesn't blank the line."""
    copy = os.path.join(STATE_DIR, "anchor.json")
    cu = get(_read_json(os.path.expanduser("~/.claude.json")), "cachedUsageUtilization")
    spend = get(cu, "utilization", "spend")
    used, cap, at_ms = _money(get(spend, "used")), _money(get(spend, "limit")), num(get(cu, "fetchedAtMs"))
    if used is not None and used >= 0 and cap and cap > 0 and at_ms and 0 < at_ms / 1000 < time.time() + 86400:
        anchor = {"used": used, "cap": cap, "at_ms": int(at_ms)}
        if _read_json(copy) != anchor:
            try:
                _write_json(copy, anchor)
            except OSError:
                pass
        return anchor
    old = _read_json(copy)
    if (isinstance(old, dict) and (num(old.get("used")) or -1) >= 0 and (num(old.get("cap")) or 0) > 0
            and isinstance(old.get("at_ms"), int) and not isinstance(old.get("at_ms"), bool)):
        return old
    return None


def _valid_state(st):
    return (isinstance(st, dict) and isinstance(st.get("anchor"), int)
            and not isinstance(st.get("anchor"), bool)
            and all(num(st.get(k)) is not None for k in ("base", "last", "seen")))


def record_session(sid, cost, anchor_ms, proc, now):
    """Track one claude process's cost for one session: its spend since the last
    sync is last - base. A process's cost only grows, so a lower value is an
    older run that finished late, and is ignored. A resumed session runs in a new
    process and gets its own file, whether its cost restarts or is restored.
    A run that couldn't find its claude process records nothing; the next run
    that does catches up, since only the latest cost matters."""
    if not (isinstance(sid, str) and _SID.fullmatch(sid)) or cost is None or cost < 0:
        return
    if not isinstance(proc, int) or isinstance(proc, bool) or proc <= 0:
        return
    key = "%s.%d" % (sid, proc)
    path = os.path.join(SESSIONS_DIR, key + ".json")
    try:
        lock = open(os.path.join(SESSIONS_DIR, key + ".lock"), "a")
    except OSError:
        return
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return  # another run for this process holds it; the next run catches up
        st = _read_json(path)
        if not _valid_state(st):
            st, before = {"anchor": anchor_ms, "base": cost, "last": cost, "seen": now}, None
        else:
            before = dict(st)
            if st["anchor"] != anchor_ms:  # /usage synced since this process last ran
                st.update(anchor=anchor_ms, base=st["last"])
            if cost > st["last"]:
                st["last"] = cost
        if before is None or before != st or now - st["seen"] > 300:
            st["seen"] = now
            try:
                _write_json(path, st)
            except OSError:
                pass


def _prune(directory, now):
    """Delete stale temp files (and, in SESSIONS_DIR, state older than 40 days);
    return the remaining entries with their mtimes."""
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return []
    kept = []
    for e in entries:
        try:
            mtime = e.stat().st_mtime
        except OSError:
            continue
        age = now - mtime
        if (e.name.startswith(".tmp-") and age > 3600) or (directory == SESSIONS_DIR and age > PRUNE_AFTER):
            try:
                os.unlink(e.path)
            except OSError:
                pass
            continue
        kept.append((e, mtime))
    return kept


def spend_since(anchor_ms, now):
    """Sum of every process's spend since the sync; prunes old state files."""
    _prune(STATE_DIR, now)
    total = 0.0
    for e, mtime in _prune(SESSIONS_DIR, now):
        if e.name.startswith(".") or not e.name.endswith(".json") or mtime < anchor_ms / 1000 - 600:
            continue
        st = _read_json(e.path)
        if _valid_state(st) and st["anchor"] == anchor_ms:
            total += max(0.0, st["last"] - st["base"])
    return total


def cycle_bounds(now):
    """Monthly cap; assumed to reset on the 1st at 00:00 UTC."""
    t = datetime.datetime.fromtimestamp(now, datetime.timezone.utc)
    start = t.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start + datetime.timedelta(days=32)).replace(day=1)
    return start.timestamp(), end.timestamp()


def fmt_money(x):
    if x < 10:
        return "$%.2f" % x
    return "$" + format(int(round(x)), ",")


def fmt_days(days):
    if days >= 365:
        return ">1y"
    return "%dd" % days if days >= 1 else fmt_secs(days * 86400)


def line3(anchor, bridged, now, level):
    if not anchor:
        return ""
    label = lambda s: fg(CONCRETE) + s + RESET
    warn = lambda s: fg(TERRACOTTA) + s + RESET
    start, end = cycle_bounds(now)
    at = anchor["at_ms"] / 1000
    if at < start:
        return label("budget ") + warn("new month: open /usage to sync")
    cap = float(anchor["cap"])
    spent = float(anchor["used"]) + bridged
    pct = spent / cap * 100
    days_in = (now - start) / 86400
    days_left = max((end - now) / 86400, 1 / 24)
    avg = spent / max(days_in, 1.0)
    remaining = max(cap - spent, 0.0)
    allow = remaining / days_left
    early = days_in < 3          # too little data for a verdict
    over = not early and avg > allow
    le = "\N{LESS-THAN OR EQUAL TO}"

    pct_txt = "%d%%" % round(pct)
    head = label("budget ") + gauge(pct, 10 if level < 3 else 5) + " " + (warn(pct_txt) if pct >= 70 else pct_txt)
    head += " " + ("\N{ALMOST EQUAL TO}" if bridged >= 0.005 else "") + fmt_money(spent) + label("/" + fmt_money(cap))
    items = [head]
    # Narrower terminals shed detail in this order: sync age, the allowance after
    # "on pace", half the gauge, $/day, verdict wording, and last of all the runway.
    if level < 4:
        items.append(fmt_money(avg) + label("/day"))
    if avg > 0 and spent < cap and level < 6:
        runway = fmt_days(remaining / avg)
        items.append(label("lasts ") + (warn(runway) if over else runway))
    short = level >= 5
    if spent >= cap:
        items.append(warn("cap reached"))
    elif end - now < 86400:
        items.append(fmt_money(remaining) + label(" left"))
    elif early:
        items.append(label(("" if short else "aim ") + le) + fmt_money(allow) + label("/day"))
    elif over:
        items.append(warn("%s%s%s/day" % ("" if short else "slow to ", le, fmt_money(allow))))
    else:
        items.append("on pace" + (label(" " + le + fmt_money(allow) + "/day") if level < 2 else ""))
    age = now - at
    if level < 1 or age > 6 * 3600:
        txt = "synced %s ago" % fmt_secs(age)
        items.append(warn(txt) if age > 86400 else label(txt))
    return label(" \N{MIDDLE DOT} ").join(items)


def fit(build, maxw, levels=7):
    for level in range(levels):
        s = build(level)
        if width(s) <= maxw:
            return s
    return build(levels - 1)


def main():
    for sig in _EXIT_SIGNALS:
        signal.signal(sig, _on_exit_signal)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    raw = sys.stdin.read()
    try:
        d = json.loads(raw) if raw.strip() else {}
    except ValueError:
        d = {}
    if not isinstance(d, dict):
        d = {}
    try:
        cols = int(os.environ.get("COLUMNS", "") or 80)
    except ValueError:
        cols = 80
    maxw = max(20, cols - 4)
    now = time.time()

    cwd = get(d, "workspace", "current_dir") or get(d, "cwd")
    git = git_info(cwd) if isinstance(cwd, str) else None
    proc, flag_advisor = claude_process()
    advisor = advisor_model(flag_advisor)

    anchor, bridged = None, 0.0
    try:
        os.makedirs(SESSIONS_DIR, exist_ok=True)
        anchor = load_anchor()
        if anchor:
            record_session(get(d, "session_id"), num(get(d, "cost", "total_cost_usd")),
                           anchor["at_ms"], proc, now)
            bridged = spend_since(anchor["at_ms"], now)
    except Exception as e:  # the budget line is optional; never break the others
        print("statusline budget error: %r" % e, file=sys.stderr)

    print(fit(lambda lv: line1(d, git, advisor, lv), maxw))
    print(fit(lambda lv: line2(d, lv, now), maxw, levels=8))
    budget = fit(lambda lv: line3(anchor, bridged, now, lv), maxw, levels=7)
    if budget:
        print(budget)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never leave the status line blank
        print("%s Claude  (statusline error: %s)" % (BOLT, clean(e)[:60]))
        print("statusline error: %r" % e, file=sys.stderr)
    sys.exit(0)
