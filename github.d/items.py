# github items: PR/issue normalisation from REST, rows, previews, "my" lists, search, local filter, sort state.
import core as C

SECTIONS_PR = (("authored", "is:pr author:@me archived:false is:open", "Open"),
               ("assigned", "is:pr assignee:@me archived:false is:open", "Assigned"),
               ("mentioned", "is:pr mentions:@me archived:false is:open", "Mentioned"),
               ("review_requested", "is:pr review-requested:@me archived:false is:open", "Review Requested"))
SECTIONS_ISSUE = (("authored", "is:issue author:@me archived:false is:open", "Created"),
                   ("assigned", "is:issue assignee:@me archived:false is:open", "Assigned"),
                   ("mentioned", "is:issue mentions:@me archived:false is:open", "Mentioned"))
SORTS = {"updated": ("updated", "desc", "Recently Updated"), "created": ("created", "desc", "Newest"),
         "comments": ("comments", "desc", "Most Commented"), "reactions": ("reactions", "desc", "Most Reactions")}
SORT_ORDER = ("updated", "created", "comments", "reactions")
MAX_MY, MAX_SEARCH, MAX_BODY = 50, 50, 2000


# ═══ sort state (`github pr sort` / `github issue sort`, the `obs sort` pattern)
def sort_path(kind): return C.state_dir() / f"sort-{kind}"
def load_sort(kind):
    try: value = sort_path(kind).read_text().strip()
    except FileNotFoundError: return "updated"
    except OSError: return "updated"
    return value if value in SORTS else "updated"
def save_sort(kind, value):
    if value not in SORTS: raise C.GitHubError("unknown sort order")
    C.state_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    C.atomic_write(sort_path(kind), value + "\n")


# ═══ normalise a REST search-result item (works for both /search/issues rows and a single pulls/issues GET)
def norm(raw, kind, section=""):
    if not isinstance(raw, dict): raise C.GitHubError("unexpected answer from GitHub")
    repo = C.repo_from_url(raw.get("repository_url")) or C.repo_from_url(raw.get("url")) or "?"
    is_pr = kind == "pr"
    pr_info = raw.get("pull_request") if isinstance(raw.get("pull_request"), dict) else None
    merged = bool(raw.get("merged")) or bool(pr_info and pr_info.get("merged_at"))
    if merged: state = "merged"
    elif is_pr and raw.get("draft"): state = "draft"
    elif raw.get("state") == "closed": state = "not_planned" if raw.get("state_reason") == "not_planned" else "closed"
    else: state = "open"
    return {"kind": kind, "repo": repo, "number": raw.get("number") or 0, "title": raw.get("title") or "",
            "state": state, "url": raw.get("html_url") or f"https://github.com/{repo}",
            "updated": C.parse_iso(raw.get("updated_at")), "created": C.parse_iso(raw.get("created_at")),
            "comments": raw.get("comments") or 0, "reactions": (raw.get("reactions") or {}).get("total_count") or 0, "body": raw.get("body") or "",
            "author": ((raw.get("user") or {}).get("login")) or "", "node_id": raw.get("node_id") or "",
            "labels": [l.get("name") for l in (raw.get("labels") or []) if isinstance(l, dict) and l.get("name")],
            "assignees": [a.get("login") for a in (raw.get("assignees") or []) if isinstance(a, dict) and a.get("login")],
            "milestone": ((raw.get("milestone") or {}) or {}).get("title") or "",
            "head": raw.get("head", {}).get("ref") if isinstance(raw.get("head"), dict) else "",
            "base": raw.get("base", {}).get("ref") if isinstance(raw.get("base"), dict) else "",
            "mergeable": raw.get("mergeable"), "mergeable_state": raw.get("mergeable_state") or "",
            "auto_merge": raw.get("auto_merge") if isinstance(raw.get("auto_merge"), dict) else None,
            "section": section}


# nf-oct codepoints from Nerd Fonts' glyphnames.json (Supplementary PUA-A, drift-checked against upstream)
GLYPH_PR = {"open": chr(0xF407), "draft": chr(0xF4DD), "merged": chr(0xF419), "closed": chr(0xF4DC)}
GLYPH_ISSUE = {"open": chr(0xF41B), "closed": chr(0xF41D), "not_planned": chr(0xF517)}
G_BRANCH = chr(0xF418)
def glyph_of(item):
    table = GLYPH_PR if item["kind"] == "pr" else GLYPH_ISSUE
    return table.get(item["state"], table["open"])
def label_of(item):
    return {"open": "Draft" if item["state"] == "draft" else "Open", "draft": "Draft", "merged": "Merged",
            "closed": "Closed", "not_planned": "Not Planned"}[item["state"]]
def ref_of(item): return f"{item['repo']}#{item['number']}"
def actions_of(item):
    ref, kind, out = ref_of(item), item["kind"], []
    if item["state"] in ("open", "draft"):
        verb = "close-issue-completed" if kind == "issue" else "close-pr"
        out.append({"title": "Close" if kind == "issue" else "Close Pull Request", "run": C.then(C.me("--act", verb, ref), f"{kind} ")})
        if kind == "issue": out.append({"title": "Close as Not Planned", "run": C.then(C.me("--act", "close-issue-notplanned", ref), "issue ")})
        if kind == "pr" and item["state"] == "draft": out.append({"title": "Mark Ready for Review", "run": C.then(C.me("--act", "ready", ref), "pr ")})
    else:
        out.append({"title": "Reopen", "run": C.then(C.me("--act", f"reopen-{kind}", ref), f"{kind} ")})
    if kind == "pr" and item["state"] == "open":
        out += [{"title": "Merge…", "fill": f"github pr merge {ref} "}, {"title": "Auto-merge…", "fill": f"github pr automerge {ref} "},
                {"title": "Review…", "fill": f"github pr review {ref} "}, {"title": "Request Reviewers", "fill": f"github pr reviewers {ref} "}]
    out += [{"title": "Assignees", "fill": f"github {kind} assignees {ref} "}, {"title": "Labels", "fill": f"github {kind} labels {ref} "},
            {"title": "Milestone", "fill": f"github {kind} milestone {ref} "}, {"title": "Projects", "fill": f"github {kind} projects {ref} "}]
    if kind == "pr":
        out.append({"title": "Commits", "fill": f"github pr commits {ref} "})
        if item["head"]: out.append({"title": "Copy Branch Name", "copy": item["head"]})
    if kind == "issue": out.append({"title": "Create Linked Branch", "fill": f"github issue linkbranch {ref} "})
    out += [{"title": "Copy Number", "copy": str(item["number"])}, {"title": "Copy URL", "copy": item["url"]},
            {"title": "Copy Title", "copy": item["title"]}, {"title": "Copy Markdown Link", "copy": f"[#{item['number']} {item['title']}]({item['url']})"}]
    return out
def row(item, now=None):
    sub = " · ".join(p for p in (item["repo"], item["section"], f"updated {C.age(item['updated'], now)}") if p)
    return C.R(f"#{item['number']} {item['title']}", sub, {"run": "xdg-open " + __import__("shlex").quote(item["url"])},
               label_of(item), glyph_of(item), actions_of(item), preview=preview_of(item))
def preview_of(item):
    lines = [f"State     : {label_of(item)}", f"Repository: {item['repo']}", f"Author    : {item['author'] or '?'}"]
    if item["kind"] == "pr": lines.append(f"Branches  : {item['head'] or '?'} -> {item['base'] or '?'}")
    if item["auto_merge"]: lines.append(f"Auto-merge: {item['auto_merge'].get('merge_method', '?')}")
    if item["labels"]: lines.append(f"Labels    : {', '.join(item['labels'])}")
    if item["assignees"]: lines.append(f"Assignees : {', '.join(item['assignees'])}")
    if item["milestone"]: lines.append(f"Milestone : {item['milestone']}")
    lines.append(f"Comments  : {item['comments']}")
    body = item["body"].strip()
    if body: lines += ["", body[:MAX_BODY] + ("…" if len(body) > MAX_BODY else "")]
    return "\n".join(lines)


# ═══ "my" lists: a handful of small REST searches, cached together, deduplicated by (repo, number)
def fetch_my(kind):
    sections = SECTIONS_PR if kind == "pr" else SECTIONS_ISSUE
    def go():
        seen, out = set(), []
        for key, query, label in sections:
            items, _ = C.search(query, sort="updated", order="desc", per_page=MAX_MY)
            for raw in items:
                n = norm(raw, kind, label)
                dupe = (n["repo"], n["number"])
                if dupe in seen: continue
                seen.add(dupe)
                out.append(n)
        return out
    return C.cached(C.cache_key(f"my-{kind}"), go)
def sort_items(items, kind):
    field, _, _ = SORTS[load_sort(kind)]
    key = {"updated": lambda i: i["updated"] or 0, "created": lambda i: i["created"] or 0,
           "comments": lambda i: i["comments"], "reactions": lambda i: i["reactions"]}[field]
    return sorted(items, key=key, reverse=True)
def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["title"], i["repo"], i["author"]] + i["labels"]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]


# ═══ GitHub search (the ⏎ trigger, router.py decides when to call this)
def do_search(kind, text, sort="updated"):
    field, order, _ = SORTS[sort if sort in SORTS else "updated"]
    qual = "is:pr" if kind == "pr" else "is:issue"
    query = f"{qual} archived:false {text}".strip()
    items, total = C.search(query, sort=field, order=order, per_page=MAX_SEARCH)
    return [norm(r, kind, "Search") for r in items], total
