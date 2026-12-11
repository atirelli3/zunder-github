# github selftest: create.py's key:value parser, validators, previews and the two "new" views.
import core as C
import create as Cr
from selftest_util import fake_opener, fixture, titles, world

FX = fixture()


def t_split_kv_separates_positional_from_keys():
    pos, kv = Cr.split_kv("octocat/hello-world main fix title words body: line one two")
    assert pos == "octocat/hello-world main fix title words" and kv == {"body": "line one two"}
def t_names_splits_on_comma_and_space():
    assert Cr.names("a, b  c") == ["a", "b", "c"]
    assert Cr.names("") == []
def t_flag_recognises_truthy_strings():
    assert Cr.flag({"draft": "yes"}, "draft") and Cr.flag({"draft": "TRUE"}, "draft")
    assert not Cr.flag({"draft": "nope"}, "draft") and not Cr.flag({}, "draft")


def t_parse_pr_needs_four_positional_fields():
    try: Cr.parse_pr("octocat/hello-world main")
    except C.GitHubError as e: assert "need" in str(e)
    else: raise AssertionError("should have raised")
def t_parse_pr_rejects_bad_repo_and_automerge():
    try: Cr.parse_pr("not-a-repo main fix Title")
    except C.GitHubError as e: assert "owner/repo" in str(e)
    try: Cr.parse_pr("octocat/hello-world main fix Title automerge:bogus")
    except C.GitHubError as e: assert "automerge" in str(e)
def t_parse_pr_full_fields():
    d = Cr.parse_pr("octocat/hello-world fix-branch main Fix the thing body: it fixes it draft:yes automerge:squash "
                     "reviewers:a,b assignees:c labels:bug,ui milestone:v1.0 projects:Roadmap")
    assert d == {"repo": "octocat/hello-world", "head": "fix-branch", "base": "main", "title": "Fix the thing",
                 "body": "it fixes it", "draft": True, "automerge": "squash", "reviewers": ["a", "b"], "assignees": ["c"],
                 "labels": ["bug", "ui"], "milestone": "v1.0", "projects": ["Roadmap"]}
def t_parse_issue_needs_repo_and_title():
    try: Cr.parse_issue("octocat/hello-world")
    except C.GitHubError as e: assert "need" in str(e)
    d = Cr.parse_issue("octocat/hello-world Something broke labels:bug")
    assert d["repo"] == "octocat/hello-world" and d["title"] == "Something broke" and d["labels"] == ["bug"]


DISARMED = {"fill": "github "}
def t_new_pr_view_empty_shows_instructions():
    rows = Cr.new_pr_view("")
    assert titles(rows) == ["Create Pull Request"] and rows[0]["action"] == DISARMED
def t_new_issue_view_empty_shows_instructions():
    rows = Cr.new_issue_view("")
    assert titles(rows) == ["Create Issue"]
def t_new_pr_view_parse_error_disarms():
    rows = Cr.new_pr_view("nope")
    assert rows[0]["action"] == DISARMED
def t_new_pr_view_arms_only_when_repo_and_branches_exist():
    with world():
        C.write_token(FX["tokens"]["classic"])
        with fake_opener((404, {}, {"message": "Not Found"})):
            rows = Cr.new_pr_view("octocat/hello-world fix-branch main Fix it")
            assert rows[0]["action"] == DISARMED and "not found" in rows[0]["preview"]
        with fake_opener((200, {}, FX["repo_full"]), (200, {}, {}), (200, {}, {})) as op:
            rows = Cr.new_pr_view("octocat/hello-world fix-branch main Fix it")
            assert rows[0]["action"] != DISARMED and rows[0]["title"] == "Create This Pull Request"
            assert len(op.calls) == 3, "repo + head branch + base branch, no milestone call when none is given"
