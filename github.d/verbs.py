# github verbs: every `github --act <verb> <args>` mutation. router.py only ever builds views (read-only);
# every state change in Phase 2 goes through here: argv validated first, then REST (or GraphQL for the few
# things REST can't do), cache cleared, a toast sent. setup/logout (Phase 1) live here too.
import re
import urllib.parse

import gql as G
import core as C
import create as Cr
import pickers as P
import setup as S
import workflows as W

EVENT = {"approve": "APPROVE", "changes": "REQUEST_CHANGES", "comment": "COMMENT"}
TEXT_RE = re.compile(r"[^\x00-\x1f]{1,300}")
BODY_RE = re.compile(r"[^\x00-\x08\x0b\x0c\x0e-\x1f]{0,2000}")
NUM_RE = re.compile(r"[0-9]{1,10}")


# ═══ argv validators (one bool check per verb; the entry point refuses anything that doesn't match before running)
def is_ref(s): return bool(C.REF_RE.fullmatch(s or ""))
def is_login(s): return bool(C.LOGIN_RE.fullmatch(s or ""))
def is_node(s): return bool(C.NODE_RE.fullmatch(s or ""))
def is_text(s): return bool(TEXT_RE.fullmatch(s or ""))
def is_body(s): return isinstance(s, str) and bool(BODY_RE.fullmatch(s))
def is_num(s): return bool(NUM_RE.fullmatch(s or ""))
def is_method(s): return s in P.MERGE_METHODS
def is_verdict(s): return s in EVENT

def is_kind(s): return s in ("pr", "issue")
def is_token(s): return bool(C.TOKEN_RE.fullmatch(s or ""))
def is_text4k(s): return isinstance(s, str) and len(s) <= 4000
def is_repo(s): return C.valid_repo(s)
NOTIF_ID_RE = re.compile(r"[0-9]{1,20}")
def is_notif_id(s): return bool(NOTIF_ID_RE.fullmatch(s or ""))
RUN_ID_RE = re.compile(r"[0-9]{1,20}")
def is_run_id(s): return bool(RUN_ID_RE.fullmatch(s or ""))

VERBS = {
    "setup": (is_token,),
    "logout": (),
    "close-pr": (is_ref,), "reopen-pr": (is_ref,),
    "close-issue-completed": (is_ref,), "close-issue-notplanned": (is_ref,), "reopen-issue": (is_ref,),
    "ready": (is_ref,),
    "label-add": (is_ref, is_text), "label-remove": (is_ref, is_text),
    "assignee-add": (is_ref, is_login), "assignee-remove": (is_ref, is_login),
    "review-request": (is_ref, is_login),
    "milestone-set": (is_ref, is_num), "milestone-clear": (is_ref,),
    "project-add": (is_ref, is_node, is_kind),
    "merge": (is_ref, is_method), "automerge-set": (is_ref, is_method), "automerge-clear": (is_ref,),
    "review": (is_ref, is_verdict, is_body),
    "linkbranch-new": (is_ref, is_text),
    "pr-new": (is_text4k,), "issue-new": (is_text4k,),
    "repo-star": (is_repo,), "repo-unstar": (is_repo,),
    "notif-read": (is_notif_id,), "notif-done": (is_notif_id,),
    "notif-unsubscribe": (is_notif_id,), "notif-ignore": (is_notif_id,),
    "notif-mark-all-read": (),
    "workflow-rerun": (is_repo, is_run_id), "workflow-rerun-failed": (is_repo, is_run_id),
    "workflow-cancel": (is_repo, is_run_id), "workflow-delete": (is_repo, is_run_id),
    "workflow-dispatch": (is_repo, is_text4k),
    "project-close": (is_node,), "project-reopen": (is_node,),
}
def valid_act(a):
    if not a or a[0] not in VERBS: return False
    checks, args = VERBS[a[0]], a[1:]
    if len(args) != len(checks): return False
    return all(check(arg) for check, arg in zip(checks, args))


# ═══ dispatch
def run(verb, *args):
    try: DISPATCH[verb](*args)
    except C.GitHubError as e: C.notify(f"GitHub: {e}")
    C.clear_cache()
def ref(s): return P.parse_ref(s)
def rest_issue(repo, number, body): return C.rest("PATCH", f"/repos/{repo}/issues/{number}", body=body)
def rest_pulls(repo, number, body): return C.rest("PATCH", f"/repos/{repo}/pulls/{number}", body=body)


def do_setup(token): S.save_token(token)
def do_logout(): S.logout()
def do_close_pr(r):
    repo, n = ref(r)
    rest_pulls(repo, n, {"state": "closed"})
    C.notify(f"Closed #{n}")
def do_reopen_pr(r):
    repo, n = ref(r)
    rest_pulls(repo, n, {"state": "open"})
    C.notify(f"Reopened #{n}")
def do_close_issue(r, reason):
    repo, n = ref(r)
    rest_issue(repo, n, {"state": "closed", "state_reason": reason})
    C.notify(f"Closed #{n}")
def do_reopen_issue(r):
    repo, n = ref(r)
    rest_issue(repo, n, {"state": "open"})
    C.notify(f"Reopened #{n}")
def do_ready(r):
    repo, n = ref(r)
    item = P.fetch_item("pr", repo, n)
    if not item["node_id"]: raise C.GitHubError("could not identify this pull request")
    G.mark_ready(item["node_id"])
    C.notify(f"#{n} marked ready for review")
def do_label_add(r, name):
    repo, n = ref(r)
    C.rest("POST", f"/repos/{repo}/issues/{n}/labels", body={"labels": [name]})
    C.notify(f"Added label {name!r} to #{n}")
def do_label_remove(r, name):
    repo, n = ref(r)
    C.rest("DELETE", f"/repos/{repo}/issues/{n}/labels/{urllib.parse.quote(name, safe='')}")
    C.notify(f"Removed label {name!r} from #{n}")
def do_assignee_add(r, login):
    repo, n = ref(r)
    C.rest("POST", f"/repos/{repo}/issues/{n}/assignees", body={"assignees": [login]})
    C.notify(f"Assigned {login} to #{n}")
def do_assignee_remove(r, login):
    repo, n = ref(r)
    C.rest("DELETE", f"/repos/{repo}/issues/{n}/assignees", body={"assignees": [login]})
    C.notify(f"Unassigned {login} from #{n}")
def do_review_request(r, login):
    repo, n = ref(r)
    C.rest("POST", f"/repos/{repo}/pulls/{n}/requested_reviewers", body={"reviewers": [login]})
    C.notify(f"Requested a review from {login} on #{n}")
def do_milestone_set(r, number):
    repo, n = ref(r)
    rest_issue(repo, n, {"milestone": int(number)})
    C.notify(f"Milestone set on #{n}")
def do_milestone_clear(r):
    repo, n = ref(r)
    rest_issue(repo, n, {"milestone": None})
    C.notify(f"Milestone cleared on #{n}")
def do_project_add(r, project_id, kind):
    repo, n = ref(r)
    item = P.fetch_item(kind, repo, n)
    if not item["node_id"]: raise C.GitHubError("could not identify this item")
    added = G.add_to_project(project_id, item["node_id"])
    if not added: raise C.GitHubError("GitHub did not confirm the item was added")
    C.notify(f"Added #{n} to the project")
def do_merge(r, method):
    repo, n = ref(r)
    C.rest("PUT", f"/repos/{repo}/pulls/{n}/merge", body={"merge_method": method})
    C.notify(f"Merged #{n} ({method})")
def do_automerge_set(r, method):
    repo, n = ref(r)
    item = P.fetch_item("pr", repo, n)
    if not item["node_id"]: raise C.GitHubError("could not identify this pull request")
    G.set_automerge(item["node_id"], method.upper())
    C.notify(f"Auto-merge enabled on #{n} ({method})")
def do_automerge_clear(r):
    repo, n = ref(r)
    item = P.fetch_item("pr", repo, n)
    if not item["node_id"]: raise C.GitHubError("could not identify this pull request")
    G.clear_automerge(item["node_id"])
    C.notify(f"Auto-merge disabled on #{n}")
def do_review(r, verdict, body=""):
    repo, n = ref(r)
    if verdict != "approve" and not body: raise C.GitHubError(f"a review body is required for {verdict}")
    payload = {"event": EVENT[verdict]}
    if body: payload["body"] = body
    C.rest("POST", f"/repos/{repo}/pulls/{n}/reviews", body=payload)
    C.notify(f"Review submitted on #{n}")
def do_linkbranch_new(r, base):
    repo, n = ref(r)
    item = P.fetch_item("issue", repo, n)
    if not item["node_id"]: raise C.GitHubError("could not identify this issue")
    owner, name = P.owner_name(repo)
    ref_data = C.rest("GET", f"/repos/{owner}/{name}/git/ref/heads/{urllib.parse.quote(base, safe='')}")
    oid = (ref_data.get("object") or {}).get("sha") if isinstance(ref_data, dict) else None
    if not oid: raise C.GitHubError(f"branch {base!r} not found")
    G.create_linked_branch(item["node_id"], oid)
    C.notify(f"Linked branch created for #{n}")


def apply_extras(repo, number, kind, d):
    problems = []
    if d.get("milestone"):
        try:
            m = next((m for m in P.milestones_of(repo) if isinstance(m, dict) and m.get("title") == d["milestone"]), None)
            if m: rest_issue(repo, number, {"milestone": m["number"]})
            else: problems.append(f"milestone {d['milestone']!r} not found")
        except C.GitHubError as e: problems.append(f"milestone: {e}")
    for login in d.get("reviewers", ()):
        try: C.rest("POST", f"/repos/{repo}/pulls/{number}/requested_reviewers", body={"reviewers": [login]})
        except C.GitHubError as e: problems.append(f"reviewer {login}: {e}")
    if d.get("projects"):
        try:
            item = P.fetch_item(kind, repo, number)
            byname = {p.get("title"): p.get("id") for p in P.projects_of(repo) if isinstance(p, dict)}
            for name in d["projects"]:
                if name not in byname: problems.append(f"project {name!r} not found")
                elif not G.add_to_project(byname[name], item["node_id"]): problems.append(f"project {name!r}: not confirmed added")
        except C.GitHubError as e: problems.append(f"projects: {e}")
    if d.get("automerge"):
        try:
            item = P.fetch_item("pr", repo, number)
            G.set_automerge(item["node_id"], d["automerge"].upper())
        except C.GitHubError as e: problems.append(f"auto-merge: {e}")
    return problems
def do_pr_new(text):
    d = Cr.parse_pr(text)
    owner, name = P.owner_name(d["repo"])
    body = {"title": d["title"], "head": d["head"], "base": d["base"], "draft": d["draft"]}
    if d["body"]: body["body"] = d["body"]
    pr = C.rest("POST", f"/repos/{owner}/{name}/pulls", body=body)
    number = pr.get("number") if isinstance(pr, dict) else None
    if not number: raise C.GitHubError("GitHub did not return a pull request number")
    problems = []
    if d["labels"] or d["assignees"]:
        extra = {}
        if d["labels"]: extra["labels"] = d["labels"]
        if d["assignees"]: extra["assignees"] = d["assignees"]
        try: rest_issue(d["repo"], number, extra)
        except C.GitHubError as e: problems.append(f"labels/assignees: {e}")
    problems += apply_extras(d["repo"], number, "pr", d)
    C.notify(f"Created pull request #{number}" + (f"; {'; '.join(problems)}" if problems else ""))
def do_issue_new(text):
    d = Cr.parse_issue(text)
    owner, name = P.owner_name(d["repo"])
    body = {"title": d["title"]}
    if d["body"]: body["body"] = d["body"]
    if d["labels"]: body["labels"] = d["labels"]
    if d["assignees"]: body["assignees"] = d["assignees"]
    issue = C.rest("POST", f"/repos/{owner}/{name}/issues", body=body)
    number = issue.get("number") if isinstance(issue, dict) else None
    if not number: raise C.GitHubError("GitHub did not return an issue number")
    problems = apply_extras(d["repo"], number, "issue", d)
    C.notify(f"Created issue #{number}" + (f"; {'; '.join(problems)}" if problems else ""))


def do_repo_star(repo):
    owner, name = P.owner_name(repo)
    C.rest("PUT", f"/user/starred/{owner}/{name}", body={})
    C.notify(f"Starred {repo}")
def do_repo_unstar(repo):
    owner, name = P.owner_name(repo)
    C.rest("DELETE", f"/user/starred/{owner}/{name}")
    C.notify(f"Unstarred {repo}")
def do_notif_read(tid):
    C.rest("PATCH", f"/notifications/threads/{tid}")
    C.notify("Marked as read")
def do_notif_done(tid):
    C.rest("DELETE", f"/notifications/threads/{tid}")
    C.notify("Marked as done")
def do_notif_unsubscribe(tid):
    C.rest("DELETE", f"/notifications/threads/{tid}/subscription")
    C.notify("Unsubscribed from this thread")
def do_notif_ignore(tid):
    C.rest("PUT", f"/notifications/threads/{tid}/subscription", body={"ignored": True})
    C.notify("Thread ignored")
def do_notif_mark_all_read():
    C.rest("PUT", "/notifications", body={})
    C.notify("All notifications marked as read")


def do_workflow_rerun(repo, run_id):
    owner, name = P.owner_name(repo)
    C.rest("POST", f"/repos/{owner}/{name}/actions/runs/{run_id}/rerun")
    C.notify("Sent re-run request", "Refresh in 5-10 seconds")
def do_workflow_rerun_failed(repo, run_id):
    owner, name = P.owner_name(repo)
    C.rest("POST", f"/repos/{owner}/{name}/actions/runs/{run_id}/rerun-failed-jobs")
    C.notify("Sent re-run failed jobs request", "Refresh in 5-10 seconds")
def do_workflow_cancel(repo, run_id):
    owner, name = P.owner_name(repo)
    C.rest("POST", f"/repos/{owner}/{name}/actions/runs/{run_id}/cancel")
    C.notify("Sent cancel request", "Refresh in 10-15 seconds")
def do_workflow_delete(repo, run_id):
    owner, name = P.owner_name(repo)
    C.rest("DELETE", f"/repos/{owner}/{name}/actions/runs/{run_id}")
    C.notify("Deleted run")
def do_workflow_dispatch(repo, text):
    d = W.parse_dispatch(text)
    owner, name = P.owner_name(repo)
    body = {"ref": d["ref"]}
    if d["inputs"]: body["inputs"] = d["inputs"]
    C.rest("POST", f"/repos/{owner}/{name}/actions/workflows/{urllib.parse.quote(d['workflow'], safe='')}/dispatches", body=body)
    C.notify(f"Dispatched {d['workflow']}", f"on {d['ref']}")


def do_project_close(node_id):
    if G.update_project_status(node_id, True) is not True: raise C.GitHubError("GitHub did not confirm the project was closed")
    C.notify("Project closed")
def do_project_reopen(node_id):
    if G.update_project_status(node_id, False) is not False: raise C.GitHubError("GitHub did not confirm the project was reopened")
    C.notify("Project reopened")


DISPATCH = {
    "setup": do_setup, "logout": do_logout,
    "close-pr": do_close_pr, "reopen-pr": do_reopen_pr, "ready": do_ready,
    "close-issue-completed": lambda r: do_close_issue(r, "completed"),
    "close-issue-notplanned": lambda r: do_close_issue(r, "not_planned"),
    "reopen-issue": do_reopen_issue,
    "label-add": do_label_add, "label-remove": do_label_remove,
    "assignee-add": do_assignee_add, "assignee-remove": do_assignee_remove,
    "review-request": do_review_request,
    "milestone-set": do_milestone_set, "milestone-clear": do_milestone_clear,
    "project-add": do_project_add,
    "merge": do_merge, "automerge-set": do_automerge_set, "automerge-clear": do_automerge_clear,
    "review": do_review, "linkbranch-new": do_linkbranch_new,
    "pr-new": do_pr_new, "issue-new": do_issue_new,
    "repo-star": do_repo_star, "repo-unstar": do_repo_unstar,
    "notif-read": do_notif_read, "notif-done": do_notif_done,
    "notif-unsubscribe": do_notif_unsubscribe, "notif-ignore": do_notif_ignore,
    "notif-mark-all-read": do_notif_mark_all_read,
    "workflow-rerun": do_workflow_rerun, "workflow-rerun-failed": do_workflow_rerun_failed,
    "workflow-cancel": do_workflow_cancel, "workflow-delete": do_workflow_delete,
    "workflow-dispatch": do_workflow_dispatch,
    "project-close": do_project_close, "project-reopen": do_project_reopen,
}
