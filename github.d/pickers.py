# github pickers: candidate lists (labels, assignees, reviewers, milestone, projects) and the detail-only views
# (merge, auto-merge, review, commits, linked branch). Everything here is read-only; verbs.py does the writing.
import shlex

import gql as G
import core as C
import items as I

MAX_CANDIDATES = 60
MORE_ROW = C.R("… more exist but aren't shown here", "narrow it down on github.com", {"fill": "github "}, "", C.G_ERR)


def parse_ref(s):
    m = C.REF_RE.fullmatch(s.strip())
    if not m: raise C.GitHubError(f"expected owner/repo#number, got {s[:60]!r}")
    return m.group(1), int(m.group(2))
def owner_name(repo):
    owner, _, name = repo.partition("/")
    return owner, name
def fetch_item(kind, repo, number):
    path = f"/repos/{repo}/{'pulls' if kind == 'pr' else 'issues'}/{number}"
    return I.norm(C.rest("GET", path), kind)
def act(verb, repo, number, *args, then): return {"run": C.then(C.me("--act", verb, f"{repo}#{number}", *args), then)}


# ═══ candidate lists (REST)
def labels_of(repo):
    owner, name = owner_name(repo)
    return C.cached(C.cache_key("labels", repo), lambda: C.rest("GET", f"/repos/{owner}/{name}/labels", {"per_page": MAX_CANDIDATES}))
def milestones_of(repo):
    owner, name = owner_name(repo)
    return C.cached(C.cache_key("milestones", repo), lambda: C.rest("GET", f"/repos/{owner}/{name}/milestones", {"state": "open", "per_page": MAX_CANDIDATES}))
def collaborators_of(repo):
    owner, name = owner_name(repo)
    return C.cached(C.cache_key("collabs", repo), lambda: C.rest("GET", f"/repos/{owner}/{name}/collaborators", {"per_page": MAX_CANDIDATES}))
def projects_of(repo):
    owner, name = owner_name(repo)
    return C.cached(C.cache_key("projects", repo), lambda: G.projects_of(owner, name))


# ═══ labels, assignees, reviewers, milestone: ✓ on applied, Enter toggles, reopens the same picker
def capped(rows, candidates, cap): return rows + [MORE_ROW] if len(candidates) >= cap else rows
def labels_view(kind, repo, number):
    item = fetch_item(kind, repo, number)
    then = f"{kind} labels {repo}#{number} "
    cands = labels_of(repo)
    rows = []
    for l in cands:
        if not isinstance(l, dict) or not l.get("name"): continue
        applied, name = l["name"] in item["labels"], l["name"]
        rows.append(C.R(("✓ " if applied else "") + name, "Enter " + ("removes" if applied else "adds"),
                         act("label-remove" if applied else "label-add", repo, number, name, then=then), "", C.G))
    return capped(rows, cands, MAX_CANDIDATES) or [C.R("No labels in this repository", "", {"fill": "github "}, "", C.G_ERR)]
def assignees_view(kind, repo, number):
    item = fetch_item(kind, repo, number)
    then = f"{kind} assignees {repo}#{number} "
    cands = collaborators_of(repo)
    rows = []
    for c in cands:
        if not isinstance(c, dict) or not c.get("login"): continue
        applied, login = c["login"] in item["assignees"], c["login"]
        rows.append(C.R(("✓ " if applied else "") + login, "Enter " + ("unassigns" if applied else "assigns"),
                         act("assignee-remove" if applied else "assignee-add", repo, number, login, then=then), "", C.G))
    return capped(rows, cands, MAX_CANDIDATES) or [C.R("No collaborators found", "", {"fill": "github "}, "", C.G_ERR)]
def reviewers_view(repo, number):
    item = fetch_item("pr", repo, number)
    then = f"pr reviewers {repo}#{number} "
    cands = collaborators_of(repo)
    rows = [C.R(c["login"], "Enter requests a review", act("review-request", repo, number, c["login"], then=then), "", C.G)
            for c in cands if isinstance(c, dict) and c.get("login") and c["login"] != item["author"]]
    return capped(rows, cands, MAX_CANDIDATES) or [C.R("No eligible reviewers", "", {"fill": "github "}, "", C.G_ERR)]
def milestone_view(kind, repo, number):
    item = fetch_item(kind, repo, number)
    then = f"{kind} milestone {repo}#{number} "
    cands = milestones_of(repo)
    rows = []
    for m in cands:
        if not isinstance(m, dict) or "number" not in m: continue
        applied = m.get("title") == item["milestone"]
        rows.append(C.R(("✓ " if applied else "") + m.get("title", "?"), "", act("milestone-set", repo, number, str(m["number"]), then=then), "", C.G))
    rows = capped(rows, cands, MAX_CANDIDATES)
    if item["milestone"]: rows.append(C.R("Clear Milestone", "", act("milestone-clear", repo, number, then=then), "", C.G))
    return rows or [C.R("No open milestones", "", {"fill": "github "}, "", C.G_ERR)]
def projects_view(kind, repo, number):
    then = f"{kind} projects {repo}#{number} "
    cands = projects_of(repo)
    rows = [C.R(p.get("title", "?"), "Enter adds this item", act("project-add", repo, number, p.get("id", ""), kind, then=then), "", C.G)
            for p in cands if isinstance(p, dict) and p.get("id")]
    return capped(rows, cands, G.PROJECTS_PER_OWNER) or [C.R("No Projects v2 found for this repository", "", {"fill": "github "}, "", C.G_ERR)]


# ═══ merge, auto-merge, review, commits, linked branch (detail views; mutations live in verbs.py)
MERGE_METHODS = ("merge", "squash", "rebase")
def merge_view(repo, number):
    item = fetch_item("pr", repo, number)
    if item["state"] != "open": return [C.R("This pull request is not open", "", {"fill": "github "}, "", C.G_ERR)]
    if item["mergeable"] is False: return [C.R("GitHub reports a merge conflict", "resolve it on github.com first", {"fill": "github "}, "", C.G_ERR)]
    rows = [C.R(f"Merge ({m})", "", act("merge", repo, number, m, then="pr "), "", I.GLYPH_PR["merged"]) for m in MERGE_METHODS]
    if item["mergeable"] is None: rows.insert(0, C.R("Mergeability still computing", "try the merge; GitHub will say if it conflicts", None, "", C.G))
    return rows
def automerge_view(repo, number):
    item = fetch_item("pr", repo, number)
    then = "pr "
    rows = [C.R(f"Enable Auto-merge ({m})", "", act("automerge-set", repo, number, m, then=then), "", C.G) for m in MERGE_METHODS]
    if item["auto_merge"]: rows.insert(0, C.R("Disable Auto-merge", "", act("automerge-clear", repo, number, then=then), "", C.G))
    return rows
def review_view(repo, number):
    ref = f"{repo}#{number}"
    return [C.R("Approve", "", {"run": C.then(C.me("--act", "review", ref, "approve", ""), "pr ")}, "", C.G),
            C.R("Request Changes", "type the review text, then Enter", {"fill": f"github pr review {ref} changes "}, "", C.G),
            C.R("Comment", "type the review text, then Enter", {"fill": f"github pr review {ref} comment "}, "", C.G)]
def commits_view(repo, number):
    owner, name = owner_name(repo)
    commits = C.rest("GET", f"/repos/{owner}/{name}/pulls/{number}/commits", {"per_page": 50})
    if not isinstance(commits, list): raise C.GitHubError("unexpected answer from GitHub")
    rows = []
    for c in commits[-30:]:
        if not isinstance(c, dict): continue
        msg = (c.get("commit") or {}).get("message", "").split("\n", 1)[0]
        sha, url = c.get("sha", "")[:7], c.get("html_url") or f"https://github.com/{repo}/commit/{c.get('sha', '')}"
        rows.append(C.R(f"{sha} {msg}", "", {"run": "xdg-open " + shlex.quote(url)}, "", C.G))
    return rows or [C.R("No commits", "", {"fill": "github "}, "", C.G_ERR)]
def linked_branch_view(repo, number):
    owner, name = owner_name(repo)
    repo_data = C.rest("GET", f"/repos/{owner}/{name}")
    default_branch = repo_data.get("default_branch", "main") if isinstance(repo_data, dict) else "main"
    return [C.R("Create Linked Branch", f"from {default_branch}", act("linkbranch-new", repo, number, default_branch, then="issue "), "", I.G_BRANCH)]
