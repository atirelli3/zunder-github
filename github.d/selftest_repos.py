# github selftest: repos.py normalisation, rows, README preview, sort, filter, "my"/starred/search fetch.
import core as C
import repos as Rp
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_norm_public_and_private():
    pub = Rp.norm(FX["repo_object"])
    assert pub["repo"] == "octocat/hello-world" and pub["private"] is False and pub["stars"] == 42
    priv = Rp.norm(FX["repo_private"])
    assert priv["private"] is True and priv["description"] == ""
def t_norm_rejects_non_dict_and_bad_full_name():
    try: Rp.norm("nope")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
    try: Rp.norm({"full_name": "not valid"})
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_glyph_distinguishes_private():
    assert Rp.glyph_of(Rp.norm(FX["repo_object"])) != Rp.glyph_of(Rp.norm(FX["repo_private"]))


def t_readme_decodes_base64():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["readme_response"])):
            text = Rp.readme_of("octocat/hello-world")
        assert "My first repository" in text
def t_readme_missing_is_empty_not_an_error():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((404, {}, {"message": "Not Found"})):
            assert Rp.readme_of("octocat/hello-world") == ""
def t_preview_includes_stats_and_readme():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["readme_response"])):
            text = Rp.preview_of(Rp.norm(FX["repo_object"]), with_readme=True)
        assert "Public repository" in text and "42" in text and "My first repository" in text
def t_preview_skips_readme_by_default():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener() as op:
            Rp.preview_of(Rp.norm(FX["repo_object"]))
        assert op.calls == [], "the list-row preview must not make a network call per row"


def t_row_shape_and_actions():
    item = Rp.norm(FX["repo_object"])
    r = Rp.row(item, now=0)
    assert r["title"] == "octocat/hello-world" and r["hint"] == "Public"
    titles_ = [a["title"] for a in r["actions"]]
    assert "Clone" in titles_ and "Star" in titles_ and "Unstar" in titles_
    clone_row = next(a for a in r["actions"] if a["title"] == "Clone")
    assert "git clone https://github.com/octocat/hello-world.git" in clone_row["term"] and "Projects/hello-world" in clone_row["term"]


def t_filter_local_matches_name_description_language():
    items = [Rp.norm(FX["repo_object"]), Rp.norm(dict(FX["repo_object"], full_name="octocat/other", name="other"))]
    assert len(Rp.filter_local(items, ["hello"])) == 1
    assert len(Rp.filter_local(items, [])) == 2
def t_sort_state_roundtrip_and_fallback():
    with world():
        assert Rp.load_sort() == "updated"
        Rp.save_sort("stars")
        assert Rp.load_sort() == "stars"
        try: Rp.save_sort("bogus")
        except C.GitHubError: pass
        else: raise AssertionError("should have raised")
def t_sort_items_orders_by_current_field():
    with world():
        Rp.save_sort("stars")
        low = Rp.norm(dict(FX["repo_object"], full_name="octocat/low", name="low", stargazers_count=1))
        high = Rp.norm(dict(FX["repo_object"], full_name="octocat/high", name="high", stargazers_count=100))
        ordered = Rp.sort_items([low, high])
        assert [i["repo"] for i in ordered] == ["octocat/high", "octocat/low"]


def t_fetch_my_and_starred_use_the_right_endpoints():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, [FX["repo_object"]])) as op:
            items = Rp.fetch_my()
        assert len(items) == 1 and "/user/repos" in op.calls[0].full_url
        with fake_opener((200, {}, [FX["repo_object"]])) as op:
            items = Rp.fetch_starred()
        assert len(items) == 1 and "/user/starred" in op.calls[0].full_url
def t_fetch_my_rejects_non_list():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"not": "a list"})):
            try: Rp.fetch_my()
            except C.GitHubError as e: assert "unexpected" in str(e)
            else: raise AssertionError("should have raised")
def t_do_search_hits_search_repositories():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"items": [FX["repo_object"]], "total_count": 1})) as op:
            items = Rp.do_search("hello")
        assert len(items) == 1 and "/search/repositories" in op.calls[0].full_url
def t_do_search_omits_sort_for_created_which_the_repo_search_api_does_not_support():
    with world():
        C.write_token(FX["tokens"]["classic"])
        Rp.save_sort("created")
        with fake_opener((200, {}, {"items": [], "total_count": 0})) as op:
            Rp.do_search("hello")
        assert "sort=" not in op.calls[0].full_url
        Rp.save_sort("stars")
        with fake_opener((200, {}, {"items": [], "total_count": 0})) as op:
            Rp.do_search("hello")
        assert "sort=stars" in op.calls[0].full_url
def t_fetch_one_gets_a_single_repo():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["repo_object"])) as op:
            item = Rp.fetch_one("octocat/hello-world")
        assert item["repo"] == "octocat/hello-world" and op.calls[0].full_url.endswith("/repos/octocat/hello-world")
