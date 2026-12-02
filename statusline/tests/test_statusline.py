"""Tests for statusline.py. Run: python3 -m unittest discover -s tests -v

Everything runs against a temporary HOME, so the real ~/.claude is never touched.
"""
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "statusline.py")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
HOME = tempfile.mkdtemp(prefix="statusline-test-")
os.makedirs(os.path.join(HOME, ".claude"))
os.environ["HOME"] = HOME

_spec = importlib.util.spec_from_file_location("statusline", SCRIPT)
sl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sl)


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


def visible(s):
    return ANSI.sub("", s)


def reset_state():
    shutil.rmtree(sl.STATE_DIR, ignore_errors=True)
    os.makedirs(sl.SESSIONS_DIR)
    for name in (".claude.json",):
        try:
            os.unlink(os.path.join(HOME, name))
        except OSError:
            pass


def write_usage(used_minor, limit_minor, at_ms):
    with open(os.path.join(HOME, ".claude.json"), "w") as f:
        json.dump({"cachedUsageUtilization": {"fetchedAtMs": at_ms, "utilization": {"spend": {
            "used": {"amount_minor": used_minor, "exponent": 2},
            "limit": {"amount_minor": limit_minor, "exponent": 2}}}}}, f)


def run_script(payload, cols=80, extra_env=None, raw=None):
    env = dict(os.environ, HOME=HOME, COLUMNS=str(cols), COLORTERM="truecolor", TERM_PROGRAM="ghostty")
    env.update(extra_env or {})
    data = raw if raw is not None else json.dumps(payload)
    p = subprocess.run([sys.executable, "-I", SCRIPT], input=data.encode(), capture_output=True,
                       env=env, timeout=15)
    return p.returncode, p.stdout.decode(), p.stderr.decode()


NOW = time.time()
SAMPLE = {
    "session_id": "sample-session",
    "model": {"id": "claude-opus-5-5", "display_name": "Opus 5.5"},
    "effort": {"level": "xhigh"},
    "workspace": {"current_dir": HOME},
    "cost": {"total_cost_usd": 2.82, "total_duration_ms": 480000, "total_lines_added": 565, "total_lines_removed": 9},
    "context_window": {"context_window_size": 1000000, "used_percentage": 14,
                       "current_usage": {"input_tokens": 4, "cache_creation_input_tokens": 7000, "cache_read_input_tokens": 130000}},
    "prompt_cache": {"warm": True, "caching_observed": True, "expires_at": NOW + 2940},
}
HOSTILE = dict(SAMPLE, model={"display_name": "Opus\n5.5\x1b[31mRED\x07"}, effort={"level": "x\nhigh"},
               workspace={"current_dir": "/tmp/some dir/\N{CJK UNIFIED IDEOGRAPH-65E5}\N{CJK UNIFIED IDEOGRAPH-672C} long long long path/deeper"},
               agent={"name": "evil\x1b]8;;http://x\x07agent"}, vim={"mode": "INSERT\n"},
               pr={"number": "42", "review_state": "changes_requested"}, worktree={"name": "feat-\N{GRINNING FACE}"})


class Rendering(unittest.TestCase):
    def setUp(self):
        reset_state()

    def test_two_lines_without_usage_data(self):
        code, out, err = run_script(SAMPLE)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(out.splitlines()), 2)

    def test_three_lines_with_usage_data(self):
        write_usage(3161, 100000, int((time.time() - 60) * 1000))
        code, out, _ = run_script(SAMPLE)
        lines = [visible(l) for l in out.splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertIn("$1,000", lines[2])

    def test_fits_width(self):
        write_usage(60000, 100000, int((time.time() - 60) * 1000))
        for payload in (SAMPLE, HOSTILE, {}):
            for cols in (50, 80, 160):
                code, out, _ = run_script(payload, cols)
                self.assertEqual(code, 0)
                for line in out.splitlines():
                    self.assertLessEqual(sl.width(visible(line)), cols - 4, (cols, visible(line)))

    def test_no_escape_sequences_from_input(self):
        _, out, _ = run_script(HOSTILE, 200)
        for line in out.splitlines():
            self.assertNotIn("\x1b", visible(line))
            self.assertNotIn("\x07", line)

    def test_bad_stdin(self):
        for raw in ("not json{", "[1,2]", "", "null"):
            code, out, _ = run_script(None, raw=raw)
            self.assertEqual(code, 0)
            self.assertGreaterEqual(len(out.splitlines()), 2)

    def test_wrong_types_and_extreme_values(self):
        payload = dict(SAMPLE, cost={"total_cost_usd": "NaN", "total_duration_ms": "abc", "total_lines_added": True},
                       context_window={"used_percentage": "12", "context_window_size": "1e309"},
                       prompt_cache={"warm": True, "expires_at": 253402214400},
                       rate_limits={"five_hour": {"used_percentage": 91.5, "resets_at": 253402214400}})
        code, out, err = run_script(payload, 160)
        self.assertEqual((code, err), (0, ""))
        text = visible(out)
        self.assertIn("cache warm", text)   # year-9999 expiry in seconds is not read as milliseconds
        self.assertIn("5h 92%", text)

    def test_cache_states(self):
        cold = dict(SAMPLE, prompt_cache={"warm": False, "caching_observed": True})
        self.assertIn("cache cold", visible(run_script(cold, 160)[1]))
        ms = dict(SAMPLE, prompt_cache={"warm": True, "expires_at": (time.time() + 120) * 1000})
        self.assertIn("cache 1m", visible(run_script(ms, 160)[1]))

    def test_advisor_from_parent_settings_flag(self):
        with open(os.path.join(HOME, "in.json"), "w") as f:
            json.dump(SAMPLE, f)
        fake = tempfile.mkdtemp(dir=HOME)
        os.symlink("/bin/sh", os.path.join(fake, "claude"))   # an ancestor that looks like claude
        cmd = "%s -I %s < %s/in.json; true" % (sys.executable, SCRIPT, HOME)
        env = dict(os.environ, HOME=HOME, COLUMNS="160")
        argv = [os.path.join(fake, "claude"), "-c", cmd, "claude",
                'explain "advisorModel": "haiku"', "--settings", '{"advisorModel":"opus"}']
        out = visible(subprocess.run(argv, capture_output=True, env=env, timeout=15).stdout.decode())
        self.assertIn("Opus advisor", out)      # the flag, not the prompt text
        self.assertNotIn("Haiku", out)

    def test_sigterm_kills_git_children(self):
        fake = tempfile.mkdtemp(dir=HOME)
        with open(os.path.join(fake, "git"), "w") as f:
            f.write("#!/bin/bash\n(exec sleep 43.75) &\nsleep 43.75\n")
        os.chmod(os.path.join(fake, "git"), 0o755)
        env = dict(os.environ, HOME=HOME, COLUMNS="80", PATH=fake + ":" + os.environ["PATH"])
        p = subprocess.Popen([sys.executable, "-I", SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env=env)
        p.stdin.write(json.dumps(SAMPLE).encode()); p.stdin.close()
        time.sleep(0.5)
        p.terminate(); p.wait(timeout=5)
        time.sleep(0.3)
        left = subprocess.run(["pgrep", "-f", "sleep 43.75"], capture_output=True, text=True).stdout.split()
        for pid in left:
            os.kill(int(pid), 9)
        self.assertEqual(left, [])

    def test_unencodable_and_bidi_input(self):
        raw = '{"model": {"display_name": "Op' + "\\" + 'ud83dus"}, "agent": {"name": "a\N{RIGHT-TO-LEFT OVERRIDE}b"}}'
        code, out, err = run_script(None, 160, raw=raw)
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("statusline error", out)
        self.assertNotIn("\N{RIGHT-TO-LEFT OVERRIDE}", out)

    def test_hanging_git_is_killed(self):
        fake = tempfile.mkdtemp(dir=HOME)
        with open(os.path.join(fake, "git"), "w") as f:
            f.write("#!/bin/bash\ntrap '' TERM\n(trap '' TERM; exec sleep 41.25) &\nsleep 41.25\n")
        os.chmod(os.path.join(fake, "git"), 0o755)
        start = time.time()
        code, out, _ = run_script(SAMPLE, extra_env={"PATH": fake + ":" + os.environ["PATH"]})
        self.assertEqual(code, 0)
        self.assertLess(time.time() - start, 5)
        time.sleep(0.3)
        left = subprocess.run(["pgrep", "-f", "sleep 41.25"], capture_output=True, text=True).stdout.split()
        for pid in left:
            os.kill(int(pid), 9)
        self.assertEqual(left, [])


class Ledger(unittest.TestCase):
    def setUp(self):
        reset_state()
        self.t = time.time()
        self.a1 = int((self.t - 3600) * 1000)
        self.a2 = int((self.t - 60) * 1000)

    def total(self, anchor):
        return round(sl.spend_since(anchor, self.t + 10), 6)

    def test_transitions(self):
        rec, a1, t = sl.record_session, self.a1, self.t
        rec("s-a", 0.0, a1, 100, t); rec("s-a", 5.0, a1, 100, t + 1)
        self.assertEqual(self.total(a1), 5.0)                        # new session counts its growth
        rec("s-b", 7.0, a1, 101, t); rec("s-b", 9.0, a1, 101, t + 1)
        self.assertEqual(self.total(a1), 7.0)                        # first seen mid-way: earlier cost not counted
        rec("s-a", 0.0, a1, 200, t + 2); rec("s-a", 3.0, a1, 200, t + 3)
        self.assertEqual(self.total(a1), 10.0)                       # resumed in a new process, cost restarted
        rec("s-b", 9.0, a1, 300, t + 4); rec("s-b", 10.0, a1, 300, t + 5)
        self.assertEqual(self.total(a1), 11.0)                       # resumed with its cost restored
        rec("s-a", 1.0, a1, 200, t + 6)
        self.assertEqual(self.total(a1), 11.0)                       # older overlapping run is ignored
        rec("s-a", 2.0, a1, None, t + 8)
        self.assertEqual(self.total(a1), 11.0)                       # run without a claude pid records nothing
        rec("s-a", 6.0, self.a2, 200, t + 20)
        self.assertEqual(self.total(self.a2), 3.0)                   # after a /usage sync only new spend counts

    def test_runs_without_pid_do_not_double_count(self):
        a, t, rec = self.a2, self.t, sl.record_session
        rec("s-p", 5.0, a, 500, t); rec("s-p", 10.0, a, 500, t + 1)
        rec("s-p", 7.0, a, None, t + 2); rec("s-p", 11.0, a, None, t + 3)
        rec("s-p", 11.0, a, 500, t + 4)
        self.assertEqual(self.total(a), 6.0)
        self.assertFalse([n for n in os.listdir(sl.SESSIONS_DIR) if n.startswith("s-p.0")])

    def test_two_live_processes_share_a_session(self):
        a, t = self.a2, self.t
        for i in range(6):   # e.g. a session resumed while still open in another terminal
            sl.record_session("s-x", 10.5 + i / 10, a, 300, t + i)
            sl.record_session("s-x", 10.2 + i / 10, a, 400, t + i)
        self.assertAlmostEqual(self.total(a), 1.0, places=6)

    def test_corrupt_and_hostile(self):
        with open(os.path.join(sl.SESSIONS_DIR, "s-f.json"), "w") as f:
            f.write("{not json")
        sl.record_session("s-f", 4.0, self.a2, 1, self.t); sl.record_session("s-f", 4.5, self.a2, 1, self.t + 1)
        with open(os.path.join(sl.SESSIONS_DIR, "s-g.json"), "w") as f:
            json.dump({"anchor": True, "base": "x"}, f)
        self.assertEqual(self.total(self.a2), 0.5)
        for sid in ("../../evil", "a/b", "", None, 5, "x" * 200, "ok\nno", ".hidden", "abc\n"):
            sl.record_session(sid, 1.0, self.a2, 1, self.t)
        self.assertFalse(os.path.exists(os.path.join(HOME, "evil.json")))
        self.assertEqual(self.total(self.a2), 0.5)
        for cost in (None, -5):
            sl.record_session("s-h", cost, self.a2, 1, self.t)
        self.assertFalse(os.path.exists(os.path.join(sl.SESSIONS_DIR, "s-h.json")))

    def test_anchor_loading(self):
        write_usage(3161, 100000, self.a2)
        anchor = sl.load_anchor()
        self.assertEqual(anchor, {"used": 31.61, "cap": 1000.0, "at_ms": self.a2})
        with open(os.path.join(HOME, ".claude.json"), "w") as f:
            f.write('{"cachedUsageUti')                                # half-written by Claude Code
        self.assertEqual(sl.load_anchor(), anchor)
        write_usage(3161, 100000, 10 ** 16)                          # fetch time far in the future
        self.assertEqual(sl.load_anchor(), anchor)
        os.unlink(os.path.join(sl.STATE_DIR, "anchor.json"))
        self.assertIsNone(sl.load_anchor())

    def test_concurrent_writers_and_readers(self):
        code = ("import importlib.util,sys,time;s=importlib.util.spec_from_file_location('m',%r);"
                "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);a=int(sys.argv[2])\n"
                "for i in range(150):\n"
                " if sys.argv[1]=='r': m.spend_since(a,time.time()); m.load_anchor()\n"
                " else: m.record_session(sys.argv[1],float(sys.argv[3])+i,a,int(sys.argv[4]),time.time())\n") % SCRIPT
        env = dict(os.environ, HOME=HOME)
        for _ in range(3):
            reset_state()
            args = [["solo-%d" % w, str(w * 10), str(1000 + w)] for w in range(4)]
            args += [["shared", "0", "2000"]] * 2      # two overlapping runs of one session
            args += [["r", "0", "0"]] * 3
            procs = [subprocess.Popen([sys.executable, "-c", code, a[0], str(self.a2)] + a[1:],
                                      stderr=subprocess.PIPE, env=env) for a in args]
            errors = [p.communicate(timeout=60)[1].decode() for p in procs]
            self.assertEqual([e for e in errors if e.strip()], [])
            self.assertTrue(all(p.returncode == 0 for p in procs))
            later = time.time() + 400                   # one settled observation per session
            for w in range(4):
                sl.record_session("solo-%d" % w, w * 10 + 149.0, self.a2, 1000 + w, later)
            sl.record_session("shared", 149.0, self.a2, 2000, later)
            self.assertEqual(round(sl.spend_since(self.a2, time.time()), 6), 5 * 149.0)


class Helpers(unittest.TestCase):
    def test_xterm256_mapping(self):
        self.assertTrue(232 <= sl._xterm256(sl.INK) <= 235)          # near-black lands on the grey ramp
        self.assertEqual(sl._xterm256(sl.YELLOW), 220)
        self.assertEqual(sl._xterm256((255, 255, 255)), 231)

    def test_clean_keeps_text_but_drops_controls(self):
        family = "\N{MAN}\N{ZERO WIDTH JOINER}\N{WOMAN}\N{ZERO WIDTH JOINER}\N{GIRL}"
        self.assertEqual(sl.clean(family), family)
        self.assertEqual(sl.clean("my  project"), "my  project")
        self.assertEqual(sl.clean("a\N{RIGHT-TO-LEFT OVERRIDE}b\N{RIGHT-TO-LEFT ISOLATE}c\nd\x1b[31m"), "a b c d [31m")

    def test_num_and_width(self):
        self.assertIsNone(sl.num(10 ** 400))
        self.assertIsNone(sl.num(True))
        self.assertEqual(sl.width("\N{CLOUD}\N{VARIATION SELECTOR-16}"), 2)
        self.assertEqual(sl.width("\N{CJK UNIFIED IDEOGRAPH-65E5}a"), 3)


class BudgetLine(unittest.TestCase):
    MID = datetime.datetime(2026, 12, 15, 12, tzinfo=datetime.timezone.utc).timestamp()

    def line(self, used, at_offset, now, bridged=0.0, level=0):
        anchor = {"used": used, "cap": 1000.0, "at_ms": int((now - at_offset) * 1000)}
        return visible(sl.line3(anchor, bridged, now, level))

    def test_verdicts(self):
        early = datetime.datetime(2026, 12, 2, 6, tzinfo=datetime.timezone.utc).timestamp()
        self.assertIn("aim", self.line(31.61, 60, early, bridged=2.0))
        self.assertIn("\N{ALMOST EQUAL TO}", self.line(31.61, 60, early, bridged=2.0))
        self.assertIn("slow to", self.line(600.0, 3600, self.MID))
        self.assertIn("on pace", self.line(300.0, 3600, self.MID))
        self.assertIn("cap reached", self.line(1010.0, 60, self.MID))
        self.assertNotIn("lasts", self.line(1010.0, 60, self.MID))
        self.assertIn("synced 3d", self.line(300.0, 3 * 86400, self.MID, level=1))

    def test_last_day_shows_whats_left(self):
        last = datetime.datetime(2026, 12, 31, 12, tzinfo=datetime.timezone.utc).timestamp()
        self.assertIn("$10 left", self.line(990.0, 60, last))

    def test_new_month_asks_for_sync(self):
        jan = datetime.datetime(2027, 1, 1, 0, 30, tzinfo=datetime.timezone.utc).timestamp()
        self.assertIn("open /usage", self.line(600.0, 3600, jan))

    def test_runway_survives_narrow_width(self):
        anchor = {"used": 600.0, "cap": 1000.0, "at_ms": int((self.MID - 3600) * 1000)}
        out = visible(sl.fit(lambda lv: sl.line3(anchor, 0, self.MID, lv), 56, levels=7))
        self.assertIn("lasts", out)
        self.assertLessEqual(sl.width(out), 56)


if __name__ == "__main__":
    unittest.main()
