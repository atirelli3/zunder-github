# github discussions: GraphQL discussion search/list, normalisation, rows, sort state. Raycast's own extension
# exposes Discussions as search/list/sort/open-in-browser only — no comment, reply, or mark-as-answer actions
# (even though GitHub's GraphQL supports them), so this port matches that scope exactly (user decision).
import shlex

import core as C
import gql as G
import notifs as N

MAX_DISCUSSIONS = 50
# Raycast's 6 sort queries (helpers/discussion.ts): a GraphQL search qualifier per key, "top" ones need a computed
# cutoff date — reuses core.py's existing cutoff() helper rather than reimplementing date arithmetic.
SORTS = {"latest": ("latest", None, "Latest Activity"), "created": ("created", None, "Date Created"),
         "top_day": ("top", 1, "Top: Past Day"), "top_week": ("top", 7, "Top: Past Week"),
         "top_month": ("top", 30, "Top: Past Month"), "top_year": ("top", 365, "Top: Past Year"),
         "top_all": ("top", None, "Top: All")}


def sort_query(key):
    kind, days, _ = SORTS[key]
    if kind == "latest": return "sort:latest"
    if kind == "created": return "sort:date_created"
    return "sort:top" if days is None else f"sort:top created:>={C.cutoff(days)}"


# ═══ sort state (`github discussion sort`, the `obs sort` pattern)
def sort_path(): return C.state_dir() / "sort-discussion"
def load_sort():
    try: value = sort_path().read_text().strip()
    except (FileNotFoundError, OSError): return "latest"
    return value if value in SORTS else "latest"
def save_sort(value):
    if value not in SORTS: raise C.GitHubError("unknown sort order")
    C.state_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    C.atomic_write(sort_path(), value + "\n")


# ═══ normalise a GraphQL Discussion node (api/discussion.graphql's DiscussionFields fragment)
def norm(raw):
    if not isinstance(raw, dict) or not raw.get("id") or not raw.get("url"): raise C.GitHubError("unexpected answer from GitHub")
    repo = (raw.get("repository") or {}).get("nameWithOwner") or "?"
    if not C.REPO_RE.fullmatch(repo): repo = "?"
    return {"id": raw["id"], "title": raw.get("title") or "(untitled)", "repo": repo,
            "category": (raw.get("category") or {}).get("name") or "", "url": raw["url"],
            "upvotes": raw.get("upvoteCount") or 0, "comments": (raw.get("comments") or {}).get("totalCount") or 0,
            "answered": bool(raw.get("answer")), "author": (raw.get("author") or {}).get("login") or "",
            "updated": C.parse_iso(raw.get("publishedAt"))}


# ═══ rows (Open in Browser, Copy URL — the full Raycast DiscussionListItem action set)
def glyph_of(item): return N.GLYPH["discussion"]
def row(item, now=None):
    sub = " · ".join(p for p in (item["repo"], item["category"]) if p)
    actions = [{"title": "Copy URL", "copy": item["url"]}]
    preview = "\n".join([("Answered" if item["answered"] else "Unanswered"), f"▲ {item['upvotes']} · {item['comments']} comments"])
    return C.R(item["title"], sub, {"run": "xdg-open " + shlex.quote(item["url"])}, C.age(item["updated"], now),
               glyph_of(item), actions, preview=preview)


# ═══ "my" (author:@me, cached) / search (GraphQL, the ⏎ trigger) / local filter
def fetch_my():
    def go(): return G.search_discussions(f"author:@me {sort_query(load_sort())}".strip(), MAX_DISCUSSIONS)
    return [norm(n) for n in C.cached(C.cache_key("my-discussions", load_sort()), go)]
def do_search(text):
    query = f"{sort_query(load_sort())} {text}".strip()
    return [norm(n) for n in G.search_discussions(query, MAX_DISCUSSIONS)]
def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["title"], i["repo"], i["category"]]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]
