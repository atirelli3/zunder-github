# github selftest: core.py's HTTP client, rate-limit math, graphql error handling, token/cache files.
import json, os, time, urllib.error

import core as C
from selftest_util import FakeResponse, fake_opener, fixture, world

FX = fixture()


def t_request_sends_the_four_headers_and_bearer():
    with fake_opener((200, {}, {"login": "octocat"})) as op:
        status, headers, data = C.request("GET", C.API + "/user", "tok123")
        req = op.calls[0]
        assert req.get_header("Authorization") == "Bearer tok123"
        assert req.get_header("Accept") == "application/vnd.github+json"
        assert req.get_header("X-github-api-version") == C.API_VERSION
        assert req.data is None
        assert status == 200 and data == {"login": "octocat"}
def t_post_body_is_json_with_content_type():
    with fake_opener((200, {}, {})) as op:
        C.request("POST", C.GRAPHQL, "tok", {"query": "x"})
        req = op.calls[0]
        assert req.get_header("Content-type") == "application/json"
        assert json.loads(req.data) == {"query": "x"}
def t_headers_are_lowercased_and_204_is_empty():
    with fake_opener((204, {"X-RateLimit-Remaining": "10"}, b"")):
        status, headers, data = C.request("GET", C.API + "/user", "tok")
        assert status == 204 and data == {} and headers["x-ratelimit-remaining"] == "10"
def t_non_2xx_html_body_does_not_raise_from_request():
    with fake_opener((502, {}, b"<html>bad gateway</html>")):
        status, headers, data = C.request("GET", C.API + "/user", "tok")
        assert status == 502 and data == {}
def t_unreachable_becomes_githuberror():
    with fake_opener(OSError("boom")):
        try: C.request("GET", C.API + "/user", "tok")
        except C.GitHubError as e: assert "unreachable" in str(e)
        else: raise AssertionError("should have raised")
def t_no_redirect_handler_refuses_every_redirect():
    assert C.NoRedirect().redirect_request(None, None, 301, "", {}, "http://evil") is None


def t_checked_maps_statuses():
    assert C.checked(200, {}, {"a": 1}) == {"a": 1}
    try: C.checked(401, {}, {})
    except C.BadToken: pass
    else: raise AssertionError("401 should be BadToken")
    try: C.checked(403, {}, FX["error_403_perm"])
    except C.RateLimited: raise AssertionError("a plain permission 403 is not a rate limit")
    except C.GitHubError as e: assert "Resource not accessible" in str(e)
    try: C.checked(500, {}, {})
    except C.GitHubError as e: assert str(e) == "HTTP 500"
def t_rate_limit_math():
    now = int(time.time())
    assert 88 <= C.rate_wait(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(now + 90)}) <= 90
    assert C.rate_wait(429, {"retry-after": "30"}) == 30
    assert C.rate_wait(403, {"retry-after": "5"}) == 5
    assert C.rate_wait(403, {"x-ratelimit-remaining": "5"}) is None
    assert C.rate_wait(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(now - 10)}) == 0
    assert C.rate_wait(429, {"retry-after": "soon"}) == 60
    assert C.rate_wait(200, {"x-ratelimit-remaining": "0"}) is None
def t_rate_limit_raises_rate_limited_not_generic():
    try: C.checked(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(int(time.time()) + 10)}, FX["error_403_rate"])
    except C.RateLimited as e: assert "rate limited" in str(e)
    else: raise AssertionError("should have raised RateLimited")


def t_graphql_posts_and_returns_data():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["graphql_ok"])) as op:
            data = C.graphql("{viewer{login}}")
            assert data == {"viewer": {"login": "octocat"}}
            assert json.loads(op.calls[0].data) == {"query": "{viewer{login}}", "variables": {}}
def t_graphql_rate_limited_both_type_spellings():
    with world():
        C.write_token(FX["tokens"]["classic"])
        for key in ("graphql_rate_limited", "graphql_rate_limit_variant"):
            with fake_opener((200, {}, FX[key])):
                try: C.graphql("{x}")
                except C.RateLimited: pass
                else: raise AssertionError(f"{key} should raise RateLimited")
def t_graphql_error_raises_with_message():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["graphql_error"])):
            try: C.graphql("{x}")
            except C.RateLimited: raise AssertionError("a NOT_FOUND is not a rate limit")
            except C.GitHubError as e: assert "Could not resolve" in str(e)
def t_graphql_null_data_no_errors_is_unexpected():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": None})):
            try: C.graphql("{x}")
            except C.GitHubError as e: assert "unexpected" in str(e)
def t_graphql_non_list_errors_does_not_crash():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": None, "errors": "oops"})):
            try: C.graphql("{x}")
            except C.GitHubError as e: assert "unexpected" in str(e)


def t_rest_with_no_token_never_calls_the_network():
    old = C.read_token
    C.read_token = lambda: None
    try:
        with fake_opener() as op:
            try: C.rest("GET", "/user")
            except C.GitHubError as e: assert "not signed in" in str(e)
            else: raise AssertionError("should have raised")
            assert op.calls == []
    finally:
        C.read_token = old
def t_rest_builds_the_exact_url():
    with fake_opener((200, {}, {})) as op:
        C.rest("GET", "/user", {"per_page": 1}, token="tok")
        assert op.calls[0].full_url == C.API + "/user?per_page=1"


def t_token_file_roundtrip_and_perms():
    with world() as w:
        C.write_token(FX["tokens"]["classic"])
        assert C.read_token() == FX["tokens"]["classic"]
        import stat
        mode = w.token_file().stat().st_mode
        assert stat.S_IMODE(mode) == 0o600
        assert stat.S_IMODE(w.token_file().parent.stat().st_mode) == 0o700
        assert list(w.token_file().parent.glob("*.tmp")) == []
def t_read_token_rejects_garbage_or_missing():
    with world():
        assert C.read_token() is None
        C.write_token("not-a-token")
        assert C.read_token() is None
def t_symlink_token_path_is_replaced_not_followed():
    with world() as w:
        outside = w.root / "outside.txt"
        outside.write_text("do not touch")
        d = w.token_file().parent
        d.mkdir(parents=True, exist_ok=True)
        w.token_file().symlink_to(outside)
        C.write_token(FX["tokens"]["classic"])
        assert outside.read_text() == "do not touch"
        assert not w.token_file().is_symlink()
        assert C.read_token() == FX["tokens"]["classic"]


def t_cached_hits_within_ttl_then_refetches():
    with world() as w:
        calls = []
        def fetch():
            calls.append(1)
            return {"n": len(calls)}
        assert C.cached("x.json", fetch) == {"n": 1}
        assert C.cached("x.json", fetch) == {"n": 1}
        f = w.cache_file("x.json")
        old = f.stat().st_mtime - C.CACHE_TTL - 1
        os.utime(f, (old, old))
        assert C.cached("x.json", fetch) == {"n": 2}
def t_clear_cache_empties_the_directory():
    with world() as w:
        C.cached("a.json", lambda: {"a": 1})
        C.clear_cache()
        assert list(C.cache_dir().glob("*.json")) == []


def t_clean_strips_control_chars_and_message_is_bounded():
    assert C.clean("a\x00b\tc") == "ab c"
    long = "x" * 300
    try: C.checked(500, {}, {"message": long})
    except C.GitHubError as e: assert len(str(e)) == C.MAX_MESSAGE
def t_clean_joins_multiline_messages_with_a_space():
    assert C.clean("Validation Failed\nname is invalid") == "Validation Failed name is invalid"
    assert C.clean("a\n\n\nb") == "a b"
def t_clean_preview_keeps_newlines_and_tabs_strips_control():
    assert C.clean_preview("a\nb\tc\x00d") == "a\nb\tc d"
    assert C.clean_preview("x" * 10, n=5) == "xxxx…"
def t_r_omits_preview_key_when_none():
    assert "preview" not in C.R("t")
    assert C.R("t", preview="a\nb")["preview"] == "a\nb"


def t_search_returns_items_and_total():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"items": [{"number": 1}], "total_count": 5})) as op:
            items, total = C.search("is:pr author:@me")
            assert items == [{"number": 1}] and total == 5
            assert "q=is%3Apr+author%3A%40me" in op.calls[0].full_url
def t_search_rejects_a_non_list_items():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"items": "nope"})):
            try: C.search("x")
            except C.GitHubError as e: assert "unexpected" in str(e)
            else: raise AssertionError("should have raised")


def t_parse_iso_and_age():
    ts = C.parse_iso("2026-01-01T00:00:00Z")
    assert ts is not None
    assert C.parse_iso("garbage") is None
    now = ts + 3700
    assert C.age(ts, now) == "1h"
    assert C.age(None, now) == "?"
    assert C.age(now, now) == "now"
def t_cutoff_is_a_date_n_days_back():
    assert C.cutoff(14, now=C.parse_iso("2026-01-15T00:00:00Z")) == "2026-01-01"
def t_repo_from_url_parses_and_validates():
    assert C.repo_from_url("https://api.github.com/repos/octocat/hello-world") == "octocat/hello-world"
    assert C.repo_from_url("https://api.github.com/repos/octocat/hello-world/issues/3") == "octocat/hello-world"
    assert C.repo_from_url("not a url") is None
    assert C.repo_from_url(None) is None
def t_cache_key_is_stable_and_filename_safe():
    k1, k2 = C.cache_key("pr", "is:pr author:@me"), C.cache_key("pr", "is:pr author:@me")
    assert k1 == k2 and k1.endswith(".json") and "/" not in k1 and " " not in k1
    assert k1 != C.cache_key("pr", "is:issue author:@me")


def t_profile_validates_login_and_bounds_name():
    try: C.profile("not a dict")
    except C.GitHubError: pass
    else: raise AssertionError("non-dict should raise")
    try: C.profile({"login": ""})
    except C.GitHubError: pass
    else: raise AssertionError("empty login should raise")
    try: C.profile({"login": "a b"})
    except C.GitHubError: pass
    else: raise AssertionError("a login with a space should raise")
    p = C.profile({"login": "a" * 39, "name": None})
    assert p == {"login": "a" * 39, "name": ""}
    p = C.profile({"login": "octocat", "name": "x" * 150})
    assert len(p["name"]) == 100
