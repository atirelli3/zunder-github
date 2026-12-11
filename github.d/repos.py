# github repos: repository normalisation from REST, rows, README preview, "my"/starred fetch, search, sort state.
import base64
import os
import shlex

import core as C

SORTS = {"updated": ("pushed", "desc", "Last Updated"), "created": ("created", "desc", "Newest"),
         "stars": ("stars", "desc", "Most Stars"), "forks": ("forks", "desc", "Most Forks")}
MAX_REPOS, MAX_README = 50, 4000
GLYPH_REPO = {"public": chr(0xF401), "private": chr(0xF456)}  # nf-oct-repo, nf-oct-lock


# ═══ sort state (`github repo sort`, the `obs sort` pattern)
def sort_path(): return C.state_dir() / "sort-repo"
def load_sort():
    try: value = sort_path().read_text().strip()
    except (FileNotFoundError, OSError): return "updated"
    return value if value in SORTS else "updated"
def save_sort(value):
    if value not in SORTS: raise C.GitHubError("unknown sort order")
    C.state_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    C.atomic_write(sort_path(), value + "\n")


# ═══ normalise a REST repository object (GET /repos/{o}/{r}, /user/repos, /user/starred, /search/repositories items)
def norm(raw):
    if not isinstance(raw, dict): raise C.GitHubError("unexpected answer from GitHub")
    full = raw.get("full_name") or ""
    if not C.REPO_RE.fullmatch(full): raise C.GitHubError("unexpected answer from GitHub")
    owner, _, name = full.partition("/")
    return {"repo": full, "name": name, "owner": owner, "description": raw.get("description") or "",
            "private": bool(raw.get("private")), "stars": raw.get("stargazers_count") or 0, "forks": raw.get("forks_count") or 0,
            "language": raw.get("language") or "", "url": raw.get("html_url") or f"https://github.com/{full}",
            "clone_url": raw.get("clone_url") or f"https://github.com/{full}.git",
            "ssh_url": raw.get("ssh_url") or f"git@github.com:{full}.git",
            "updated": C.parse_iso(raw.get("pushed_at") or raw.get("updated_at")), "created": C.parse_iso(raw.get("created_at"))}
def glyph_of(item): return GLYPH_REPO["private"] if item["private"] else GLYPH_REPO["public"]


# ═══ README (plain text preview, not rendered markdown — the Phase-1 rule)
def readme_of(repo):
    owner, name = repo.split("/", 1)
    try: data = C.rest("GET", f"/repos/{owner}/{name}/readme")
    except C.RateLimited: raise
    except C.BadToken: raise
    except C.GitHubError: return ""  # a plain error (404 = no README, etc.) is not worth failing the whole preview for
    if not isinstance(data, dict) or not data.get("content"): return ""
    try: return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
    except (ValueError, TypeError): return ""
def preview_of(item, with_readme=False):
    lines = [f"{'Private' if item['private'] else 'Public'} repository"]
    if item["description"]: lines.append(item["description"])
    lines.append(f"★ {item['stars']}  fork {item['forks']}" + (f"  {item['language']}" if item["language"] else ""))
    if with_readme:
        body = readme_of(item["repo"]).strip()
        if body: lines += ["", body[:MAX_README] + ("…" if len(body) > MAX_README else "")]
    return "\n".join(lines)


# ═══ rows (list rows never fetch the README — one extra REST call per row would make a 50-repo list do 51 requests;
# only a single-item view, like a direct `owner/repo` lookup, passes with_readme=True)
def row(item, now=None, with_readme=False):
    sub = item["description"] or (f"★ {item['stars']}" + (f" · {item['language']}" if item["language"] else ""))
    hint = "Private" if item["private"] else "Public"
    dest = os.path.expanduser(f"~/Projects/{item['repo'].rsplit('/', 1)[-1]}")
    clone_cmd = f"mkdir -p ~/Projects && git clone {shlex.quote(item['clone_url'])} {shlex.quote(dest)} && cd {shlex.quote(dest)} && exec $SHELL"
    actions = [{"title": "Clone", "term": clone_cmd},
               {"title": "Star", "run": C.then(C.me("--act", "repo-star", item["repo"]), "repo ")},
               {"title": "Unstar", "run": C.then(C.me("--act", "repo-unstar", item["repo"]), "repo ")},
               {"title": "Open Issues", "fill": f"github issue search repo:{item['repo']} "},
               {"title": "Open Pull Requests", "fill": f"github pr search repo:{item['repo']} "},
               {"title": "Copy Clone URL", "copy": item["clone_url"]}, {"title": "Copy SSH Clone URL", "copy": item["ssh_url"]},
               {"title": "Copy Repository URL", "copy": item["url"]}, {"title": "Copy Repository Name", "copy": item["repo"]}]
    return C.R(item["repo"], sub, {"run": "xdg-open " + shlex.quote(item["url"])}, hint, glyph_of(item), actions,
               preview=preview_of(item, with_readme))


# ═══ "my" / starred / search
def fetch_my():
    def go():
        data = C.rest("GET", "/user/repos", {"sort": "pushed", "per_page": MAX_REPOS})
        if not isinstance(data, list): raise C.GitHubError("unexpected answer from GitHub")
        return data
    return [norm(r) for r in C.cached(C.cache_key("my-repos"), go)]
def fetch_starred():
    def go():
        data = C.rest("GET", "/user/starred", {"per_page": MAX_REPOS})
        if not isinstance(data, list): raise C.GitHubError("unexpected answer from GitHub")
        return data
    return [norm(r) for r in C.cached(C.cache_key("starred-repos"), go)]
def sort_items(items):
    field, _, _ = SORTS[load_sort()]
    key = {"pushed": lambda i: i["updated"] or 0, "created": lambda i: i["created"] or 0,
           "stars": lambda i: i["stars"], "forks": lambda i: i["forks"]}[field]
    return sorted(items, key=key, reverse=True)
def do_search(text):
    # GitHub's /search/repositories sort is one of stars/forks/help-wanted-issues/updated — no "created": best-match relevance wins then.
    field, order, _ = SORTS[load_sort()]
    sort_param = {"pushed": "updated", "stars": "stars", "forks": "forks"}.get(field)
    params = {"q": text, "per_page": MAX_REPOS}
    if sort_param: params.update(sort=sort_param, order=order)
    data = C.rest("GET", "/search/repositories", params)
    if not isinstance(data, dict) or not isinstance(data.get("items"), list): raise C.GitHubError("unexpected answer from GitHub")
    return [norm(r) for r in data["items"]]
def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["repo"], i["description"], i["language"]]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]
def fetch_one(repo):
    owner, name = repo.split("/", 1)
    return norm(C.rest("GET", f"/repos/{owner}/{name}"))
