# github selftest: router.build() dispatch, the bare signed-in view, and the entry as a subprocess.
import json, subprocess, sys
from pathlib import Path

import core as C
import packages as Pk
import pickers as P
import router as R
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()
TOK = FX["tokens"]["classic"]
ENTRY = Path(__file__).resolve().parent.parent / "github"


def t_no_token_any_query_gives_login_rows():
    with world():
        for q in ("", "zzz", "issues"):
            rows = R.build(q)
            assert titles(rows) == ["Log in to GitHub", "Paste Token"], q
def t_setup_with_pasted_text_shows_paste_rows_even_when_logged_out():
    with world():
        assert titles(R.build("setup not-a-token")) == ["Paste your GitHub token here"]
        assert titles(R.build("setup " + TOK)) == ["Save This Token"]
def t_setup_with_pasted_token_works_even_when_already_signed_in():
    with world() as w:
        C.write_token(TOK)
        rows = R.build("setup " + TOK)
        assert titles(rows) == ["Save This Token"], "Change Token must work the same way while already signed in"
def t_signed_in_bare_view_then_commands():
    with world() as w:
        C.write_token(TOK)
        with fake_opener((200, {}, FX["user"])):
            rows = R.build("")
        assert titles(rows) == ["Signed in as octocat", "Pull Requests", "Issues", "Repositories", "Notifications",
                                 "Workflows", "Discussions", "Projects", "Packages", "Stats", "Change Token", "Log Out"]
        assert rows[0]["action"] == {"run": "xdg-open " + __import__("shlex").quote("https://github.com/octocat")}
        with fake_opener() as op:
            R.build("")
            assert op.calls == [], "cached user.json: a second bare view makes no request"
def t_bad_token_and_error_rows():
    with world():
        C.write_token(TOK)
        with fake_opener((401, {}, FX["error_401"])):
            rows = R.build("")
        assert rows[0]["action"] == {"fill": "github setup "}
        C.clear_cache()
        with fake_opener((403, {"retry-after": "5"}, {})):
            rows = R.build("")
        assert rows[0]["title"].startswith("GitHub: rate limited, retry in")
def t_command_prefixes_and_no_match_never_touch_the_network():
    with world() as w:
        C.write_token(TOK)
        C.cached("user.json", lambda: FX["user"])
        with fake_opener() as op:
            assert titles(R.build("l")) == ["Log Out"]
            assert titles(R.build("se")) == ["Change Token"]
            assert titles(R.build("zzz"))[0].startswith('No github command matches')
            assert op.calls == []
def t_logout_rows_both_states():
    with world():
        assert titles(R.build("logout")) == ["Not signed in"]
        C.write_token(TOK)
        assert titles(R.build("logout")) == ["Log Out of GitHub"]


def t_workflow_router_rejects_bad_repo():
    with world():
        C.write_token(TOK)
        rows = R.build("workflow nope")
        assert rows[0]["title"] == "'nope' is not owner/repo"
def t_workflow_router_rejects_dot_only_repo_name():
    # REPO_RE's charset allows "owner/.." even though it is not a real repo; C.valid_repo() must still reject it
    # (same check verbs.is_repo already enforces at the --act boundary — caught by review, now a shared helper).
    with world():
        C.write_token(TOK)
        rows = R.build("workflow owner/..")
        assert rows[0]["title"] == "'owner/..' is not owner/repo"
def t_workflow_router_lists_runs_and_offers_dispatch():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"workflow_runs": [FX["run_success"]], "total_count": 1})):
            rows = R.build("workflow octocat/hello-world")
        assert titles(rows) == ["CI: Add the feature", "Dispatch a Workflow…"]
def t_workflow_router_routes_to_dispatch():
    with world():
        C.write_token(TOK)
        rows = R.build("workflow octocat/hello-world dispatch ci.yml ref:main")
        assert titles(rows) == ["Dispatch This Workflow"]


def t_discussion_router_lists_my_discussions_and_offers_search():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"data": {"search": {"nodes": [FX["discussion_node"]]}}})):
            rows = R.build("discussion")
        assert titles(rows) == ["How do I configure X?"]
def t_discussion_router_search_requires_enter():
    with world():
        C.write_token(TOK)
        rows = R.build("discussion search hello")
        assert rows[0]["action"]["fill"].endswith("⏎ ")


def t_project_router_lists_open_by_default():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"data": {"viewer": {"projectsV2": {"nodes": [FX["project_open"], FX["project_closed"]]}}}})):
            rows = R.build("project")
        assert titles(rows) == ["Roadmap"]
def t_project_router_all_shows_both():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"data": {"viewer": {"projectsV2": {"nodes": [FX["project_open"], FX["project_closed"]]}}}})):
            rows = R.build("project all")
        assert titles(rows) == ["Roadmap", "Old Board"]
def t_project_router_details_routes_to_node_lookup():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"data": {"node": FX["project_details"]}})):
            rows = R.build("project details PVT_kwABC")
        assert titles(rows) == ["Roadmap"]
def t_project_router_details_rejects_a_malformed_id_before_any_network_call():
    with world():
        C.write_token(TOK)
        with fake_opener() as op:
            rows = R.build("project details bad:id")
        assert op.calls == [] and rows[0]["title"] == "'bad:id' is not a project id"


def t_package_router_lists_my_packages():
    with world():
        C.write_token(TOK)
        responses = [(200, {}, [FX["package_npm"]] if t == "npm" else []) for t in Pk.PACKAGE_TYPES]
        with fake_opener(*responses):
            rows = R.build("package")
        assert titles(rows) == ["my-lib"]
def t_package_router_versions_routes_to_the_drill_down():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, FX["package_npm"]), (200, {}, [FX["package_version"]])):
            rows = R.build("package versions npm:my-lib")
        assert titles(rows) == ["1.2.3"]
def t_package_router_gives_bad_token_guidance_instead_of_a_generic_scope_message():
    with world():
        C.write_token(TOK)
        with fake_opener((401, {}, {"message": "Bad credentials"})):
            rows = R.build("package")
        assert rows[0]["title"] == "GitHub rejected the saved token" and rows[0]["action"] == {"fill": "github setup "}
def t_package_router_surfaces_the_rate_limit_wait_instead_of_a_generic_message():
    with world():
        C.write_token(TOK)
        with fake_opener((403, {"retry-after": "30"}, {"message": "rate limited"})):
            rows = R.build("package")
        assert "30 s" in rows[0]["title"]


def t_stats_row_shows_an_aggregate_summary_and_preview():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"data": {"viewer": FX["viewer_stats"]}})):
            rows = R.build("stats")
        assert rows[0]["title"] == "GitHub Stats for octocat"
        assert "12 starred" in rows[0]["subtitle"] and "Commit contribs" in rows[0]["preview"]
def t_stats_row_surfaces_a_malformed_response_as_an_error():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, {"data": {"viewer": {}}})):
            rows = R.build("stats")
        assert rows[0]["title"].startswith("GitHub: unexpected answer")
def t_stats_row_rejects_a_truthy_non_dict_sub_field_instead_of_crashing():
    # `x or {}` only substitutes {} for a FALSY x; a truthy non-dict (e.g. a string) would otherwise reach
    # stats_count()'s `.get("totalCount")` and crash with AttributeError instead of a clean error row
    # (caught in review — all 3 reviews converged on this one).
    with world():
        C.write_token(TOK)
        body = {"data": {"viewer": dict(FX["viewer_stats"], followers="oops")}}
        with fake_opener((200, {}, body)):
            rows = R.build("stats")
        assert rows[0]["title"].startswith("GitHub: unexpected answer")
def t_every_row_has_one_action_and_well_formed_subactions():
    with world() as w:
        C.write_token(TOK)
        with fake_opener((200, {}, FX["user"])):
            rows = R.build("")
        rows += R.build("l") + R.build("zzz")
        for r in rows:
            assert r["title"] and len(r["action"]) == 1 and set(r["action"]) <= {"run", "fill", "copy"}, r
            for a in r["actions"]: assert a["title"] and len({"run", "fill"} & set(a)) == 1, a


def _run_entry(args, env_extra=None):
    import os
    env = dict(os.environ)
    if env_extra: env.update(env_extra)
    return subprocess.run([sys.executable, "-B", str(ENTRY)] + args, capture_output=True, text=True, env=env, timeout=15)
def t_entry_header_lines():
    head = ENTRY.read_text().splitlines()[:8]
    assert head[0] == "#!/usr/bin/env python3"
    assert head[1] == "# @zunder.name   GitHub"
    assert head[2] == "# @zunder.prefix github"
def t_entry_no_token_prints_login_rows():
    with world():
        p = _run_entry([""])
        rows = [json.loads(l) for l in p.stdout.splitlines()]
        assert titles(rows) == ["Log in to GitHub", "Paste Token"]
def t_entry_typing_act_logout_as_a_query_is_not_an_action():
    with world() as w:
        C.write_token(TOK)
        p = _run_entry(["--act logout"])
        assert C.read_token() == TOK, "a query that merely contains the words --act logout must not run as a verb"
        rows = [json.loads(l) for l in p.stdout.splitlines()]
        assert titles(rows)[0].startswith('No github command matches')
def t_entry_bad_act_toasts_and_exits_nonzero():
    with world() as w:
        C.write_token(TOK)
        for args in (["--act"], ["--act", "frob"], ["--act", "save-token", "x"]):
            p = _run_entry(args)
            assert p.returncode == 2
        assert C.read_token() == TOK
def t_entry_act_logout_exits_zero_and_deletes():
    with world() as w:
        C.write_token(TOK)
        p = _run_entry(["--act", "logout"])
        assert p.returncode == 0 and C.read_token() is None
def t_entry_act_setup_with_unreachable_network_exits_zero_and_saves_nothing():
    with world() as w:
        p = _run_entry(["--act", "setup", TOK], env_extra={"https_proxy": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1"})
        assert p.returncode == 0, "a verb failure notifies and exits 0, it never crashes the entry point"
        assert C.read_token() is None, "an unverified token (network unreachable) must never be saved"
def t_entry_cached_status_needs_no_network():
    with world() as w:
        C.write_token(TOK)
        C.cached("user.json", lambda: FX["user"])
        p = _run_entry([""], env_extra={"https_proxy": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1"})
        rows = [json.loads(l) for l in p.stdout.splitlines()]
        assert titles(rows)[0] == "Signed in as octocat"
def t_pr_bare_lists_my_prs():
    with world():
        C.write_token(TOK)
        responses = [(200, {}, {"items": [FX["pr_search_item"]], "total_count": 1})] + [(200, {}, {"items": [], "total_count": 0})] * 3
        with fake_opener(*responses):
            rows = R.build("pr")
        assert titles(rows) == ["#42 Fix the thing"]
def t_pr_search_two_step_send_trigger():
    with world():
        C.write_token(TOK)
        rows = R.build("pr search fix")
        assert rows[0]["action"]["fill"].endswith(f"fix{R.SEND} ")
        with fake_opener((200, {}, {"items": [FX["pr_search_item"]], "total_count": 1})):
            rows = R.build(f"pr search fix{R.SEND}")
        assert titles(rows) == ["#42 Fix the thing"]
def t_pr_search_direct_ref_lookup():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, FX["pr_full"])):
            rows = R.build(f"pr search octocat/hello-world#42{R.SEND}")
        assert titles(rows) == ["#42 Fix the thing"]
def t_pr_sort_view_toggles_and_persists():
    with world():
        C.write_token(TOK)
        rows = R.build("pr sort")
        assert rows[0]["title"] == "✓ Recently Updated"
        rows = R.build("pr sort created")
        assert "Sort set to Newest" in rows[0]["title"]
def t_pr_new_routes_to_create_view():
    with world():
        C.write_token(TOK)
        rows = R.build("pr new")
        assert titles(rows) == ["Create Pull Request"]
def t_pr_detail_view_with_bad_ref_errors_cleanly():
    with world():
        C.write_token(TOK)
        rows = R.build("pr merge nope")
        assert "owner/repo" in rows[0]["title"]
def t_pr_merge_detail_view_dispatches():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, FX["pr_full"])):
            rows = R.build("pr merge octocat/hello-world#42")
        assert titles(rows) == ["Merge (merge)", "Merge (squash)", "Merge (rebase)"]
def t_issue_linkbranch_detail_view_dispatches():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, FX["repo_full"])):
            rows = R.build("issue linkbranch octocat/hello-world#7")
        assert rows[0]["title"] == "Create Linked Branch"
def t_pr_assignees_picker_dispatches_through_detail_both():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, FX["collaborators"])):
            rows = R.build("pr assignees octocat/hello-world#42")
        assert titles(rows) == ["✓ octocat", "monalisa"]
def t_free_text_filter_appends_search_hint():
    with world():
        C.write_token(TOK)
        responses = [(200, {}, {"items": [FX["pr_search_item"]], "total_count": 1})] + [(200, {}, {"items": [], "total_count": 0})] * 3
        with fake_opener(*responses):
            rows = R.build("pr fix")
        assert titles(rows) == ["#42 Fix the thing", 'Search GitHub for "fix"']


def t_pr_review_approve_runs_immediately_others_need_a_body():
    with world():
        C.write_token(TOK)
        rows = R.build("pr review octocat/hello-world#42")
        assert titles(rows) == ["Approve", "Request Changes", "Comment"]
        rows = R.build("pr review octocat/hello-world#42 changes")
        assert "Type the review text" in rows[0]["title"]
        rows = R.build("pr review octocat/hello-world#42 changes needs more docs")
        assert rows[0]["title"] == "Submit Review (changes)" and "needs more docs" in rows[0]["action"]["run"]
def t_pr_review_bad_verdict_errors():
    with world():
        C.write_token(TOK)
        rows = R.build("pr review octocat/hello-world#42 yolo")
        assert "must be approve" in rows[0]["title"]
def t_labels_picker_shows_more_row_when_capped():
    with world():
        C.write_token(TOK)
        capped_labels = [{"name": f"l{i}"} for i in range(P.MAX_CANDIDATES)]
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, capped_labels)):
            rows = R.build("pr labels octocat/hello-world#42")
        assert rows[-1]["title"] == "… more exist but aren't shown here"


def t_repo_bare_lists_my_repos():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [FX["repo_object"]])):
            rows = R.build("repo")
        assert titles(rows) == ["octocat/hello-world"]
def t_repo_starred_view():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [FX["repo_object"]])):
            rows = R.build("repo starred")
        assert titles(rows) == ["octocat/hello-world"]
def t_repo_search_two_step_send_trigger():
    with world():
        C.write_token(TOK)
        rows = R.build("repo search hello")
        assert rows[0]["action"]["fill"].endswith(f"hello{R.SEND} ")
        with fake_opener((200, {}, {"items": [FX["repo_object"]], "total_count": 1})):
            rows = R.build(f"repo search hello{R.SEND}")
        assert titles(rows) == ["octocat/hello-world"]
def t_repo_search_direct_name_lookup():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, FX["repo_object"]), (200, {}, FX["readme_response"])):
            rows = R.build(f"repo search octocat/hello-world{R.SEND}")
        assert titles(rows) == ["octocat/hello-world"] and "My first repository" in rows[0]["preview"]
def t_repo_sort_view_toggles():
    with world():
        C.write_token(TOK)
        rows = R.build("repo sort")
        assert rows[0]["title"] == "✓ Last Updated"
        rows = R.build("repo sort stars")
        assert "Sort set to Most Stars" in rows[0]["title"]
def t_repo_clone_action_opens_a_terminal():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [FX["repo_object"]])):
            rows = R.build("repo")
        clone = next(a for a in rows[0]["actions"] if a["title"] == "Clone")
        assert "git clone https://github.com/octocat/hello-world.git" in clone["term"] and "Projects/hello-world" in clone["term"]


def t_notifications_bare_lists_unread_with_mark_all_row():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [FX["notif_issue"]])) as op:
            rows = R.build("notifications")
        assert titles(rows) == ["Mark All as Read", "Something is broken", "Show All (incl. read)"]
        assert "all=false" in op.calls[0].full_url
def t_notifications_all_includes_read():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [FX["notif_release"]])) as op:
            rows = R.build("notifications all")
        assert "all=true" in op.calls[0].full_url
        assert "Show All" not in " ".join(titles(rows))
def t_notifications_empty_shows_no_notifications_row_not_just_show_all():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [])):
            rows = R.build("notifications")
        assert titles(rows) == ["No notifications", "Show All (incl. read)"], "the empty-list fallback was masked by the always-appended Show All row"
def t_notifications_filter_text_narrows_the_list():
    with world():
        C.write_token(TOK)
        with fake_opener((200, {}, [FX["notif_issue"], FX["notif_pr"]])):
            rows = R.build("notifications fix")
        assert "Fix the thing" in titles(rows) and "Something is broken" not in titles(rows)


def t_entry_selftest_without_a_tty_exits_nonzero():
    p = subprocess.run([sys.executable, "-B", str(ENTRY), "--selftest"], capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL)
    assert p.returncode != 0
