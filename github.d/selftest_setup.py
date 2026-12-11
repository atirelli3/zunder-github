# github selftest: the type/paste-in-the-query-box auth wizard (user decision 2026-11-20), scope checks, logout.
import core as C
import setup as S
from selftest_util import fake_opener, fixture, world

FX = fixture()
TOK = FX["tokens"]["classic"]


def t_token_url_has_description_and_scopes():
    assert S.TOKEN_URL == "https://github.com/settings/tokens/new?description=zunder&scopes=" + ",".join(S.SCOPES)
def t_login_rows_shape():
    rows = S.login_rows()
    assert rows[0]["title"] == "Log in to GitHub" and rows[0]["hint"] == "step 1"
    assert rows[0]["action"] == {"run": "xdg-open " + __import__("shlex").quote(S.TOKEN_URL)}
    assert rows[1]["title"] == "Paste Token" and rows[1]["action"] == {"fill": "github setup "}


def t_paste_rows_incomplete_or_wrong_shape_has_no_run_action():
    for bad in ("", "ghp_", "not-a-token", "ghp_short"):
        rows = S.paste_rows(bad)
        assert rows[0]["title"] == "Paste your GitHub token here"
        assert rows[0]["action"] == {"fill": "github "}, "no run: an incomplete/invalid paste must never be armed"
def t_paste_rows_valid_shape_arms_the_save_action():
    rows = S.paste_rows(TOK)
    assert rows[0]["title"] == "Save This Token"
    assert rows[0]["action"] == {"run": C.then(C.me("--act", "setup", TOK), "")}


def t_empty_save_toasts_and_saves_nothing():
    with world() as w:
        with fake_opener() as op:
            S.save_token("")
            assert w.toasts() == ["GitHub: no token entered"] and op.calls == []
        assert C.read_token() is None
def t_malformed_token_never_hits_the_network():
    with world() as w:
        with fake_opener() as op:
            S.save_token("not-a-token")
            assert op.calls == []
            assert "doesn't look like a GitHub token" in w.toasts()[0]
        assert C.read_token() is None


def t_save_token_full_scopes():
    with world() as w:
        with fake_opener((200, {"x-oauth-scopes": FX["scopes_full"]}, FX["user"])) as op:
            S.save_token(TOK)
        assert C.read_token() == TOK
        assert w.toasts() == ["GitHub: signed in as octocat"]
        assert op.calls[0].get_header("Authorization") == f"Bearer {TOK}"
def t_save_token_partial_scopes_warns_in_order():
    with world() as w:
        with fake_opener((200, {"x-oauth-scopes": FX["scopes_partial"]}, FX["user"])):
            S.save_token(TOK)
        assert C.read_token() == TOK
        assert w.toasts() == ["GitHub: signed in as octocat|missing scopes: notifications, read:org, read:packages, project; some commands will fail"]
def t_save_token_parent_scopes_no_warning():
    with world() as w:
        with fake_opener((200, {"x-oauth-scopes": FX["scopes_parent"]}, FX["user"])):
            S.save_token(TOK)
        assert w.toasts() == ["GitHub: signed in as octocat"]
def t_fine_grained_never_scope_checked_but_says_so():
    fine = FX["tokens"]["fine"]
    with world() as w:
        with fake_opener((200, {}, FX["user"])):
            S.save_token(fine)
        assert C.read_token() == fine
        assert w.toasts() == ["GitHub: signed in as octocat|fine-grained token: permissions can't be checked ahead of time"]
def t_classic_with_absent_header_warns_about_everything():
    with world() as w:
        with fake_opener((200, {}, FX["user"])):
            S.save_token(TOK)
        assert "missing scopes: repo, notifications, read:org, read:user, read:packages, project" in w.toasts()[0]


def t_rejected_token_saves_nothing_and_keeps_the_old_one():
    with world() as w:
        C.write_token(TOK)
        with fake_opener((401, {}, FX["error_401"])):
            S.save_token(FX["tokens"]["oauth"])
        assert C.read_token() == TOK
        assert "token rejected" in w.toasts()[0]
def t_rate_limited_or_unreachable_or_garbage_user_saves_nothing():
    for resp in ((403, {"retry-after": "5"}, {}), OSError("down"), (200, {}, {})):
        with world() as w:
            with fake_opener(resp):
                S.save_token(TOK)
            assert C.read_token() is None
            assert "nothing saved" in w.toasts()[0]


def t_token_never_appears_in_a_toast_or_syslog():
    from selftest_util import Syslog
    with world() as w:
        with Syslog() as lines:
            with fake_opener((401, {}, FX["error_401"])):
                S.save_token(TOK)
        assert not any(TOK in t for t in w.toasts())
        assert not any(TOK in l for l in lines)


def t_logout_deletes_token_and_cache_and_toasts():
    with world() as w:
        C.write_token(TOK)
        C.cached("x.json", lambda: {"a": 1})
        S.logout()
        assert C.read_token() is None
        assert list(C.cache_dir().glob("*.json")) == []
        assert w.toasts() == ["GitHub: logged out|the token still works until you revoke it on github.com"]
def t_logout_with_no_token_still_toasts():
    with world() as w:
        S.logout()
        assert w.toasts() == ["GitHub: logged out|the token still works until you revoke it on github.com"]
def t_logout_rows_reflect_state():
    with world():
        assert S.logout_rows()[0]["title"] == "Not signed in"
        C.write_token(TOK)
        rows = S.logout_rows()
        assert rows[0]["title"] == "Log Out of GitHub"
        assert rows[0]["action"] == {"run": C.then(C.me("--act", "logout"), "")}
        assert rows[0]["actions"][0]["title"] == "Manage Tokens on GitHub"


