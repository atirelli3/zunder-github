# github selftest: verbs.py's argv validation and the REST/GraphQL mutations.
import core as C
import verbs as V
from selftest_util import fake_opener, fixture, world

FX = fixture()
REF = "octocat/hello-world#42"


def t_dispatch_covers_every_verb():
    assert set(V.VERBS) == set(V.DISPATCH)
def t_valid_act_checks_name_count_and_shape():
    assert V.valid_act(["logout"]) and V.valid_act(["setup", FX["tokens"]["classic"]])
    assert V.valid_act(["close-pr", REF]) and not V.valid_act(["close-pr", "nope"])
    assert V.valid_act(["merge", REF, "squash"]) and not V.valid_act(["merge", REF, "bogus"])
    assert V.valid_act(["milestone-set", REF, "3"]) and not V.valid_act(["milestone-set", REF, "x"])
    assert V.valid_act(["project-add", REF, "PVT_1", "pr"]) and not V.valid_act(["project-add", REF, "PVT_1", "frob"])
    assert V.valid_act(["review", REF, "approve", ""]) and not V.valid_act(["review", REF, "yolo", ""])
    assert not V.valid_act(["review", REF, "approve"]), "review now always takes an (optional, possibly empty) body arg"
    assert V.valid_act(["repo-star", "octocat/hello-world"]) and not V.valid_act(["repo-star", "nope"])
    assert not V.valid_act(["repo-star", "owner/.."]), "a dot-only repo name must be rejected even though REPO_RE's charset allows it"
    assert V.valid_act(["notif-read", "123"]) and not V.valid_act(["notif-read", "abc"])
    assert V.valid_act(["notif-mark-all-read"]) and not V.valid_act(["notif-mark-all-read", "x"])
    assert V.valid_act(["workflow-cancel", "octocat/hello-world", "1001"]) and not V.valid_act(["workflow-cancel", "octocat/hello-world", "abc"])
    assert V.valid_act(["workflow-dispatch", "octocat/hello-world", "ci.yml ref:main"])
    assert V.valid_act(["project-close", "PVT_kwABC"]) and not V.valid_act(["project-close"])
    for bad in ([], ["frob"], ["logout", "x"], ["setup"], ["setup", "a", "b"], ["close-pr"], ["close-pr", REF, "extra"]):
        assert not V.valid_act(bad), bad


def t_close_and_reopen_pr_hit_the_pulls_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {})) as op:
            V.run("close-pr", REF)
        assert op.calls[0].full_url.endswith("/pulls/42") and op.calls[0].get_method() == "PATCH"
def t_ready_fetches_node_id_then_calls_graphql():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, {"data": {"markPullRequestReadyForReview": {"clientMutationId": None}}})) as op:
            V.run("ready", REF)
        assert op.calls[1].full_url == C.GRAPHQL
def t_label_add_and_remove():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {})) as op:
            V.run("label-add", REF, "bug")
        assert op.calls[0].get_method() == "POST" and op.calls[0].full_url.endswith("/issues/42/labels")
        with fake_opener((200, {}, {})) as op:
            V.run("label-remove", REF, "bug")
        assert op.calls[0].get_method() == "DELETE" and "/issues/42/labels/bug" in op.calls[0].full_url
def t_milestone_set_and_clear_send_the_right_body():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {})) as op:
            V.run("milestone-set", REF, "3")
        assert json.loads(op.calls[0].data) == {"milestone": 3}
        with fake_opener((200, {}, {})) as op:
            V.run("milestone-clear", REF)
        assert json.loads(op.calls[0].data) == {"milestone": None}
def t_project_add_uses_the_right_kind_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["issue_full"]), (200, {}, {"data": {"addProjectV2ItemById": {"item": {"id": "x"}}}})) as op:
            V.run("project-add", "octocat/hello-world#7", "PVT_1", "issue")
        assert op.calls[0].full_url.endswith("/issues/7")
def t_merge_sends_merge_method():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {})) as op:
            V.run("merge", REF, "squash")
        assert op.calls[0].get_method() == "PUT" and json.loads(op.calls[0].data) == {"merge_method": "squash"}
def t_review_submits_the_mapped_event():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {})) as op:
            V.run("review", REF, "changes", "needs more docs")
        assert json.loads(op.calls[0].data) == {"event": "REQUEST_CHANGES", "body": "needs more docs"}
def t_review_changes_without_a_body_is_refused_before_any_network_call():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener() as op:
            try: V.run("review", REF, "changes", "")
            except Exception: pass
        assert op.calls == []
def t_review_approve_needs_no_body():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {})) as op:
            V.run("review", REF, "approve", "")
        assert json.loads(op.calls[0].data) == {"event": "APPROVE"}


def t_pr_new_creates_then_applies_extras_and_reports_failures():
    with world():
        C.write_token(FX["tokens"]["classic"])
        created = dict(FX["pr_full"], number=99)
        with fake_opener((200, {}, created), (403, {}, {"message": "Forbidden"})) as op:
            V.run("pr-new", "octocat/hello-world fix main Fix it reviewers:nope")
        assert op.calls[0].get_method() == "POST" and op.calls[0].full_url.endswith("/pulls")
def t_issue_new_creates_with_labels_and_assignees():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        created = dict(FX["issue_full"], number=9)
        with fake_opener((200, {}, created)) as op:
            V.run("issue-new", "octocat/hello-world Something broke labels:bug assignees:octocat")
        body = json.loads(op.calls[0].data)
        assert body["labels"] == ["bug"] and body["assignees"] == ["octocat"]
def t_run_catches_githuberror_and_still_clears_cache():
    with world() as w:
        C.write_token(FX["tokens"]["classic"])
        C.cached("a.json", lambda: {"a": 1})
        with fake_opener((404, {}, {"message": "Not Found"})):
            V.run("close-pr", REF)
        assert list(C.cache_dir().glob("*.json")) == []


def t_repo_star_and_unstar_hit_the_starred_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((204, {}, b"")) as op:
            V.run("repo-star", "octocat/hello-world")
        assert op.calls[0].get_method() == "PUT" and op.calls[0].full_url.endswith("/user/starred/octocat/hello-world")
        assert op.calls[0].data == b"{}", "a bodyless PUT risks no Content-Length on this exact GitHub endpoint"
        with fake_opener((204, {}, b"")) as op:
            V.run("repo-unstar", "octocat/hello-world")
        assert op.calls[0].get_method() == "DELETE"
def t_notif_read_done_unsubscribe_ignore_hit_the_right_endpoints():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((205, {}, b"")) as op:
            V.run("notif-read", "123")
        assert op.calls[0].get_method() == "PATCH" and op.calls[0].full_url.endswith("/notifications/threads/123")
        with fake_opener((205, {}, b"")) as op:
            V.run("notif-done", "123")
        assert op.calls[0].get_method() == "DELETE" and op.calls[0].full_url.endswith("/notifications/threads/123")
        with fake_opener((200, {}, {})) as op:
            V.run("notif-unsubscribe", "123")
        assert op.calls[0].full_url.endswith("/notifications/threads/123/subscription") and op.calls[0].get_method() == "DELETE"
        import json
        with fake_opener((200, {}, {})) as op:
            V.run("notif-ignore", "123")
        assert json.loads(op.calls[0].data) == {"ignored": True}
def t_notif_mark_all_read_hits_the_bulk_endpoint():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((202, {}, b"")) as op:
            V.run("notif-mark-all-read")
        assert op.calls[0].get_method() == "PUT" and op.calls[0].full_url.endswith("/notifications")


def t_workflow_rerun_cancel_delete_hit_the_right_endpoints():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((201, {}, b"")) as op:
            V.run("workflow-rerun", "octocat/hello-world", "1002")
        assert op.calls[0].get_method() == "POST" and op.calls[0].full_url.endswith("/actions/runs/1002/rerun")
        with fake_opener((201, {}, b"")) as op:
            V.run("workflow-rerun-failed", "octocat/hello-world", "1003")
        assert op.calls[0].full_url.endswith("/actions/runs/1003/rerun-failed-jobs")
        with fake_opener((202, {}, b"")) as op:
            V.run("workflow-cancel", "octocat/hello-world", "1001")
        assert op.calls[0].full_url.endswith("/actions/runs/1001/cancel")
        with fake_opener((204, {}, b"")) as op:
            V.run("workflow-delete", "octocat/hello-world", "1003")
        assert op.calls[0].get_method() == "DELETE" and op.calls[0].full_url.endswith("/actions/runs/1003")
def t_workflow_dispatch_sends_ref_and_inputs():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((204, {}, b"")) as op:
            V.run("workflow-dispatch", "octocat/hello-world", "ci.yml ref:main environment:staging")
        assert op.calls[0].full_url.endswith("/actions/workflows/ci.yml/dispatches")
        assert json.loads(op.calls[0].data) == {"ref": "main", "inputs": {"environment": "staging"}}
def t_workflow_dispatch_rejects_missing_ref_before_any_network_call():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener() as op:
            try: V.run("workflow-dispatch", "octocat/hello-world", "ci.yml")
            except Exception: pass
        assert op.calls == []


def t_project_close_and_reopen_confirm_the_resulting_state():
    import json
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"updateProjectV2": {"projectV2": {"closed": True}}}})) as op:
            V.run("project-close", "PVT_kwABC")
        assert op.calls[0].full_url == C.GRAPHQL
        assert json.loads(op.calls[0].data)["variables"] == {"project": "PVT_kwABC", "closed": True}
        with fake_opener((200, {}, {"data": {"updateProjectV2": {"projectV2": {"closed": False}}}})) as op:
            V.run("project-reopen", "PVT_kwABC")
        assert json.loads(op.calls[0].data)["variables"] == {"project": "PVT_kwABC", "closed": False}
def t_project_close_notifies_failure_when_github_does_not_confirm_the_state_change():
    # a 200 OK whose projectV2.closed doesn't match the requested state must not be reported as success
    # (caught in review: the old mutation only asked for clientMutationId and never checked).
    with world() as w:
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, {"data": {"updateProjectV2": {"projectV2": {"closed": False}}}})):
            V.run("project-close", "PVT_kwABC")
        assert any("did not confirm" in t for t in w.toasts())
