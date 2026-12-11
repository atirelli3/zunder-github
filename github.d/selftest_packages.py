# github selftest: packages.py normalisation, rows, versions, partial-failure tolerant fetch, local filter.
import core as C
import packages as Pk
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_norm_rejects_non_dict_missing_fields_and_unknown_type():
    try: Pk.norm("nope")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
    try: Pk.norm({"name": "x", "html_url": "y", "package_type": "frobnicate"})
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_norm_extracts_repo_and_visibility():
    pub = Pk.norm(FX["package_npm"])
    assert pub["repo"] == "octocat/my-lib" and pub["private"] is False
    priv = Pk.norm(FX["package_container_private"])
    assert priv["private"] is True and priv["repo"] == ""
def t_norm_version_prefers_container_tags_then_docker_tag():
    v = Pk.norm_version(FX["package_version"])
    assert v["tags"] == ["1.2.3", "latest"]


def t_row_shape_and_actions():
    item = Pk.norm(FX["package_npm"])
    r = Pk.row(item)
    assert r["title"] == "my-lib" and r["hint"] == "npm"
    titles_ = [a["title"] for a in r["actions"]]
    assert "Show Versions" in titles_ and "Open Repository" in titles_
def t_row_skips_open_repository_action_when_no_repo():
    item = Pk.norm(FX["package_container_private"])
    titles_ = [a["title"] for a in Pk.actions_of(item)]
    assert "Open Repository" not in titles_
def t_version_row_falls_back_to_the_package_url_when_the_version_has_none():
    v = dict(FX["package_version"], html_url=None)
    item = Pk.norm_version(v)
    r = Pk.version_row(item, "https://github.com/octocat/my-lib/packages/1")
    assert r["action"]["run"].endswith("packages/1")


def t_fetch_my_queries_every_type_and_tolerates_partial_failure():
    with world():
        C.write_token(FX["tokens"]["classic"])
        responses = []
        for ptype in Pk.PACKAGE_TYPES:
            if ptype == "npm": responses.append((200, {}, [FX["package_npm"]]))
            elif ptype == "container": responses.append((403, {}, {"message": "Forbidden"}))
            else: responses.append((200, {}, []))
        with fake_opener(*responses) as op:
            items, failed, skipped = Pk.fetch_my()
        assert len(items) == 1 and set(failed) == {"container"} and failed["container"]["kind"] == "error" and skipped == 0
        assert len(op.calls) == len(Pk.PACKAGE_TYPES)
def t_fetch_my_stops_early_on_bad_token_instead_of_hitting_every_remaining_type():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((401, {}, {"message": "Bad credentials"})) as op:
            items, failed, skipped = Pk.fetch_my()
        assert items == [] and len(op.calls) == 1, "a bad token applies to every type identically; no point trying the rest"
        assert list(failed.values())[0]["kind"] == "bad_token"
def t_fetch_my_stops_early_on_rate_limit_and_keeps_the_wait_message():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((403, {"retry-after": "30"}, {"message": "rate limited"})) as op:
            items, failed, skipped = Pk.fetch_my()
        assert len(op.calls) == 1
        kind_info = list(failed.values())[0]
        assert kind_info["kind"] == "rate_limited" and "30 s" in kind_info["message"]
def t_fetch_my_skips_one_malformed_package_without_discarding_the_rest():
    with world():
        C.write_token(FX["tokens"]["classic"])
        responses = [(200, {}, [FX["package_npm"], {"name": "bad"}]) if t == "npm" else (200, {}, []) for t in Pk.PACKAGE_TYPES]
        with fake_opener(*responses):
            items, failed, skipped = Pk.fetch_my()
        assert len(items) == 1 and skipped == 1 and failed == {}
def t_a_failed_type_is_never_cached_but_a_successful_type_is():
    # C.cached() only ever persists a SUCCESSFUL fetch(); each type must be cached under its own key so a
    # transient failure for one type can't be replayed as "fact" from disk for the rest of the TTL, and a
    # successful type's result doesn't need a fresh network call on the very next lookup (caught in review:
    # the first version cached the whole 6-type sweep as one blob, including failures).
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((403, {"retry-after": "30"}, {"message": "rate limited"})) as op:
            Pk.fetch_my()
        assert len(op.calls) == 1
        with fake_opener((403, {"retry-after": "30"}, {"message": "rate limited"})) as op:
            Pk.fetch_my()
        assert len(op.calls) == 1, "a failed type must hit the network again, not replay a cached failure"
    with world():
        C.write_token(FX["tokens"]["classic"])
        responses = [(200, {}, [FX["package_npm"]]) if t == "npm" else (200, {}, []) for t in Pk.PACKAGE_TYPES]
        with fake_opener(*responses) as op:
            Pk.fetch_my()
        assert len(op.calls) == len(Pk.PACKAGE_TYPES)
        with fake_opener() as op:
            items, failed, skipped = Pk.fetch_my()
        assert len(op.calls) == 0 and len(items) == 1, "a successful type must be served from cache, not refetched"
def t_fetch_versions_hits_the_versions_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, [FX["package_version"]])) as op:
            versions = Pk.fetch_versions("npm", "my-lib")
        assert len(versions) == 1 and "/user/packages/npm/my-lib/versions" in op.calls[0].full_url
def t_fetch_versions_url_encodes_a_scoped_package_name():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, [])) as op:
            Pk.fetch_versions("npm", "@scope/name")
        assert "%2F" in op.calls[0].full_url
def t_fetch_one_url_encodes_a_scoped_package_name():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["package_npm"])) as op:
            Pk.fetch_one("npm", "@scope/name")
        assert "%2F" in op.calls[0].full_url
def t_filter_local_matches_name_repo_type():
    items = [Pk.norm(FX["package_npm"]), Pk.norm(FX["package_container_private"])]
    assert len(Pk.filter_local(items, ["my-lib"])) == 1
    assert len(Pk.filter_local(items, ["container"])) == 1
    assert len(Pk.filter_local(items, [])) == 2
