# github selftest: items.py normalisation, rows, sort, local filter, "my" fetch, search.
import core as C
import items as I
from selftest_util import fake_opener, fixture, world

FX = fixture()


def t_norm_pr_states():
    raw = dict(FX["pr_search_item"])
    assert I.norm(raw, "pr")["state"] == "open"
    raw["draft"] = True
    assert I.norm(raw, "pr")["state"] == "draft"
    raw["pull_request"] = {"merged_at": "2026-01-11T00:00:00Z"}
    assert I.norm(raw, "pr")["state"] == "merged"
    raw["pull_request"], raw["draft"], raw["state"] = None, False, "closed"
    assert I.norm(raw, "pr")["state"] == "closed"
def t_norm_issue_not_planned():
    raw = dict(FX["issue_search_item"])
    raw["state"], raw["state_reason"] = "closed", "not_planned"
    assert I.norm(raw, "issue")["state"] == "not_planned"
    raw["state_reason"] = "completed"
    assert I.norm(raw, "issue")["state"] == "closed"
def t_norm_rejects_non_dict():
    try: I.norm("nope", "pr")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_norm_repo_fallback_and_labels_assignees():
    item = I.norm(FX["pr_search_item"], "pr")
    assert item["repo"] == "octocat/hello-world" and item["labels"] == ["bug"] and item["assignees"] == ["octocat"]
    assert item["milestone"] == "v1.0" and item["node_id"] == "PR_kwABC"


def t_glyphs_are_distinct_per_kind():
    assert len(I.GLYPH_PR) == len(set(I.GLYPH_PR.values()))
    assert len(I.GLYPH_ISSUE) == len(set(I.GLYPH_ISSUE.values()))
def t_row_and_actions_shape():
    item = I.norm(FX["pr_search_item"], "pr", "Open")
    r = I.row(item)
    assert r["title"] == "#42 Fix the thing" and r["action"] == {"run": "xdg-open " + __import__("shlex").quote(item["url"])}
    for a in r["actions"]:
        assert a["title"] and len({"run", "fill", "copy"} & set(a)) == 1
    titles = [a["title"] for a in r["actions"]]
    assert "Copy Markdown Link" in titles and "Merge…" in titles and "Commits" in titles
def t_closed_issue_offers_reopen_not_close():
    item = I.norm(dict(FX["issue_search_item"], state="closed", state_reason="completed"), "issue")
    titles = [a["title"] for a in I.actions_of(item)]
    assert "Reopen" in titles and "Close" not in titles


def t_sort_state_roundtrip_and_fallback():
    with world():
        assert I.load_sort("pr") == "updated"
        I.save_sort("pr", "created")
        assert I.load_sort("pr") == "created"
        try: I.save_sort("pr", "bogus")
        except C.GitHubError: pass
        else: raise AssertionError("should have raised")
def t_filter_local_matches_all_words_case_insensitively():
    items = [I.norm(FX["pr_search_item"], "pr"), I.norm(dict(FX["pr_search_item"], title="Other thing", number=43), "pr")]
    assert len(I.filter_local(items, ["fix"])) == 1
    assert len(I.filter_local(items, [])) == 2
    assert len(I.filter_local(items, ["FIX", "THING"])) == 1


def t_fetch_my_pr_dedupes_across_sections():
    with world():
        C.write_token(FX["tokens"]["classic"])
        same = dict(FX["pr_search_item"])
        responses = [(200, {}, {"items": [same], "total_count": 1})] * len(I.SECTIONS_PR)
        with fake_opener(*responses):
            items = I.fetch_my("pr")
        assert len(items) == 1 and items[0]["number"] == 42
def t_fetch_my_issue_sections_count():
    with world():
        C.write_token(FX["tokens"]["classic"])
        responses = [(200, {}, {"items": [FX["issue_search_item"]], "total_count": 1})] * len(I.SECTIONS_ISSUE)
        with fake_opener(*responses):
            items = I.fetch_my("issue")
        assert len(items) == 1 and items[0]["number"] == 7


def t_do_search_builds_qualifier_and_normalises():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"items": [FX["pr_search_item"]], "total_count": 1})) as op:
            items, total = I.do_search("pr", "fix", "updated")
            assert total == 1 and items[0]["kind"] == "pr" and items[0]["section"] == "Search"
            assert "is%3Apr+archived%3Afalse+fix" in op.calls[0].full_url
