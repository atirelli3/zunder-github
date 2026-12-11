# github workflows: GitHub Actions workflow-run normalisation from REST, rows, actions, the dispatch wizard.
import shlex

import core as C
import pickers as P

MAX_RUNS, MAX_WORKFLOWS = 50, 100
# nf-oct codepoints from Nerd Fonts' glyphnames.json (Supplementary PUA-A, drift-checked against upstream)
G_WORKFLOW = chr(0xF52E)  # oct-workflow
GLYPH_RUN = {"queued": chr(0xF444), "in_progress": chr(0xF46A), "success": chr(0xF4A4),
             "failure": chr(0xF530), "cancelled": chr(0xF468), "other": chr(0xF48B)}


# ═══ status mapping (Raycast's workflow.ts Status x Conclusion matrix, collapsed to one glyph per bucket — this
# plugin's row schema has no color field to tell e.g. "neutral" from "skipped" apart, so both fall to "other")
def status_key(status, conclusion):
    if status in ("queued", "in_progress"): return status
    if status != "completed": return "other"
    if conclusion == "success": return "success"
    if conclusion in ("failure", "startup_failure"): return "failure"
    if conclusion == "cancelled": return "cancelled"
    return "other"
def status_label(status, conclusion):
    if status == "queued": return "Queued"
    if status == "in_progress": return "In Progress"
    if status != "completed": return status.replace("_", " ").title() if status else "?"
    return {"success": "Success", "failure": "Failure", "startup_failure": "Failure", "neutral": "Neutral",
            "cancelled": "Cancelled", "skipped": "Skipped", "timed_out": "Timed Out",
            "action_required": "Action Required"}.get(conclusion, conclusion.title() if conclusion else "?")
def glyph_of(item): return GLYPH_RUN[status_key(item["status"], item["conclusion"])]


# ═══ normalise a REST workflow-run object (GET /repos/{o}/{r}/actions/runs)
def norm(raw, repo):
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), int): raise C.GitHubError("unexpected answer from GitHub")
    commit = raw.get("head_commit") if isinstance(raw.get("head_commit"), dict) else {}
    return {"repo": repo, "id": raw["id"], "name": raw.get("name") or raw.get("display_title") or "?",
            "status": raw.get("status") or "", "conclusion": raw.get("conclusion") or "",
            "branch": raw.get("head_branch") or "", "sha": raw.get("head_sha") or "",
            "message": (commit.get("message") or "").split("\n", 1)[0],
            "url": raw.get("html_url") or f"https://github.com/{repo}/actions",
            "updated": C.parse_iso(raw.get("updated_at"))}


# ═══ rows + actions (matches Raycast's WorkflowRunActions 1:1, minus pin/refresh which don't apply here)
def actions_of(item):
    repo, run_id, then = item["repo"], str(item["id"]), f"workflow {item['repo']} "
    out = []
    if item["status"] == "completed":
        out.append({"title": "Rerun Workflow", "run": C.then(C.me("--act", "workflow-rerun", repo, run_id), then)})
        if item["conclusion"] != "success":
            out.append({"title": "Rerun Failed Jobs", "run": C.then(C.me("--act", "workflow-rerun-failed", repo, run_id), then)})
    if item["status"] in ("queued", "in_progress"):
        out.append({"title": "Cancel Run", "run": C.then(C.me("--act", "workflow-cancel", repo, run_id), then)})
    out.append({"title": "Delete Run", "run": C.then(C.me("--act", "workflow-delete", repo, run_id), then)})
    if item["branch"]: out.append({"title": "Copy Branch Name", "copy": item["branch"]})
    if item["sha"]: out.append({"title": "Copy Commit SHA", "copy": item["sha"][:7]})
    out.append({"title": "Copy URL", "copy": item["url"]})
    return out
def row(item, now=None):
    title = f"{item['name']}: {item['message']}" if item["message"] else item["name"]
    sub = " · ".join(p for p in (item["branch"], item["sha"][:7], f"updated {C.age(item['updated'], now)}") if p)
    return C.R(title, sub, {"run": "xdg-open " + shlex.quote(item["url"])},
               status_label(item["status"], item["conclusion"]), glyph_of(item), actions_of(item))


# ═══ "runs" / "workflows" fetch (repo-scoped, no cursor pagination — same capped-list convention as repos.py)
def fetch_runs(repo):
    owner, name = P.owner_name(repo)
    def go():
        data = C.rest("GET", f"/repos/{owner}/{name}/actions/runs", {"per_page": MAX_RUNS})
        if not isinstance(data, dict) or not isinstance(data.get("workflow_runs"), list): raise C.GitHubError("unexpected answer from GitHub")
        return data["workflow_runs"]
    return [norm(r, repo) for r in C.cached(C.cache_key("workflow-runs", repo), go)]
def fetch_workflows(repo):
    owner, name = P.owner_name(repo)
    def go():
        data = C.rest("GET", f"/repos/{owner}/{name}/actions/workflows", {"per_page": MAX_WORKFLOWS})
        if not isinstance(data, dict) or not isinstance(data.get("workflows"), list): raise C.GitHubError("unexpected answer from GitHub")
        return data["workflows"]
    return C.cached(C.cache_key("workflows", repo), go)
def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["name"], i["message"], i["branch"], i["sha"]]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]


# ═══ dispatch wizard: `<workflow file-or-id> ref:<branch> [key:value ...]` — unlike create.py's wizard (whose
# body: value runs until the next fixed keyword), workflow inputs are free-form text, so a "value runs until the
# next key" grammar would silently mis-split a value like "note:deploy to prod, status: ok" into two inputs with
# truncated/wrong data (caught in review). Each key:value pair is instead exactly one whitespace-delimited token —
# unambiguous by construction, at the cost of inputs not being able to contain spaces (acceptable: workflow_dispatch
# inputs are normally short tokens like an environment name or a version, not prose).
def split_dispatch(s):
    parts = s.split()
    if not parts: return "", {}
    workflow, kv = parts[0], {}
    for tok in parts[1:]:
        k, sep, v = tok.partition(":")
        if not sep or not k: raise C.GitHubError(f"{tok[:60]!r} must be key:value")
        k = k.lower()
        if k in kv: raise C.GitHubError(f"duplicate key {k!r}")
        kv[k] = v
    return workflow, kv
def parse_dispatch(text):
    workflow, kv = split_dispatch(text)
    if not workflow: raise C.GitHubError("need: <workflow file or id> ref:<branch> [key:value ...]")
    ref = kv.pop("ref", "")
    if not ref: raise C.GitHubError("need: ref:<branch>")
    return {"workflow": workflow, "ref": ref, "inputs": kv}
def dispatch_view(repo, text):
    if not text.strip():
        rows = [C.R("Dispatch a Workflow", "type: <file-or-id> ref:<branch> [key:value ...]", None, "", C.G)]
        try: workflows = fetch_workflows(repo)
        except C.GitHubError as e: return [C.R(f"GitHub: {e}", "", {"fill": f"github workflow {repo} "}, "error", C.G_ERR)]
        skipped = 0
        for w in workflows:
            if not isinstance(w, dict) or not w.get("path"):
                skipped += 1
                continue
            rows.append(C.R(w.get("name") or "?", w["path"].rsplit("/", 1)[-1], None, w.get("state") or "", G_WORKFLOW))
        if skipped:
            rows.append(C.R(f"{skipped} workflow(s) had an unexpected shape and aren't listed",
                             "type the filename directly to dispatch it anyway", None, "", C.G_ERR))
        return rows
    try: d = parse_dispatch(text)
    except C.GitHubError as e: return [C.R(str(e), "", None, "", C.G_ERR)]
    preview = f"Workflow : {d['workflow']}\nRef      : {d['ref']}"
    if d["inputs"]: preview += "\nInputs   : " + ", ".join(f"{k}={v}" for k, v in d["inputs"].items())
    action = {"run": C.then(C.me("--act", "workflow-dispatch", repo, text), f"workflow {repo} ")}
    return [C.R("Dispatch This Workflow", "", action, "", G_WORKFLOW, preview=preview)]
