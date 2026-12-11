# github selftest: workflows.py normalisation, status mapping, rows/actions, fetch, filter, dispatch wizard.
import core as C
import workflows as W
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_status_key_covers_the_raycast_status_x_conclusion_matrix():
    assert W.status_key("queued", "") == "queued"
    assert W.status_key("in_progress", "") == "in_progress"
    assert W.status_key("completed", "success") == "success"
    assert W.status_key("completed", "failure") == "failure"
    assert W.status_key("completed", "startup_failure") == "failure"
    assert W.status_key("completed", "cancelled") == "cancelled"
    assert W.status_key("completed", "neutral") == "other"
    assert W.status_key("completed", "skipped") == "other"
def t_status_label_is_human_readable():
    assert W.status_label("queued", "") == "Queued"
    assert W.status_label("completed", "success") == "Success"
    assert W.status_label("completed", "action_required") == "Action Required"
def t_glyph_distinguishes_success_from_failure():
    success = W.norm(FX["run_success"], "octocat/hello-world")
    failure = W.norm(FX["run_failure"], "octocat/hello-world")
    assert W.glyph_of(success) != W.glyph_of(failure)


def t_norm_rejects_non_dict_and_missing_id():
    try: W.norm("nope", "octocat/hello-world")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
    try: W.norm({"name": "CI"}, "octocat/hello-world")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_norm_extracts_first_line_of_commit_message():
    item = W.norm(FX["run_queued"], "octocat/hello-world")
    assert item["message"] == "Fix the thing" and item["branch"] == "main" and item["id"] == 1001


def t_actions_queued_offers_cancel_not_rerun():
    item = W.norm(FX["run_queued"], "octocat/hello-world")
    titles_ = [a["title"] for a in W.actions_of(item)]
    assert "Cancel Run" in titles_ and "Rerun Workflow" not in titles_ and "Delete Run" in titles_
def t_actions_completed_success_offers_rerun_not_rerun_failed():
    item = W.norm(FX["run_success"], "octocat/hello-world")
    titles_ = [a["title"] for a in W.actions_of(item)]
    assert "Rerun Workflow" in titles_ and "Rerun Failed Jobs" not in titles_ and "Cancel Run" not in titles_
def t_actions_completed_failure_offers_rerun_failed_jobs():
    item = W.norm(FX["run_failure"], "octocat/hello-world")
    titles_ = [a["title"] for a in W.actions_of(item)]
    assert "Rerun Workflow" in titles_ and "Rerun Failed Jobs" in titles_
def t_row_shape():
    item = W.norm(FX["run_success"], "octocat/hello-world")
    r = W.row(item, now=0)
    assert r["title"] == "CI: Add the feature" and r["hint"] == "Success"


def t_fetch_runs_hits_the_actions_runs_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"workflow_runs": [FX["run_success"]], "total_count": 1})) as op:
            items = W.fetch_runs("octocat/hello-world")
        assert len(items) == 1 and "/repos/octocat/hello-world/actions/runs" in op.calls[0].full_url
def t_fetch_runs_rejects_unexpected_shape():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"not": "it"})):
            try: W.fetch_runs("octocat/hello-world")
            except C.GitHubError as e: assert "unexpected" in str(e)
            else: raise AssertionError("should have raised")
def t_fetch_workflows_hits_the_actions_workflows_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["workflows_list"])) as op:
            data = W.fetch_workflows("octocat/hello-world")
        assert data[0]["name"] == "CI" and "/actions/workflows" in op.calls[0].full_url
def t_filter_local_matches_name_message_branch():
    items = [W.norm(FX["run_success"], "octocat/hello-world"), W.norm(FX["run_failure"], "octocat/hello-world")]
    assert len(W.filter_local(items, ["feature"])) == 1
    assert len(W.filter_local(items, ["fix-branch"])) == 1
    assert len(W.filter_local(items, [])) == 2


def t_split_dispatch_parses_workflow_ref_and_inputs():
    pos, kv = W.split_dispatch("ci.yml ref:main environment:staging")
    assert pos == "ci.yml" and kv == {"ref": "main", "environment": "staging"}
def t_split_dispatch_rejects_a_token_without_a_colon():
    try: W.split_dispatch("ci.yml ref:main notakeyvalue")
    except C.GitHubError as e: assert "key:value" in str(e)
    else: raise AssertionError("should have raised")
def t_split_dispatch_rejects_duplicate_keys():
    try: W.split_dispatch("ci.yml ref:main foo:1 foo:2")
    except C.GitHubError as e: assert "duplicate" in str(e)
    else: raise AssertionError("should have raised")
def t_split_dispatch_never_lets_a_colon_inside_prose_fabricate_a_second_key():
    # a naive "value runs until the next key:" grammar would silently mis-split this into two inputs
    # (caught in review); the strict one-token-per-pair grammar instead raises on the un-keyed "to" token.
    try: W.split_dispatch("ci.yml ref:main note:deploy to prod")
    except C.GitHubError as e: assert "key:value" in str(e)
    else: raise AssertionError("should have raised")
def t_parse_dispatch_requires_workflow_and_ref():
    try: W.parse_dispatch("")
    except C.GitHubError as e: assert "workflow" in str(e)
    else: raise AssertionError("should have raised")
    try: W.parse_dispatch("ci.yml")
    except C.GitHubError as e: assert "ref" in str(e)
    else: raise AssertionError("should have raised")
    d = W.parse_dispatch("ci.yml ref:main")
    assert d == {"workflow": "ci.yml", "ref": "main", "inputs": {}}
def t_dispatch_view_empty_lists_workflows_and_grammar():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["workflows_list"])):
            rows = W.dispatch_view("octocat/hello-world", "")
        assert titles(rows) == ["Dispatch a Workflow", "CI"]
def t_dispatch_view_surfaces_malformed_workflow_entries_instead_of_silently_dropping_them():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["workflows_list_with_malformed_entry"])):
            rows = W.dispatch_view("octocat/hello-world", "")
        assert titles(rows) == ["Dispatch a Workflow", "CI", "1 workflow(s) had an unexpected shape and aren't listed"]
def t_dispatch_view_with_text_previews_and_enables_action():
    rows = W.dispatch_view("octocat/hello-world", "ci.yml ref:main")
    assert rows[0]["title"] == "Dispatch This Workflow" and rows[0]["action"] is not None
    assert "Ref      : main" in rows[0]["preview"]
def t_dispatch_view_with_bad_text_shows_error_not_action():
    rows = W.dispatch_view("octocat/hello-world", "ref:main")
    assert rows[0]["action"] == {"fill": "github "}, "a parse error falls back to C.R()'s default action, not the dispatch action"
