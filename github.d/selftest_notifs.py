# github selftest: notifs.py normalisation, URL resolution, rows, filter, fetch_list.
import core as C
import notifs as N
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_norm_issue_and_pr_and_release():
    i = N.norm(FX["notif_issue"])
    assert i["kind"] == "issue" and i["html_url"] == "https://github.com/octocat/hello-world/issues/7" and i["exact_url"] is True
    p = N.norm(FX["notif_pr"])
    assert p["kind"] == "pr" and p["html_url"] == "https://github.com/octocat/hello-world/pull/42", "pulls -> pull (singular) in the web URL"
    r = N.norm(FX["notif_release"])
    assert r["kind"] == "release" and r["html_url"] == "https://github.com/octocat/hello-world/releases" and r["exact_url"] is False
def t_norm_rejects_non_dict_and_non_numeric_id():
    try: N.norm("nope")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
    try: N.norm(dict(FX["notif_issue"], id="not-a-number"))
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_resolve_url_unknown_type_falls_back_to_repo():
    assert N.resolve_url("o/r", "other", "") == ("https://github.com/o/r", False)
    assert N.resolve_url("o/r", "checksuite", "https://api.github.com/repos/o/r/check-suites/9") == ("https://github.com/o/r/actions", False)
def t_resolve_url_exact_match_is_marked_exact():
    assert N.resolve_url("o/r", "issue", "https://api.github.com/repos/o/r/issues/5") == ("https://github.com/o/r/issues/5", True)


def t_glyphs_cover_every_type_and_are_distinct():
    assert len(N.GLYPH) == len(set(N.GLYPH.values()))
    assert set(N.TYPE_KEY.values()) <= set(N.GLYPH)


def t_row_shape_and_reason_label():
    item = N.norm(FX["notif_issue"])
    r = N.row(item, now=item["updated"] + 60)
    assert r["title"] == "Something is broken" and "Mentioned" in r["subtitle"]
    assert r["action"] == {"run": "xdg-open https://github.com/octocat/hello-world/issues/7"}
    assert titles([{"title": a["title"]} for a in r["actions"]]) == ["Mark as Read", "Mark as Done", "Unsubscribe", "Ignore Thread", "Copy URL"]
def t_row_discloses_a_fallback_url_is_not_exact():
    item = N.norm(FX["notif_release"])
    assert "not the exact item" in N.row(item)["subtitle"]
    assert "not the exact item" not in N.row(N.norm(FX["notif_issue"]))["subtitle"]


def t_filter_local_matches_title_and_repo():
    items = [N.norm(FX["notif_issue"]), N.norm(FX["notif_pr"])]
    assert len(N.filter_local(items, ["fix"])) == 1
    assert len(N.filter_local(items, [])) == 2


def t_fetch_list_default_is_unread_only():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, [FX["notif_issue"]])) as op:
            items = N.fetch_list()
        assert len(items) == 1
        assert "all=false" in op.calls[0].full_url
def t_fetch_list_all_true_passes_through():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, [FX["notif_release"]])) as op:
            items = N.fetch_list(all_=True)
        assert len(items) == 1 and "all=true" in op.calls[0].full_url
def t_fetch_list_rejects_non_list():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"not": "a list"})):
            try: N.fetch_list()
            except C.GitHubError as e: assert "unexpected" in str(e)
            else: raise AssertionError("should have raised")
