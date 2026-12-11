# github create: the `key:value` inline wizard for `pr new` / `issue new` (the mail `new <to> cc:… subject:…` pattern).
# Views here only parse + validate + preview; verbs.py re-parses the same raw text and performs the REST/GraphQL calls.
import re

import core as C
import pickers as P

KW = re.compile(r"(?i)(?:^|\s)(body|draft|automerge|reviewers|assignees|labels|milestone|projects):")
NAME_RE = re.compile(r"[^,\s]{1,100}")
MULTIWORD_RE = re.compile(r"[^,\n]{1,100}")
MERGE_METHODS = ("merge", "squash", "rebase")


def split_kv(s):
    parts = KW.split(s)
    pos, kv = parts[0], {}
    for k, v in zip((k.lower() for k in parts[1::2]), parts[2::2]):
        kv[k] = v.strip()
    return pos.strip(), kv
def names(s): return [n for n in re.split(r"[,\s]+", s.strip()) if n and NAME_RE.fullmatch(n)]
def multiword_names(s): return [n.strip() for n in s.split(",") if n.strip() and MULTIWORD_RE.fullmatch(n.strip())]
def flag(kv, key): return kv.get(key, "").lower() in ("yes", "true", "1")


def parse_pr(text):
    pos, kv = split_kv(text)
    bits = pos.split(None, 3)
    if len(bits) < 4: raise C.GitHubError("need: owner/repo head base title")
    repo, head, base, title = bits
    if not C.REPO_RE.fullmatch(repo): raise C.GitHubError(f"{repo[:60]!r} is not owner/repo")
    method = kv.get("automerge", "").lower()
    if method and method not in MERGE_METHODS: raise C.GitHubError(f"automerge: must be one of {', '.join(MERGE_METHODS)}")
    return {"repo": repo, "head": head, "base": base, "title": title, "body": kv.get("body", ""), "draft": flag(kv, "draft"),
            "automerge": method or None, "reviewers": names(kv.get("reviewers", "")), "assignees": names(kv.get("assignees", "")),
            "labels": multiword_names(kv.get("labels", "")), "milestone": kv.get("milestone", "").strip(),
            "projects": multiword_names(kv.get("projects", ""))}
def parse_issue(text):
    pos, kv = split_kv(text)
    bits = pos.split(None, 1)
    if len(bits) < 2: raise C.GitHubError("need: owner/repo title")
    repo, title = bits
    if not C.REPO_RE.fullmatch(repo): raise C.GitHubError(f"{repo[:60]!r} is not owner/repo")
    return {"repo": repo, "title": title, "body": kv.get("body", ""), "assignees": names(kv.get("assignees", "")),
            "labels": multiword_names(kv.get("labels", "")), "milestone": kv.get("milestone", "").strip(),
            "projects": multiword_names(kv.get("projects", ""))}


def check_repo(repo):
    owner, name = P.owner_name(repo)
    try: data = C.rest("GET", f"/repos/{owner}/{name}")
    except C.GitHubError: return None
    return data if isinstance(data, dict) else None
def check_branch(repo, ref):
    owner, name = P.owner_name(repo)
    try: C.rest("GET", f"/repos/{owner}/{name}/branches/{ref}")
    except C.GitHubError: return False
    return True
def check_milestone(repo, title):
    if not title: return True
    return any(isinstance(m, dict) and m.get("title") == title for m in P.milestones_of(repo))


def preview_pr(d):
    ok = check_repo(d["repo"]) is not None
    head_ok = ok and check_branch(d["repo"], d["head"])
    base_ok = ok and check_branch(d["repo"], d["base"])
    ms_ok = ok and check_milestone(d["repo"], d["milestone"])
    lines = [f"Repository : {d['repo']} {'' if ok else '(not found)'}", f"Head       : {d['head']} {'' if head_ok else '(not found)'}",
             f"Base       : {d['base']} {'' if base_ok else '(not found)'}", f"Title      : {d['title']}"]
    if d["body"]: lines.append(f"Body       : {d['body'][:200]}")
    if d["draft"]: lines.append("Draft      : yes")
    if d["automerge"]: lines.append(f"Auto-merge : {d['automerge']}")
    if d["reviewers"]: lines.append(f"Reviewers  : {', '.join(d['reviewers'])}")
    if d["assignees"]: lines.append(f"Assignees  : {', '.join(d['assignees'])}")
    if d["labels"]: lines.append(f"Labels     : {', '.join(d['labels'])}")
    if d["milestone"]: lines.append(f"Milestone  : {d['milestone']} {'' if ms_ok else '(not found)'}")
    if d["projects"]: lines.append(f"Projects   : {', '.join(d['projects'])}")
    return "\n".join(lines), ok and head_ok and base_ok and ms_ok
def preview_issue(d):
    ok = check_repo(d["repo"]) is not None
    ms_ok = ok and check_milestone(d["repo"], d["milestone"])
    lines = [f"Repository : {d['repo']} {'' if ok else '(not found)'}", f"Title      : {d['title']}"]
    if d["body"]: lines.append(f"Body       : {d['body'][:200]}")
    if d["assignees"]: lines.append(f"Assignees  : {', '.join(d['assignees'])}")
    if d["labels"]: lines.append(f"Labels     : {', '.join(d['labels'])}")
    if d["milestone"]: lines.append(f"Milestone  : {d['milestone']} {'' if ms_ok else '(not found)'}")
    if d["projects"]: lines.append(f"Projects   : {', '.join(d['projects'])}")
    return "\n".join(lines), ok and ms_ok


def new_pr_view(text):
    if not text.strip():
        return [C.R("Create Pull Request", "type: owner/repo head base title [body:] [draft:yes] [automerge:merge|squash|rebase] "
                     "[reviewers:] [assignees:] [labels:] [milestone:] [projects:]", None, "", C.G)]
    try: d = parse_pr(text)
    except C.GitHubError as e: return [C.R(str(e), "", None, "", C.G_ERR)]
    preview, ready = preview_pr(d)
    action = {"run": C.then(C.me("--act", "pr-new", text), "pr ")} if ready else None
    return [C.R("Create This Pull Request" if ready else "Fix the fields above first", "", action, "", C.G, preview=preview)]
def new_issue_view(text):
    if not text.strip():
        return [C.R("Create Issue", "type: owner/repo title [body:] [assignees:] [labels:] [milestone:] [projects:]", None, "", C.G)]
    try: d = parse_issue(text)
    except C.GitHubError as e: return [C.R(str(e), "", None, "", C.G_ERR)]
    preview, ready = preview_issue(d)
    action = {"run": C.then(C.me("--act", "issue-new", text), "issue ")} if ready else None
    return [C.R("Create This Issue" if ready else "Fix the fields above first", "", action, "", C.G, preview=preview)]
