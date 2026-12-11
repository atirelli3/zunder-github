# github selftest: discussions.py normalisation, rows, sort state, search/my fetch, local filter.
import core as C
import discussions as Di
import gql as G
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_norm_rejects_non_dict_and_missing_fields():
    try: Di.norm("nope")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
    try: Di.norm({"title": "x"})
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_norm_answered_vs_unanswered():
    answered = Di.norm(FX["discussion_node"])
    unanswered = Di.norm(FX["discussion_node_unanswered"])
    assert answered["answered"] is True and unanswered["answered"] is False
    assert answered["category"] == "Q&A" and answered["upvotes"] == 3


def t_sort_query_builds_the_right_qualifier():
    assert Di.sort_query("latest") == "sort:latest"
    assert Di.sort_query("created") == "sort:date_created"
    assert Di.sort_query("top_all") == "sort:top"
    assert Di.sort_query("top_day").startswith("sort:top created:>=")
def t_sort_state_roundtrip_and_fallback():
    with world():
        assert Di.load_sort() == "latest"
        Di.save_sort("top_week")
        assert Di.load_sort() == "top_week"
        try: Di.save_sort("bogus")
        except C.GitHubError: pass
        else: raise AssertionError("should have raised")


def t_row_shape_and_actions():
    item = Di.norm(FX["discussion_node"])
    r = Di.row(item, now=0)
    assert r["title"] == "How do I configure X?"
    assert [a["title"] for a in r["actions"]] == ["Copy URL"]
    assert "Answered" in r["preview"] and "▲ 3" in r["preview"]


def t_fetch_my_sends_author_at_me_and_the_sort_qualifier():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"search": {"nodes": [FX["discussion_node"]]}}})) as op:
            items = Di.fetch_my()
        assert len(items) == 1
        import json
        body = json.loads(op.calls[0].data)
        assert "author:@me" in body["variables"]["q"] and "sort:latest" in body["variables"]["q"]
def t_do_search_passes_the_free_text_through():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"search": {"nodes": [FX["discussion_node"]]}}})) as op:
            items = Di.do_search("repo:octocat/hello-world config")
        assert len(items) == 1
        import json
        assert "config" in json.loads(op.calls[0].data)["variables"]["q"]
def t_filter_local_matches_title_repo_category():
    items = [Di.norm(FX["discussion_node"]), Di.norm(FX["discussion_node_unanswered"])]
    assert len(Di.filter_local(items, ["configure"])) == 1
    assert len(Di.filter_local(items, ["ideas"])) == 1
    assert len(Di.filter_local(items, [])) == 2


def t_search_discussions_skips_null_list_elements_but_raises_on_a_malformed_dict():
    # a null list element is a real, documented GraphQL shape (an inaccessible search hit); a non-null dict
    # missing `id` means the response shape broke and must be a loud error, not a silently shorter result list
    # (caught in review: the old code treated both the same way, which made a broken query look like "no results").
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"search": {"nodes": [None, FX["discussion_node"]]}}})):
            assert len(G.search_discussions("author:@me", 10)) == 1
        with fake_opener((200, {}, {"data": {"search": {"nodes": [{"title": "no id field"}]}}})):
            try: G.search_discussions("author:@me", 10)
            except C.GitHubError as e: assert "unexpected" in str(e)
            else: raise AssertionError("should have raised")
