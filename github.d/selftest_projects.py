# github selftest: projects.py normalisation, rows, detail preview, close/reopen gating, fetch, local filter.
import core as C
import gql as G
import projects as Pj
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_norm_rejects_non_dict_and_missing_fields():
    try: Pj.norm("nope")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
    try: Pj.norm({"title": "x"})
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_norm_rejects_a_non_bool_closed_instead_of_silently_defaulting_to_open():
    # ProjectV2.closed is non-null Boolean! in GitHub's schema; a missing/null value means the response is
    # malformed, the same class of problem norm() already refuses to swallow for id/url (caught in review —
    # bool(None) used to silently default a malformed project to "open").
    try: Pj.norm(dict(FX["project_open"], closed=None))
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_glyph_distinguishes_open_from_closed():
    open_ = Pj.norm(FX["project_open"])
    closed = Pj.norm(FX["project_closed"])
    assert Pj.glyph_of(open_) != Pj.glyph_of(closed)


def t_actions_only_offer_close_when_permitted_and_open():
    item = Pj.norm(FX["project_open"])
    titles_ = [a["title"] for a in Pj.actions_of(item)]
    assert "Close Project" in titles_ and "Reopen Project" not in titles_
def t_actions_only_offer_reopen_when_permitted_and_closed():
    item = Pj.norm(FX["project_closed"])
    titles_ = [a["title"] for a in Pj.actions_of(item)]
    assert "Reopen Project" in titles_ and "Close Project" not in titles_
def t_row_shape():
    item = Pj.norm(FX["project_open"])
    r = Pj.row(item)
    assert r["title"] == "Roadmap" and r["hint"] == "Open"
def t_row_carries_a_preview_like_every_sibling_list_view():
    item = Pj.norm(FX["project_open"])
    assert "Status" in Pj.row(item)["preview"]
def t_detail_row_drops_the_self_referential_show_details_action():
    item = Pj.norm(FX["project_details"])
    assert "Show Details" not in [a["title"] for a in Pj.detail_row(item)["actions"]]
def t_detail_preview_includes_readme_and_falls_back_when_missing():
    with_readme = Pj.preview_of(Pj.norm(FX["project_details"]))
    assert "First milestone" in with_readme
    without = Pj.preview_of(Pj.norm(FX["project_closed"]))
    assert "No README provided" in without


def t_fetch_my_hits_viewer_projectsv2():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"viewer": {"projectsV2": {"nodes": [FX["project_open"]]}}}})) as op:
            items = Pj.fetch_my()
        assert len(items) == 1 and op.calls[0].full_url == C.GRAPHQL
def t_fetch_one_hits_node_lookup():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"node": FX["project_details"]}})):
            item = Pj.fetch_one("PVT_kwABC")
        assert item["readme"].startswith("# Roadmap")
def t_fetch_one_rejects_a_missing_node():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"node": None}})):
            try: Pj.fetch_one("PVT_bogus")
            except C.GitHubError: pass
            else: raise AssertionError("should have raised")
def t_fetch_one_rejects_a_malformed_non_null_node():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"node": {"title": "no id field"}}})):
            try: Pj.fetch_one("PVT_bogus")
            except C.GitHubError: pass
            else: raise AssertionError("should have raised")
def t_filter_local_matches_title_and_description():
    items = [Pj.norm(FX["project_open"]), Pj.norm(FX["project_closed"])]
    assert len(Pj.filter_local(items, ["roadmap"])) == 1
    assert len(Pj.filter_local(items, [])) == 2


def t_viewer_projects_skips_null_list_elements_but_raises_on_a_malformed_dict():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"viewer": {"projectsV2": {"nodes": [None, FX["project_open"]]}}}})):
            assert len(G.viewer_projects(10)) == 1
        with fake_opener((200, {}, {"data": {"viewer": {"projectsV2": {"nodes": [{"title": "no id field"}]}}}})):
            try: G.viewer_projects(10)
            except C.GitHubError as e: assert "unexpected" in str(e)
            else: raise AssertionError("should have raised")
