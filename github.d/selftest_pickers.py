# github selftest: pickers.py's candidate views and the merge/auto-merge/review/commits/linked-branch detail views.
import core as C
import pickers as P
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_parse_ref_good_and_bad():
    assert P.parse_ref("octocat/hello-world#42") == ("octocat/hello-world", 42)
    try: P.parse_ref("nope")
    except C.GitHubError: pass
    else: raise AssertionError("should have raised")
def t_owner_name_splits():
    assert P.owner_name("octocat/hello-world") == ("octocat", "hello-world")
def t_act_builds_ref_and_runs_through_me():
    row = P.act("label-add", "octocat/hello-world", 42, "bug", then="pr ")
    assert "--act label-add" in row["run"] and "octocat/hello-world#42" in row["run"] and "bug" in row["run"]


def t_labels_view_marks_applied_and_toggles_verb():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, FX["labels"])):
            rows = P.labels_view("pr", "octocat/hello-world", 42)
        assert titles(rows) == ["✓ bug", "enhancement"]
        assert "label-remove" in rows[0]["action"]["run"] and "label-add" in rows[1]["action"]["run"]
def t_assignees_view_marks_applied():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, FX["collaborators"])):
            rows = P.assignees_view("pr", "octocat/hello-world", 42)
        assert titles(rows) == ["✓ octocat", "monalisa"]
def t_reviewers_view_excludes_the_author():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, FX["collaborators"])):
            rows = P.reviewers_view("octocat/hello-world", 42)
        assert titles(rows) == ["monalisa"], "the PR author (octocat) must not be offered as a reviewer"
def t_milestone_view_marks_applied_and_offers_clear():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["pr_full"]), (200, {}, FX["milestones"])):
            rows = P.milestone_view("pr", "octocat/hello-world", 42)
        assert titles(rows) == ["✓ v1.0", "v2.0", "Clear Milestone"]
def t_projects_view_lists_candidates():
    with world():
        C.write_token(FX["tokens"]["classic"])
        import gql
        old = gql.projects_of
        gql.projects_of = lambda owner, name: FX["projects_v2"]
        try:
            rows = P.projects_view("pr", "octocat/hello-world", 42)
        finally:
            gql.projects_of = old
        assert titles(rows) == ["Roadmap"] and "project-add" in rows[0]["action"]["run"]


def t_merge_view_blocks_closed_and_conflicting():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, dict(FX["pr_full"], state="closed"))):
            assert "not open" in P.merge_view("octocat/hello-world", 42)[0]["title"]
        with fake_opener((200, {}, dict(FX["pr_full"], mergeable=False))):
            assert "conflict" in P.merge_view("octocat/hello-world", 42)[0]["title"]
def t_merge_view_offers_three_methods_when_clean():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["pr_full"])):
            rows = P.merge_view("octocat/hello-world", 42)
        assert titles(rows) == ["Merge (merge)", "Merge (squash)", "Merge (rebase)"]
def t_automerge_view_shows_disable_when_enabled():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, dict(FX["pr_full"], auto_merge={"merge_method": "squash"}))):
            rows = P.automerge_view("octocat/hello-world", 42)
        assert titles(rows)[0] == "Disable Auto-merge"
def t_review_view_has_three_fixed_rows():
    rows = P.review_view("octocat/hello-world", 42)
    assert titles(rows) == ["Approve", "Request Changes", "Comment"]
    assert "run" in rows[0]["action"], "Approve needs no typed body: it runs immediately"
    assert rows[1]["action"] == {"fill": "github pr review octocat/hello-world#42 changes "}
    assert rows[2]["action"] == {"fill": "github pr review octocat/hello-world#42 comment "}
def t_commits_view_parses_list():
    with world():
        C.write_token(FX["tokens"]["classic"])
        commits = [{"sha": "abcdef1234567", "commit": {"message": "Fix the thing\n\nmore detail"}, "html_url": "https://github.com/x/y/commit/abcdef1234567"}]
        with fake_opener((200, {}, commits)):
            rows = P.commits_view("octocat/hello-world", 42)
        assert rows[0]["title"] == "abcdef1 Fix the thing"
def t_linked_branch_view_names_default_branch():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((200, {}, FX["repo_full"])):
            rows = P.linked_branch_view("octocat/hello-world", 7)
        assert "main" in rows[0]["subtitle"]
