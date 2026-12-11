# github selftest helpers: a throwaway HOME/XDG dirs, fake notify-send/zunder first in PATH, a scripted HTTP opener, syslog capture.
import contextlib, io, json, os, stat, syslog, tempfile, urllib.error
from email.message import Message
from pathlib import Path

import core as C

FIXTURE = Path(__file__).with_name("fixture.json")
LOG = '''printf "%s" "${0##*/}" >>"$FAKE_LOG"; for a in "$@"; do printf "\\t%s" "$a" >>"$FAKE_LOG"; done; echo >>"$FAKE_LOG"'''
SCRIPTS = {
    "notify-send": LOG + '\nexit "${FAKE_NOTIFY_RC:-0}"',
    "zunder": LOG,
}
ENV_KEYS = ("PATH", "HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "FAKE_LOG", "FAKE_NOTIFY_RC")


def shared_bin():
    if not hasattr(shared_bin, "path"):
        shared_bin.dir = tempfile.TemporaryDirectory(prefix="github-st-bin-")
        shared_bin.path = Path(shared_bin.dir.name).resolve()
        for name, body in SCRIPTS.items():
            path = shared_bin.path / name
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return shared_bin.path


class World:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.bin = shared_bin()
        (self.root / "home").mkdir()
        (self.root / "state").mkdir()
        (self.root / "cache").mkdir()
        self.log = self.root / "calls.log"
        self.log.write_text("")

    def calls(self, name=None):
        rows = [tuple(line.split("\t")) for line in self.log.read_text().splitlines()]
        return [r for r in rows if name is None or r[0] == name]
    def reset(self): self.log.write_text("")
    def toasts(self):
        out = []
        for c in self.calls("notify-send"):
            parts = [p for p in c[1:] if p != "-a" and p != "GitHub" and p != "--"]
            out.append("|".join(parts))
        return out
    def token_file(self): return self.root / "state" / "zunder-github" / "token"
    def cache_file(self, name): return self.root / "cache" / "zunder-github" / name


@contextlib.contextmanager
def world():
    with tempfile.TemporaryDirectory(prefix="github-st-") as d:
        w = World(d)
        old = {k: os.environ.get(k) for k in ENV_KEYS}
        os.environ.pop("FAKE_NOTIFY_RC", None)
        os.environ.update(PATH=f"{w.bin}:{os.environ['PATH']}", HOME=str(w.root / "home"),
                           XDG_STATE_HOME=str(w.root / "state"), XDG_CACHE_HOME=str(w.root / "cache"), FAKE_LOG=str(w.log))
        try:
            yield w
        finally:
            for k, v in old.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v


class Syslog:
    def __enter__(self):
        self.lines, self.real = [], syslog.syslog
        syslog.syslog = self.lines.append
        return self.lines
    def __exit__(self, *exc): syslog.syslog = self.real


class FakeResponse:
    def __init__(self, status, headers, body):
        self.status, self.headers = status, Message()
        for k, v in (headers or {}).items(): self.headers[k] = v
        self._body = body if isinstance(body, bytes) else json.dumps(body).encode()
    def read(self, n=-1): return self._body
    def __enter__(self): return self
    def __exit__(self, *exc): return False


class FakeOpener:
    """Scripted replacement for core.OPENER: pops one scripted response/exception per .open() call."""
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []
    def open(self, req, timeout=None):
        self.calls.append(req)
        if not self.responses: raise AssertionError("FakeOpener: no scripted response left")
        item = self.responses.pop(0)
        if isinstance(item, BaseException): raise item
        status, headers, body = item
        if status >= 300 and status != 200:
            resp = FakeResponse(status, headers, body)
            raise urllib.error.HTTPError(req.full_url, status, "", resp.headers, io.BytesIO(resp._body))
        return FakeResponse(status, headers, body)


class NetworkFence:
    def open(self, req, timeout=None): raise AssertionError(f"network in selftest: {req.full_url}")


@contextlib.contextmanager
def fake_opener(*responses):
    old = C.OPENER
    C.OPENER = FakeOpener(*responses)
    try:
        yield C.OPENER
    finally:
        C.OPENER = old


def fixture():
    return json.loads(FIXTURE.read_text())
def titles(rows): return [r["title"] for r in rows]
