# github notifs: notification-thread normalisation from REST, rows, URL resolution.
import re
import shlex

import core as C

# nf-oct codepoints from Nerd Fonts' glyphnames.json (Supplementary PUA-A, drift-checked against upstream)
GLYPH = {"issue": chr(0xF41B), "pr": chr(0xF407), "commit": chr(0xF417), "release": chr(0xF412),
         "discussion": chr(0xF442), "checksuite": chr(0xF500), "invitation": chr(0xF42F), "other": chr(0xF476)}
TYPE_KEY = {"Issue": "issue", "PullRequest": "pr", "Commit": "commit", "Release": "release",
            "Discussion": "discussion", "CheckSuite": "checksuite", "RepositoryInvitation": "invitation"}
REASON_LABEL = {"assign": "Assigned", "author": "You created this", "ci_activity": "CI activity", "comment": "New comment",
                "invitation": "Invitation", "manual": "Subscribed", "mention": "Mentioned", "review_requested": "Review requested",
                "security_alert": "Security alert", "state_change": "State changed", "subscribed": "Watching", "team_mention": "Team mentioned"}
URL_SEGMENT = {"issues": "issues", "pulls": "pull", "commits": "commit"}
FALLBACK_PATH = {"release": "releases", "discussion": "discussions", "checksuite": "actions", "invitation": "invitations"}
API_SUBJECT_RE = re.compile(r"/(issues|pulls|commits)/([^/]+)$")
MAX_NOTIFS = 50


def resolve_url(repo, kind, api_url):
    """Returns (url, exact): exact is False when the url is a repo-level fallback, not the specific thread."""
    m = API_SUBJECT_RE.search(api_url or "")
    if m: return f"https://github.com/{repo}/{URL_SEGMENT[m.group(1)]}/{m.group(2)}", True
    return f"https://github.com/{repo}" + (f"/{FALLBACK_PATH[kind]}" if kind in FALLBACK_PATH else ""), False
def norm(raw):
    if not isinstance(raw, dict): raise C.GitHubError("unexpected answer from GitHub")
    thread_id = str(raw.get("id") or "")
    if not thread_id.isdigit(): raise C.GitHubError("unexpected answer from GitHub")
    subject = raw.get("subject") or {}
    repo = (raw.get("repository") or {}).get("full_name") or "?"
    if not C.REPO_RE.fullmatch(repo): repo = "?"
    kind = TYPE_KEY.get(subject.get("type"), "other")
    html_url, exact = resolve_url(repo, kind, subject.get("url") or "")
    return {"id": thread_id, "repo": repo, "title": subject.get("title") or "(untitled)", "kind": kind,
            "reason": raw.get("reason") or "", "unread": bool(raw.get("unread")), "updated": C.parse_iso(raw.get("updated_at")),
            "html_url": html_url, "exact_url": exact}
def glyph_of(item): return GLYPH.get(item["kind"], GLYPH["other"])


def row(item, now=None):
    sub = f"{item['repo']} · {REASON_LABEL.get(item['reason'], item['reason'] or '?')}" + ("" if item["exact_url"] else " · opens the repo page, not the exact item")
    then = "notifications "
    actions = [{"title": "Mark as Read", "run": C.then(C.me("--act", "notif-read", item["id"]), then)},
               {"title": "Mark as Done", "run": C.then(C.me("--act", "notif-done", item["id"]), then)},
               {"title": "Unsubscribe", "run": C.then(C.me("--act", "notif-unsubscribe", item["id"]), then)},
               {"title": "Ignore Thread", "run": C.then(C.me("--act", "notif-ignore", item["id"]), then)},
               {"title": "Copy URL", "copy": item["html_url"]}]
    return C.R(item["title"], sub, {"run": "xdg-open " + shlex.quote(item["html_url"])}, C.age(item["updated"], now), glyph_of(item), actions)


def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["title"], i["repo"]]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]
def fetch_list(all_=False):
    def go():
        data = C.rest("GET", "/notifications", {"all": "true" if all_ else "false", "per_page": MAX_NOTIFS})
        if not isinstance(data, list): raise C.GitHubError("unexpected answer from GitHub")
        return data
    return [norm(r) for r in C.cached(C.cache_key("notifications", all_), go)]
