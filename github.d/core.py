# github core: REST + GraphQL over stdlib urllib, token file I/O, rate limits, rows and toasts.
import calendar, hashlib, html, json, os, re, shlex, shutil, subprocess, sys, syslog, time, traceback, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API, GRAPHQL, API_VERSION = "https://api.github.com", "https://api.github.com/graphql", "2022-11-28"
TIMEOUT, CACHE_TTL, MAX_RESPONSE, MAX_MESSAGE, MAX_PREVIEW = 10, 300, 8 << 20, 200, 4000
TOKEN_RE = re.compile(r"(?:gh[po]_[A-Za-z0-9]{36,251}|github_pat_[A-Za-z0-9_]{22,244})")
LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
REPO_RE = re.compile(rf"{LOGIN_RE.pattern}/[A-Za-z0-9_.-]{{1,100}}")
REF_RE = re.compile(rf"({REPO_RE.pattern})#([0-9]{{1,10}})")
NODE_RE = re.compile(r"[A-Za-z0-9_=]{1,100}")
NO_CHARS = {"Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn"}
G, G_LOGIN, G_LOGOUT, G_KEY, G_ERR = (chr(c) for c in (0xF09B, 0xF0342, 0xF0343, 0xF0306, 0xF0028))
SELF_PATH = os.path.realpath(sys.argv[0])
SELF = shlex.quote(SELF_PATH)
ZUNDER_FALLBACK = "~/.cache/zunder-trial/zunder-0.3.6/zunder"


# ═══ text
def clean(s): return "".join(c for c in re.sub(r"\s+", " ", str(s)) if c.isprintable()).strip()
def clean_preview(s, n=MAX_PREVIEW):
    s = "".join(c if c in "\n\t" else " " if c in "<>&" or unicodedata.category(c) in NO_CHARS else c for c in str(s))
    return s if len(s) <= n else s[:n - 1] + "…"


# ═══ files: token, cache
def xdg(var, default): return Path(os.environ.get(var) or Path.home() / default)
def state_dir(): return xdg("XDG_STATE_HOME", ".local/state") / "zunder-github"
def token_path(): return state_dir() / "token"
def cache_dir(): return xdg("XDG_CACHE_HOME", ".cache") / "zunder-github"
def atomic_write(path, text):
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
def write_token(tok):
    state_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic_write(token_path(), tok + "\n")
def read_token():
    try: tok = token_path().read_text().strip()
    except (FileNotFoundError, ValueError): return None
    return tok if TOKEN_RE.fullmatch(tok) else None
def clear_cache():
    for f in cache_dir().glob("*.json"): f.unlink(missing_ok=True)
def cached(name, fetch):
    f = cache_dir() / name
    try:
        if time.time() - f.stat().st_mtime < CACHE_TTL: return json.loads(f.read_text())
    except (OSError, ValueError): pass
    data = fetch()
    try:
        cache_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_write(f, json.dumps(data))
    except OSError: pass
    return data


# ═══ errors
class GitHubError(Exception):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status
class BadToken(GitHubError): pass
class RateLimited(GitHubError):
    def __init__(self, message, status=0, wait=None):
        super().__init__(message, status)
        self.wait = wait


# ═══ HTTP: GitHub never redirects on a token-bearing request
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
OPENER = urllib.request.build_opener(NoRedirect)
def parse(raw, strict=True):
    try: return json.loads(raw) if raw else {}
    except ValueError:
        if strict: raise GitHubError("unreadable answer from GitHub")
        return {}
def request(method, url, token, body=None):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": API_VERSION, "User-Agent": "zunder-github"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with OPENER.open(req, timeout=TIMEOUT) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, parse(r.read(MAX_RESPONSE))
    except urllib.error.HTTPError as e:
        h = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        return e.code, h, parse(e.read(MAX_RESPONSE), False)
    except (OSError, ValueError) as e:
        raise GitHubError(f"GitHub is unreachable ({type(e).__name__}: {e})"[:MAX_MESSAGE])
def rate_wait(status, headers):
    if status not in (403, 429): return None
    retry = headers.get("retry-after")
    if retry is not None:
        try: return int(retry)
        except ValueError: return 60
    remaining, reset = headers.get("x-ratelimit-remaining"), headers.get("x-ratelimit-reset")
    if remaining == "0" and reset is not None:
        try: return max(0, int(reset) - int(time.time()))
        except ValueError: return 60
    return 60 if status == 429 else None
def fmt_wait(seconds):
    return f"{seconds // 60} min" if seconds >= 120 else f"{seconds} s"
def checked(status, headers, data):
    if 200 <= status < 300: return data
    wait = rate_wait(status, headers)
    if wait is not None: raise RateLimited(f"rate limited, retry in {fmt_wait(wait)}", status, wait)
    if status == 401: raise BadToken("GitHub rejected the token", status)
    message = clean(data.get("message") or "") if isinstance(data, dict) else ""
    raise GitHubError((message or f"HTTP {status}")[:MAX_MESSAGE], status)
def rest(method, path, params=None, body=None, token=None):
    token = token or read_token()
    if not token: raise GitHubError("not signed in: github setup")
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    return checked(*request(method, url, token, body))
def search(query, sort="updated", order="desc", per_page=30, page=1):
    data = rest("GET", "/search/issues", params={"q": query, "sort": sort, "order": order, "per_page": per_page, "page": page})
    if not isinstance(data, dict) or not isinstance(data.get("items"), list): raise GitHubError("unexpected answer from GitHub")
    return data["items"], int(data.get("total_count") or 0)
def graphql(query, variables=None):
    token = read_token()
    if not token: raise GitHubError("not signed in: github setup")
    js = checked(*request("POST", GRAPHQL, token, {"query": query, "variables": variables or {}}))
    if not isinstance(js, dict): raise GitHubError("unexpected answer from GitHub")
    errors = js.get("errors")
    if isinstance(errors, list) and errors:
        first = errors[0] if isinstance(errors[0], dict) else {}
        if str(first.get("type", "")).startswith("RATE_LIMIT"):
            raise RateLimited(clean(first.get("message") or "") or "rate limited", 200)
        raise GitHubError(clean(first.get("message") or "")[:MAX_MESSAGE] or "GitHub rejected the query")
    data = js.get("data")
    if not isinstance(data, dict): raise GitHubError("unexpected answer from GitHub")
    return data
def profile(data):
    if not isinstance(data, dict) or not LOGIN_RE.fullmatch(str(data.get("login", ""))):
        raise GitHubError("unexpected answer from GitHub")
    return {"login": data["login"], "name": clean(data.get("name") or "")[:100]}


# ═══ time, repo names, cache keys
ISO = "%Y-%m-%dT%H:%M:%SZ"
def parse_iso(s):
    try: return calendar.timegm(time.strptime(s, ISO))
    except (TypeError, ValueError): return None
def cutoff(days, now=None): return time.strftime("%Y-%m-%d", time.gmtime((now or time.time()) - days * 86400))
def age(ts, now=None):
    now = now if now is not None else time.time()
    if ts is None: return "?"
    d = now - ts
    if d < 60: return "now"
    if d < 3600: return f"{int(d // 60)}m"
    if d < 86400: return f"{int(d // 3600)}h"
    return f"{int(d // 86400)}d" if d < 7 * 86400 else time.strftime("%b %d", time.gmtime(ts))
def repo_from_url(url):
    m = re.search(r"/repos/([^/]+/[^/]+?)(?:/[a-z]+/\d+)?$", str(url or ""))
    return m.group(1) if m and REPO_RE.fullmatch(m.group(1)) else None
def valid_repo(s):
    if not REPO_RE.fullmatch(s or ""): return False
    return not all(c == "." for c in s.split("/", 1)[1])  # REPO_RE's charset allows a dot-only name (e.g. "owner/.."): reject it
def cache_key(*parts):
    return hashlib.sha256("\x00".join(str(p) for p in parts).encode()).hexdigest()[:40] + ".json"


# ═══ rows, toasts, launcher plumbing
def R(title, sub="", action=None, hint="", glyph=G, actions=(), preview=None):
    row = {"title": clean(title), "subtitle": clean(sub), "glyph": glyph, "hint": hint,
           "action": action or {"fill": "github "}, "actions": list(actions)}
    if preview is not None: row["preview"] = clean_preview(preview)
    return row
def notify(title, body=""):
    cmd = ["notify-send", "-a", "GitHub", "--", html.escape(clean(title), quote=False)]
    if body: cmd.append(html.escape(clean(body), quote=False))
    try: failed = subprocess.run(cmd, timeout=5).returncode != 0
    except (OSError, subprocess.TimeoutExpired): failed = True
    if failed: syslog.syslog(" ".join(["github:", title] + ([body] if body else []))[:1000])
def report(e):
    syslog.syslog(traceback.format_exc()[:2000])
    notify(f"github: {type(e).__name__}: {e}"[:MAX_MESSAGE])
def zunder(): return shutil.which("zunder") or os.path.expanduser(ZUNDER_FALLBACK)
def reopen(view): return f"{shlex.quote(zunder())} show {shlex.quote('github ' + view)}"
def me(*args): return " ".join([SELF] + [shlex.quote(a) for a in args])
def then(cmd, view): return f"{cmd}; {reopen(view)}"
