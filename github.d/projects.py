# github projects: viewer's own ProjectV2 list/detail, normalisation, rows, close/reopen. Raycast's own extension
# exposes Projects as list/filter/close/reopen/detail only — no per-item field editing (status/assignee/etc.),
# even though GitHub's API supports that too, so this port matches that scope exactly (user decision).
import shlex

import core as C
import gql as G

MAX_PROJECTS, MAX_README = 50, 4000
# nf-oct codepoints from Nerd Fonts' glyphnames.json (Supplementary PUA-A, drift-checked against upstream)
GLYPH_PROJECT = {"open": chr(0xF502), "closed": chr(0xF4F4)}  # oct-project, oct-no_entry


def glyph_of(item): return GLYPH_PROJECT["closed" if item["closed"] else "open"]


# ═══ normalise a GraphQL ProjectV2 node (api/project.graphql's ProjectFields fragment, minus `views`/`number`
# which this port doesn't surface)
def norm(raw):
    if (not isinstance(raw, dict) or not raw.get("id") or not raw.get("url")
            or not isinstance(raw.get("closed"), bool)): raise C.GitHubError("unexpected answer from GitHub")
    return {"id": raw["id"], "title": raw.get("title") or "(untitled)", "description": raw.get("shortDescription") or "",
            "public": bool(raw.get("public")), "closed": raw["closed"], "url": raw["url"],
            "creator": (raw.get("creator") or {}).get("login") or "", "created": C.parse_iso(raw.get("createdAt")),
            "updated": C.parse_iso(raw.get("updatedAt")), "can_close": bool(raw.get("viewerCanClose")),
            "can_reopen": bool(raw.get("viewerCanReopen")), "can_update": bool(raw.get("viewerCanUpdate")),
            "readme": raw.get("readme") or ""}


# ═══ rows + detail view (matches Raycast's ProjectActions/ProjectDetail 1:1, minus per-item field editing)
def close_reopen_actions(item):
    out = []
    if item["can_update"] and item["can_close"] and not item["closed"]:
        out.append({"title": "Close Project", "run": C.then(C.me("--act", "project-close", item["id"]), "project ")})
    if item["can_update"] and item["can_reopen"] and item["closed"]:
        out.append({"title": "Reopen Project", "run": C.then(C.me("--act", "project-reopen", item["id"]), "project ")})
    return out
def actions_of(item):
    return [{"title": "Show Details", "fill": f"github project details {item['id']} "}] + close_reopen_actions(item) + [{"title": "Copy URL", "copy": item["url"]}]
def preview_of(item):
    lines = [f"{'Public' if item['public'] else 'Private'} project", f"Status   : {'Closed' if item['closed'] else 'Open'}",
             f"Creator  : {item['creator'] or '?'}"]
    body = item["readme"].strip()
    lines += ["", body[:MAX_README] + ("…" if len(body) > MAX_README else "")] if body else ["", "> No README provided."]
    return "\n".join(lines)
def row(item, now=None):
    hint = "Closed" if item["closed"] else "Open"
    return C.R(item["title"], item["description"], {"run": "xdg-open " + shlex.quote(item["url"])}, hint, glyph_of(item), actions_of(item), preview=preview_of(item))
def detail_row(item):
    # drops "Show Details" (the detail-only view, matching pickers.py's merge_view/commits_view convention of not
    # re-offering a path back to the view already showing — a no-op entry would be superfluous here, caught in review)
    actions = close_reopen_actions(item) + [{"title": "Copy URL", "copy": item["url"]}]
    return C.R(item["title"], item["description"], {"run": "xdg-open " + shlex.quote(item["url"])},
               "Closed" if item["closed"] else "Open", glyph_of(item), actions, preview=preview_of(item))


# ═══ "my" (viewer.projectsV2, cached) / single-project detail / local filter
def fetch_my():
    def go(): return G.viewer_projects(MAX_PROJECTS)
    return [norm(n) for n in C.cached(C.cache_key("my-projects"), go)]
def fetch_one(node_id): return norm(G.project_details(node_id))
def filter_local(items, words):
    words = [w.lower() for w in words if w]
    if not words: return items
    def hay(i): return " ".join([i["title"], i["description"]]).lower()
    return [i for i in items if all(w in hay(i) for w in words)]
