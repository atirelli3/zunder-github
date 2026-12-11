# github router: Phase 1's keyword dispatch + the signed-in bare view, now with `pr` / `issue` trees
# (lists, search, create, pickers, detail views) added in Phase 2.
import shlex

import core as C
import create as Cr
import discussions as Di
import gql as G
import items as I
import notifs as N
import packages as Pk
import pickers as P
import projects as Pj
import repos as Rp
import setup as S
import workflows as W

SEND = "⏎"
CMDS = (("pr", "Pull Requests", I.GLYPH_PR["open"]), ("issue", "Issues", I.GLYPH_ISSUE["open"]),
        ("repo", "Repositories", Rp.GLYPH_REPO["public"]), ("notifications", "Notifications", N.GLYPH["other"]),
        ("workflow", "Workflows", W.G_WORKFLOW), ("discussion", "Discussions", N.GLYPH["discussion"]),
        ("project", "Projects", Pj.GLYPH_PROJECT["open"]), ("package", "Packages", Pk.G_PACKAGE),
        ("stats", "Stats", C.G),
        ("setup", "Change Token", C.G_KEY), ("logout", "Log Out", C.G_LOGOUT))
DETAIL_PR = {"merge": P.merge_view, "automerge": P.automerge_view, "reviewers": P.reviewers_view, "commits": P.commits_view}
REVIEW_VERDICTS = ("approve", "changes", "comment")
DETAIL_BOTH = {"assignees": P.assignees_view, "labels": P.labels_view, "milestone": P.milestone_view, "projects": P.projects_view}


def commands(prefix):
    return [C.R(title, "", {"fill": f"github {kw} "}, kw, glyph) for kw, title, glyph in CMDS if kw.startswith(prefix)]
def no_match(q):
    return C.R(f'No github command matches "{q[:60]}"', "github lists them", {"fill": "github "}, "", C.G_ERR)
def status_row():
    try:
        u = C.cached("user.json", lambda: C.profile(C.rest("GET", "/user")))
    except C.BadToken:
        return C.R("GitHub rejected the saved token", "expired or revoked: Enter pastes a new one", {"fill": "github setup "}, "error", C.G_ERR)
    except C.GitHubError as e:
        return C.R(f"GitHub: {e}", "Enter goes back", {"fill": "github "}, "error", C.G_ERR)
    return C.R(f"Signed in as {u['login']}", u["name"], {"run": "xdg-open " + shlex.quote("https://github.com/" + u["login"])}, "github.com", C.G)


# ═══ sort (`github pr sort` / `github issue sort`, the `obs sort` pattern)
def sort_view(kind, rest):
    word = rest.strip().lower()
    if word in I.SORTS:
        I.save_sort(kind, word)
        return [C.R(f"Sort set to {I.SORTS[word][2]}", "", {"fill": f"github {kind} "}, "", C.G)]
    current = I.load_sort(kind)
    return [C.R(("✓ " if key == current else "") + label, "", {"fill": f"github {kind} sort {key} "}, "", C.G)
            for key, (_, _, label) in I.SORTS.items()]


# ═══ search (⏎ trigger; `owner/repo#N` is a direct lookup)
def search_view(kind, tail):
    if not tail: return [C.R(f"Search GitHub {kind}s", f"type text, then Enter (adds {SEND}) to search", None, "", C.G)]
    if not tail.endswith(SEND):
        return [C.R(f'Search GitHub for "{tail[:60]}"', "Enter runs the search", {"fill": f"github {kind} search {tail}{SEND} "}, "", C.G)]
    body = tail[:-len(SEND)].strip()
    ref = C.REF_RE.fullmatch(body)
    if ref:
        try: return [I.row(P.fetch_item(kind, ref.group(1), int(ref.group(2))))]
        except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": f"github {kind} "}, "error", C.G_ERR)]
    if not body: return [C.R("Type something to search for", "", None, "", C.G)]
    try: items, total = I.do_search(kind, body, I.load_sort(kind))
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": f"github {kind} search "}, "error", C.G_ERR)]
    rows = [I.row(i) for i in items]
    return rows or [C.R(f'No {kind}s match "{body[:60]}"', "", {"fill": f"github {kind} search "}, "", C.G_ERR)]


# ═══ pr / issue trees
def safe(fn, *args):
    try: return fn(*args)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github "}, "error", C.G_ERR)]
def review_route(tail):
    bits = tail.split(None, 2)
    if not bits: return [C.R("Review a pull request", "type: <owner/repo#N>", None, "", C.G)]
    try: repo, number = P.parse_ref(bits[0])
    except C.GitHubError as e: return [C.R(str(e), "", {"fill": "github "}, "", C.G_ERR)]
    if len(bits) == 1: return safe(P.review_view, repo, number)
    verdict = bits[1].lower()
    if verdict not in REVIEW_VERDICTS:
        return [C.R(f"{bits[1][:30]!r} must be approve, changes or comment", "", {"fill": f"github pr review {bits[0]} "}, "", C.G_ERR)]
    body = bits[2] if len(bits) > 2 else ""
    if verdict != "approve" and not body: return [C.R(f"Type the review text for {verdict}, then Enter", "", None, "", C.G)]
    label = "Approve" if verdict == "approve" else f"Submit Review ({verdict})"
    action = {"run": C.then(C.me("--act", "review", bits[0], verdict, body), "pr ")}
    return [C.R(label, body[:100], action, "", C.G)]
def kind_router(kind, rest):
    word, _, tail = rest.partition(" ")
    word, tail = word.lower(), tail.strip()
    if word == "sort": return sort_view(kind, tail)
    if word == "search": return search_view(kind, tail)
    if word == "new": return Cr.new_pr_view(tail) if kind == "pr" else Cr.new_issue_view(tail)
    if kind == "pr" and word == "review": return review_route(tail)
    if tail:
        try: repo, number = P.parse_ref(tail)
        except C.GitHubError as e: return [C.R(str(e), "", {"fill": "github "}, "", C.G_ERR)]
        if word in DETAIL_BOTH: return safe(DETAIL_BOTH[word], kind, repo, number)
        if kind == "pr" and word in DETAIL_PR: return safe(DETAIL_PR[word], repo, number)
        if kind == "issue" and word == "linkbranch": return safe(P.linked_branch_view, repo, number)
    try: items = I.sort_items(I.fetch_my(kind), kind)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": f"github {kind} "}, "error", C.G_ERR)]
    if rest: items = I.filter_local(items, rest.split())
    rows = [I.row(i) for i in items[:I.MAX_MY]]
    if rest: rows.append(C.R(f'Search GitHub for "{rest[:60]}"', "", {"fill": f"github {kind} search {rest} "}, "", C.G))
    return rows or [C.R(f"No {kind}s match", "", {"fill": f"github {kind} "}, "", C.G_ERR)]
def pr_router(rest): return kind_router("pr", rest)
def issue_router(rest): return kind_router("issue", rest)


# ═══ repo tree
def repo_sort_view(rest):
    word = rest.strip().lower()
    if word in Rp.SORTS:
        Rp.save_sort(word)
        return [C.R(f"Sort set to {Rp.SORTS[word][2]}", "", {"fill": "github repo "}, "", C.G)]
    current = Rp.load_sort()
    return [C.R(("✓ " if key == current else "") + label, "", {"fill": f"github repo sort {key} "}, "", C.G)
            for key, (_, _, label) in Rp.SORTS.items()]
def repo_search_view(tail):
    if not tail: return [C.R("Search GitHub repositories", f"type text, then Enter (adds {SEND}) to search", None, "", C.G)]
    if not tail.endswith(SEND):
        return [C.R(f'Search GitHub for "{tail[:60]}"', "Enter runs the search", {"fill": f"github repo search {tail}{SEND} "}, "", C.G)]
    body = tail[:-len(SEND)].strip()
    if C.REPO_RE.fullmatch(body):
        try: return [Rp.row(Rp.fetch_one(body), with_readme=True)]
        except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github repo "}, "error", C.G_ERR)]
    if not body: return [C.R("Type something to search for", "", None, "", C.G)]
    try: items = Rp.do_search(body)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github repo search "}, "error", C.G_ERR)]
    rows = [Rp.row(i) for i in items]
    return rows or [C.R(f'No repositories match "{body[:60]}"', "", {"fill": "github repo search "}, "", C.G_ERR)]
def repo_router(rest):
    word, _, tail = rest.partition(" ")
    word, tail = word.lower(), tail.strip()
    if word == "sort": return repo_sort_view(tail)
    if word == "search": return repo_search_view(tail)
    if word == "starred":
        try: items = Rp.sort_items(Rp.fetch_starred())
        except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github repo "}, "error", C.G_ERR)]
        if tail: items = Rp.filter_local(items, tail.split())
        rows = [Rp.row(i) for i in items[:Rp.MAX_REPOS]]
        return rows or [C.R("No starred repositories match", "", {"fill": "github repo starred "}, "", C.G_ERR)]
    try: items = Rp.sort_items(Rp.fetch_my())
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github repo "}, "error", C.G_ERR)]
    if rest: items = Rp.filter_local(items, rest.split())
    rows = [Rp.row(i) for i in items[:Rp.MAX_REPOS]]
    if rest: rows.append(C.R(f'Search GitHub for "{rest[:60]}"', "", {"fill": f"github repo search {rest} "}, "", C.G))
    return rows or [C.R("No repositories match", "", {"fill": "github repo "}, "", C.G_ERR)]


# ═══ workflow tree
def workflow_router(rest):
    bits = rest.split(None, 1)
    if not bits: return [C.R("Open workflow runs for a repository", "type: owner/repo", None, "", C.G)]
    repo, tail = bits[0], (bits[1].strip() if len(bits) > 1 else "")
    if not C.valid_repo(repo): return [C.R(f"{repo[:60]!r} is not owner/repo", "", {"fill": "github workflow "}, "", C.G_ERR)]
    word, _, text = tail.partition(" ")
    if word.lower() == "dispatch": return W.dispatch_view(repo, text.strip())
    try: items = W.fetch_runs(repo)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": f"github workflow {repo} "}, "error", C.G_ERR)]
    if tail: items = W.filter_local(items, tail.split())
    rows = [W.row(i) for i in items[:W.MAX_RUNS]]
    if not rows: rows = [C.R("No workflow runs match", "", {"fill": f"github workflow {repo} "}, "", C.G_ERR)]
    rows.append(C.R("Dispatch a Workflow…", "", {"fill": f"github workflow {repo} dispatch "}, "", W.G_WORKFLOW))
    return rows


# ═══ discussion tree (read-only: search/list/sort/open-in-browser, matching Raycast's actual scope)
def discussion_sort_view(rest):
    word = rest.strip().lower()
    if word in Di.SORTS:
        Di.save_sort(word)
        return [C.R(f"Sort set to {Di.SORTS[word][2]}", "", {"fill": "github discussion "}, "", C.G)]
    current = Di.load_sort()
    return [C.R(("✓ " if key == current else "") + label, "", {"fill": f"github discussion sort {key} "}, "", C.G)
            for key, (_, _, label) in Di.SORTS.items()]
def discussion_search_view(tail):
    if not tail: return [C.R("Search GitHub discussions", f"type text, then Enter (adds {SEND}) to search", None, "", C.G)]
    if not tail.endswith(SEND):
        return [C.R(f'Search GitHub for "{tail[:60]}"', "Enter runs the search", {"fill": f"github discussion search {tail}{SEND} "}, "", C.G)]
    body = tail[:-len(SEND)].strip()
    if not body: return [C.R("Type something to search for", "", None, "", C.G)]
    try: items = Di.do_search(body)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github discussion search "}, "error", C.G_ERR)]
    rows = [Di.row(i) for i in items]
    return rows or [C.R(f'No discussions match "{body[:60]}"', "", {"fill": "github discussion search "}, "", C.G_ERR)]
def discussion_router(rest):
    word, _, tail = rest.partition(" ")
    word, tail = word.lower(), tail.strip()
    if word == "sort": return discussion_sort_view(tail)
    if word == "search": return discussion_search_view(tail)
    try: items = Di.fetch_my()
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github discussion "}, "error", C.G_ERR)]
    if rest: items = Di.filter_local(items, rest.split())
    rows = [Di.row(i) for i in items[:Di.MAX_DISCUSSIONS]]
    if rest: rows.append(C.R(f'Search GitHub for "{rest[:60]}"', "", {"fill": f"github discussion search {rest} "}, "", C.G))
    return rows or [C.R("No discussions match", "", {"fill": "github discussion "}, "", C.G_ERR)]


# ═══ project tree (viewer's own ProjectV2: list/filter/close/reopen/detail, matching Raycast's actual scope)
def project_details_view(node_id):
    return [Pj.detail_row(Pj.fetch_one(node_id))]
def project_router(rest):
    word, _, tail = rest.partition(" ")
    word, tail = word.lower(), tail.strip()
    if word == "details":
        if not tail: return [C.R("Open a project's details", "type: <project id>", None, "", C.G)]
        node_id = tail.split(None, 1)[0]
        if not C.NODE_RE.fullmatch(node_id): return [C.R(f"{node_id[:60]!r} is not a project id", "", {"fill": "github project "}, "", C.G_ERR)]
        return safe(project_details_view, node_id)
    state = word if word in ("all", "closed") else ""
    filter_text = tail if state else rest
    try: items = Pj.fetch_my()
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github project "}, "error", C.G_ERR)]
    if state == "closed": items = [i for i in items if i["closed"]]
    elif state != "all": items = [i for i in items if not i["closed"]]
    if filter_text: items = Pj.filter_local(items, filter_text.split())
    rows = [Pj.row(i) for i in items[:Pj.MAX_PROJECTS]]
    return rows or [C.R("No projects match", "", {"fill": "github project "}, "", C.G_ERR)]


# ═══ package tree (all 6 types, partial-failure tolerant, versions drill-down)
def package_versions_view(arg):
    if not arg: return [C.R("Show package versions", "type: <type>:<name>", None, "", C.G)]
    pkg_type, sep, name = arg.partition(":")
    if not sep or pkg_type not in Pk.PACKAGE_TYPES or not name:
        return [C.R(f"{arg[:60]!r} must be <type>:<name>", "", {"fill": "github package "}, "", C.G_ERR)]
    try:
        pkg = Pk.fetch_one(pkg_type, name)
        versions = Pk.fetch_versions(pkg_type, name)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github package "}, "error", C.G_ERR)]
    rows = [Pk.version_row(v, pkg["url"]) for v in versions]
    return rows or [C.R("No versions", "", {"fill": "github package "}, "", C.G_ERR)]
def package_router(rest):
    word, _, tail = rest.partition(" ")
    word, tail = word.lower(), tail.strip()
    if word == "versions": return package_versions_view(tail)
    try: items, failed, skipped = Pk.fetch_my()
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github package "}, "error", C.G_ERR)]
    # BadToken/RateLimited apply identically to every type, so either one is actionable the moment it's seen —
    # no need to wait for "all 6 failed" (early-exit in fetch_my() means that count may never be reached anyway).
    bad_token = next((f for f in failed.values() if f["kind"] == "bad_token"), None)
    if bad_token: return [C.R("GitHub rejected the saved token", "expired or revoked: Enter pastes a new one", {"fill": "github setup "}, "error", C.G_ERR)]
    rate_limited = next((f for f in failed.values() if f["kind"] == "rate_limited"), None)
    if rate_limited: return [C.R(f"GitHub: {rate_limited['message']}", "", {"fill": "github package "}, "error", C.G_ERR)]
    if not items and len(failed) == len(Pk.PACKAGE_TYPES):
        return [C.R("GitHub: could not load any package type", "check the read:packages token scope", {"fill": "github package "}, "error", C.G_ERR)]
    if rest: items = Pk.filter_local(items, rest.split())
    rows = [Pk.row(i) for i in items[:Pk.MAX_PACKAGES]]
    if failed:
        rows.insert(0, C.R(f"Couldn't load {', '.join(Pk.TYPE_TITLE.get(t, t) for t in failed)}",
                            "some packages may be missing from this list", {"fill": "github package "}, "", C.G_ERR))
    if skipped:
        rows.insert(0, C.R(f"{skipped} package(s) had an unexpected shape and aren't listed", "", {"fill": "github package "}, "", C.G_ERR))
    return rows or [C.R("No packages match", "", {"fill": "github package "}, "", C.G_ERR)]


# ═══ stats (one aggregate row, the `getViewerStats` query; reuses the 5-min cache like every other fetch)
def stats_count(viewer, key): return ((viewer.get(key) or {}).get("totalCount")) or 0
def stats_row():
    try: v = C.cached(C.cache_key("viewer-stats"), G.viewer_stats)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github "}, "error", C.G_ERR)]
    commits = ((v.get("contributionsCollection") or {}).get("totalCommitContributions")) or 0
    sub = f"★ {stats_count(v, 'starredRepositories')} starred · {stats_count(v, 'pullRequestsOpen')} open PRs · {stats_count(v, 'issuesOpen')} open issues"
    preview = "\n".join([
        f"Followers      : {stats_count(v, 'followers')}", f"Following      : {stats_count(v, 'following')}",
        f"Starred repos  : {stats_count(v, 'starredRepositories')}",
        f"Pull requests  : {stats_count(v, 'pullRequestsAuthored')} total, {stats_count(v, 'pullRequestsMerged')} merged, {stats_count(v, 'pullRequestsOpen')} open",
        f"Issues         : {stats_count(v, 'issuesAuthored')} total, {stats_count(v, 'issuesOpen')} open",
        f"Commit contribs: {commits} (last ~year)",
        f"Repositories   : {stats_count(v, 'ownedRepositories')} owned, {stats_count(v, 'publicRepos')} public"])
    action = {"run": "xdg-open " + shlex.quote("https://github.com/" + v["login"])}
    return [C.R(f"GitHub Stats for {v['login']}", sub, action, "github.com", C.G, preview=preview)]


# ═══ notifications
def notifications_router(rest):
    words = rest.split()
    all_ = bool(words) and words[0].lower() == "all"
    filter_words = words[1:] if all_ else words
    try: items = N.fetch_list(all_=all_)
    except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": "github notifications "}, "error", C.G_ERR)]
    unfiltered_unread = sum(1 for i in items if i["unread"])
    items = N.filter_local(items, filter_words)
    rows = [N.row(i) for i in items[:N.MAX_NOTIFS]]
    if not rows: rows = [C.R("No notifications", "", {"fill": "github notifications "}, "", C.G_ERR)]
    # GitHub's mark-all-read endpoint has no filter/repo scope: it always affects the WHOLE inbox, so this row is
    # offered only with no local filter active, never framed with a (necessarily misleading) filtered count.
    if unfiltered_unread and not filter_words:
        rows.insert(0, C.R("Mark All as Read", "the entire inbox on GitHub, not just what's shown",
                           {"run": C.then(C.me("--act", "notif-mark-all-read"), "notifications ")}, "", C.G))
    if not all_: rows.append(C.R("Show All (incl. read)", "", {"fill": "github notifications all "}, "", C.G))
    return rows


def build(raw):
    q = raw.strip()
    kw, _, rest = q.partition(" ")
    kw, rest = kw.lower(), rest.strip()
    if kw == "setup": return S.paste_rows(rest) if rest else S.login_rows()
    if kw == "logout" and not rest: return S.logout_rows()
    if C.read_token() is None: return S.login_rows()
    if kw == "pr": return pr_router(rest)
    if kw == "issue": return issue_router(rest)
    if kw == "repo": return repo_router(rest)
    if kw == "notifications": return notifications_router(rest)
    if kw == "workflow": return workflow_router(rest)
    if kw == "discussion": return discussion_router(rest)
    if kw == "project": return project_router(rest)
    if kw == "package": return package_router(rest)
    if kw == "stats" and not rest: return stats_row()
    if not q: return [status_row()] + commands("")
    return commands(kw) if not rest and commands(kw) else [no_match(q)]
