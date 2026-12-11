# github setup: the login wizard. Paste the token straight into zunder's own search box
# (user decision 2026-11-20, overriding the pinentry pattern used by every other secret in this
# suite: see decisions.md) — it never touches argv until the user explicitly confirms the "Save
# This Token" row, same as any other typed-query action (`net connect`, `obs new`).
import shlex

import core as C

SCOPES = ("repo", "notifications", "read:org", "read:user", "read:packages", "project")
TOKEN_URL = "https://github.com/settings/tokens/new?description=zunder&scopes=" + ",".join(SCOPES)
COVERS = {"read:org": ("write:org", "admin:org"), "read:user": ("user",), "read:packages": ("write:packages",)}


def open_page_row():
    return C.R("Log in to GitHub", "opens GitHub's token page, scopes preselected", {"run": "xdg-open " + shlex.quote(TOKEN_URL)}, "step 1", C.G_LOGIN)
def paste_row():
    return C.R("Paste Token", "fills `github setup `: paste your token after it and press Enter", {"fill": "github setup "}, "step 2", C.G_KEY)
def login_rows():
    return [open_page_row(), paste_row()]


def missing_scopes(token, headers):
    if token.startswith("github_pat_"): return []
    granted = {s.strip() for s in headers.get("x-oauth-scopes", "").split(",") if s.strip()}
    return [s for s in SCOPES if s not in granted and not granted & set(COVERS.get(s, ()))]


def paste_rows(token):
    if not C.TOKEN_RE.fullmatch(token):
        return [C.R("Paste your GitHub token here", "expected ghp_…, gho_… or github_pat_…", None, "step 2", C.G_KEY)]
    return [C.R("Save This Token", "checks it against GitHub, then signs you in",
                {"run": C.then(C.me("--act", "setup", token), "")}, "step 2", C.G_KEY)]


def save_token(token):
    if not token: return C.notify("GitHub: no token entered")
    if not C.TOKEN_RE.fullmatch(token):
        return C.notify("GitHub: that doesn't look like a GitHub token", "expected ghp_…, gho_… or github_pat_…; nothing saved")
    try:
        status, headers, data = C.request("GET", C.API + "/user", token)
        user = C.profile(C.checked(status, headers, data))
    except C.BadToken:
        return C.notify("GitHub: token rejected", "wrong, expired or revoked; nothing saved")
    except C.GitHubError as e:
        return C.notify("GitHub: could not check the token", f"{e}; nothing saved")
    missing = missing_scopes(token, headers)
    C.write_token(token)
    C.clear_cache()
    if missing: body = f"missing scopes: {', '.join(missing)}; some commands will fail"
    elif token.startswith("github_pat_"): body = "fine-grained token: permissions can't be checked ahead of time"
    else: body = ""
    C.notify(f"GitHub: signed in as {user['login']}", body)


def logout():
    C.token_path().unlink(missing_ok=True)
    C.clear_cache()
    C.notify("GitHub: logged out", "the token still works until you revoke it on github.com")
def logout_rows():
    if C.read_token() is None:
        return [C.R("Not signed in", "Enter shows how to log in", {"fill": "github "}, "", C.G_LOGIN)]
    return [C.R("Log Out of GitHub", "deletes the saved token; revoke it on github.com too",
                {"run": C.then(C.me("--act", "logout"), "")}, "logout", C.G_LOGOUT,
                [{"title": "Manage Tokens on GitHub", "run": "xdg-open https://github.com/settings/tokens"}])]


