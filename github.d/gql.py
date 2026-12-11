# github gql: the handful of actions REST cannot do (Projects v2, auto-merge toggle, ready-for-review, linked branches).
# Everything else (lists, search, close/reopen, merge, review, assignees, labels, milestone, create) is REST.
import core as C

PROJECTS_PER_OWNER = 20
PROJECTS_OF_REPO = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    projectsV2(first: 20) { nodes { id title number } }
    owner { ... on ProjectV2Owner { projectsV2(first: 20) { nodes { id title number } } } }
  }
}
"""
ADD_TO_PROJECT = """
mutation($project: ID!, $content: ID!) { addProjectV2ItemById(input: {projectId: $project, contentId: $content}) { item { id } } }
"""
ENABLE_AUTOMERGE = """
mutation($pr: ID!, $method: PullRequestMergeMethod!) { enablePullRequestAutoMerge(input: {pullRequestId: $pr, mergeMethod: $method}) { clientMutationId } }
"""
DISABLE_AUTOMERGE = """
mutation($pr: ID!) { disablePullRequestAutoMerge(input: {pullRequestId: $pr}) { clientMutationId } }
"""
READY_FOR_REVIEW = """
mutation($pr: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $pr}) { clientMutationId } }
"""
CREATE_LINKED_BRANCH = """
mutation($issue: ID!, $oid: GitObjectID!, $name: String) {
  createLinkedBranch(input: {issueId: $issue, oid: $oid, name: $name}) { linkedBranch { ref { name } } }
}
"""
DELETE_LINKED_BRANCH = """
mutation($branch: ID!) { deleteLinkedBranch(input: {linkedBranchId: $branch}) { clientMutationId } }
"""
SEARCH_DISCUSSIONS = """
query($q: String!, $first: Int!) {
  search(query: $q, type: DISCUSSION, first: $first) {
    nodes {
      ... on Discussion {
        id title publishedAt url upvoteCount
        repository { nameWithOwner }
        category { name }
        comments { totalCount }
        answer { id }
        author { login }
      }
    }
  }
}
"""
PROJECT_FIELDS = """
id title public closed shortDescription url createdAt updatedAt
creator { login }
viewerCanClose viewerCanUpdate viewerCanReopen
"""
VIEWER_PROJECTS = f"""
query($first: Int!) {{
  viewer {{ projectsV2(first: $first) {{ nodes {{ {PROJECT_FIELDS} }} }} }}
}}
"""
PROJECT_DETAILS = f"""
query($id: ID!) {{
  node(id: $id) {{ ... on ProjectV2 {{ {PROJECT_FIELDS} readme }} }}
}}
"""
UPDATE_PROJECT_STATUS = """
mutation($project: ID!, $closed: Boolean!) {
  updateProjectV2(input: {projectId: $project, closed: $closed}) { projectV2 { closed } }
}
"""
VIEWER_STATS = """
query {
  viewer {
    login
    followers { totalCount }
    following { totalCount }
    starredRepositories { totalCount }
    pullRequestsAuthored: pullRequests { totalCount }
    pullRequestsMerged: pullRequests(states: [MERGED]) { totalCount }
    pullRequestsOpen: pullRequests(states: [OPEN]) { totalCount }
    issuesAuthored: issues { totalCount }
    issuesOpen: issues(states: [OPEN]) { totalCount }
    contributionsCollection { totalCommitContributions }
    publicRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    ownedRepositories: repositories(ownerAffiliations: OWNER) { totalCount }
  }
}
"""


def projects_of(owner, name):
    data = C.graphql(PROJECTS_OF_REPO, {"owner": owner, "name": name})
    repo = data.get("repository") or {}
    repo_nodes = ((repo.get("projectsV2") or {}).get("nodes")) or []
    owner_nodes = ((repo.get("owner") or {}).get("projectsV2") or {}).get("nodes") or []
    seen, out = set(), []
    for p in repo_nodes + owner_nodes:
        if not isinstance(p, dict) or p.get("id") in seen: continue
        seen.add(p["id"])
        out.append(p)
    return out
def add_to_project(project_id, content_id):
    data = C.graphql(ADD_TO_PROJECT, {"project": project_id, "content": content_id})
    return bool(((data.get("addProjectV2ItemById") or {}).get("item") or {}).get("id"))
def set_automerge(pr_node_id, method): C.graphql(ENABLE_AUTOMERGE, {"pr": pr_node_id, "method": method})
def clear_automerge(pr_node_id): C.graphql(DISABLE_AUTOMERGE, {"pr": pr_node_id})
def mark_ready(pr_node_id): C.graphql(READY_FOR_REVIEW, {"pr": pr_node_id})
def create_linked_branch(issue_node_id, oid, name=None): C.graphql(CREATE_LINKED_BRANCH, {"issue": issue_node_id, "oid": oid, "name": name})
def delete_linked_branch(branch_node_id): C.graphql(DELETE_LINKED_BRANCH, {"branch": branch_node_id})
def search_discussions(query, first):
    data = C.graphql(SEARCH_DISCUSSIONS, {"q": query, "first": first})
    nodes = ((data.get("search") or {}).get("nodes")) or []
    out = []
    for n in nodes:
        if n is None: continue  # a real, documented GraphQL shape for an inaccessible search hit — safe to skip
        if not isinstance(n, dict) or not n.get("id"): raise C.GitHubError("unexpected answer from GitHub")
        out.append(n)
    return out
def viewer_projects(first):
    data = C.graphql(VIEWER_PROJECTS, {"first": first})
    nodes = ((data.get("viewer") or {}).get("projectsV2") or {}).get("nodes") or []
    out = []
    for n in nodes:
        if n is None: continue
        if not isinstance(n, dict) or not n.get("id"): raise C.GitHubError("unexpected answer from GitHub")
        out.append(n)
    return out
def project_details(node_id):
    data = C.graphql(PROJECT_DETAILS, {"id": node_id})
    node = data.get("node")
    if not isinstance(node, dict) or not node.get("id"): raise C.GitHubError("project not found")
    return node
def update_project_status(project_id, closed):
    data = C.graphql(UPDATE_PROJECT_STATUS, {"project": project_id, "closed": closed})
    return ((data.get("updateProjectV2") or {}).get("projectV2") or {}).get("closed")
VIEWER_STATS_COUNT_FIELDS = ("followers", "following", "starredRepositories", "pullRequestsAuthored",
                             "pullRequestsMerged", "pullRequestsOpen", "issuesAuthored", "issuesOpen",
                             "contributionsCollection", "publicRepos", "ownedRepositories")
def viewer_stats():
    data = C.graphql(VIEWER_STATS)
    viewer = data.get("viewer")
    # `x or {}` only substitutes {} for a FALSY x; a truthy non-dict sub-field (e.g. a string) would pass through
    # and crash stats_count()'s later `.get("totalCount")` with an AttributeError instead of a clean GitHubError —
    # validated here instead, matching search_discussions()/viewer_projects()'s per-element rigor (caught in review).
    if (not isinstance(viewer, dict) or not C.LOGIN_RE.fullmatch(viewer.get("login") or "")
            or any(viewer.get(k) is not None and not isinstance(viewer[k], dict) for k in VIEWER_STATS_COUNT_FIELDS)):
        raise C.GitHubError("unexpected answer from GitHub")
    return viewer
