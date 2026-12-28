import json

import pytest

from conftest import PROJECT_PATH, load_module

SHA = "a" * 40
BUILDER = "qubesos-bot"
COMPONENT_TITLE = "core-admin v4.3.1 (r4.3)"
COMPONENT_COMMAND = f"Upload-component r4.3 core-admin {SHA} current all"
TEMPLATE_TITLE = "qubes-template-fedora-45 4.3.0-202601010101 (r4.3)"
TEMPLATE_COMMAND = (
    "Upload-template r4.3 fedora-45 4.3.0-202601010101 templates-itl"
)


def make_issue(number, title, body, author=BUILDER, labels=()):
    return {
        "number": number,
        "id": f"id{number}",
        "title": title,
        "body": f"`{body}`",
        "createdAt": "2026-01-01T00:00:00Z",
        "author": {"login": author} if author else None,
        "labels": {"nodes": [{"name": label} for label in labels]},
        "reactions": {"nodes": []},
    }


def component_issue(number, author=BUILDER):
    return make_issue(number, COMPONENT_TITLE, COMPONENT_COMMAND, author)


def template_issue(number, author=BUILDER):
    return make_issue(number, TEMPLATE_TITLE, TEMPLATE_COMMAND, author)


def run_script_on_issues(monkeypatch, name, args, issues):
    script = load_module(name.replace("-", "_"), PROJECT_PATH / "utils" / name)
    actions = []
    edges = [{"node": issue, "cursor": "c"} for issue in issues]
    page = {"edges": edges, "pageInfo": {"hasNextPage": False}}
    response = json.dumps({"data": {"resource": {"issues": page}}})
    monkeypatch.setattr(script, "graphql", lambda query: response)
    monkeypatch.setattr(script, "sign_command", lambda cmd: cmd, raising=False)
    monkeypatch.setattr(
        script,
        "comment_issue",
        lambda _id, no, _body: actions.append(("comment", no)),
    )
    monkeypatch.setattr(
        script,
        "close_issue",
        lambda _id, no, reason="": actions.append(("close", no)),
    )
    monkeypatch.setattr("sys.argv", [name, *args])
    script.main()
    return actions


def test_upload_repo_comments_only_on_issues_of_builders(monkeypatch):
    issues = [
        component_issue(1, "random-user"),
        component_issue(2, None),
        component_issue(3, "qubesos-secondary-bot"),
        component_issue(4),
    ]
    args = ["r4.3", "current", "--all"]
    actions = run_script_on_issues(
        monkeypatch, "updates-upload-repo", args, issues
    )
    assert actions == [("comment", 3), ("comment", 4)]


@pytest.mark.parametrize(
    "repo_name, title, command",
    [
        ("current", "linux-kernel v4.3.1 (r4.3)", COMPONENT_COMMAND),
        ("current", "core-admin v4.3.1 (r4.2)", COMPONENT_COMMAND),
        (
            "current",
            COMPONENT_TITLE,
            f"Upload-component r4.3 a b {SHA} current all",
        ),
        ("current", COMPONENT_TITLE, "Upload a b current repo"),
        (
            "templates-itl",
            "qubes-template-debian-13 4.3.0-1 (r4.3)",
            TEMPLATE_COMMAND,
        ),
        (
            "templates-itl",
            TEMPLATE_TITLE,
            "Upload-template r4.3 a templates-itl",
        ),
    ],
)
def test_upload_repo_skips_unexpected_commands(
    monkeypatch, repo_name, title, command
):
    build = {"current": component_issue, "templates-itl": template_issue}
    issues = [make_issue(1, title, command), build[repo_name](2)]
    args = ["r4.3", repo_name, "--all"]
    actions = run_script_on_issues(
        monkeypatch, "updates-upload-repo", args, issues
    )
    assert actions == [("comment", 2)]


@pytest.mark.parametrize(
    "author, closed",
    [
        ("random-user", []),
        (None, []),
        (
            "qubesos-secondary-bot",
            [("close", 3), ("comment", 1), ("close", 1)],
        ),
    ],
)
def test_cleanup_closes_only_issues_of_builders(monkeypatch, author, closed):
    issues = [
        make_issue(1, COMPONENT_TITLE, "", labels=["r4.3-host-cur-test"]),
        make_issue(2, "core-admin bogus (r4.3)", "", author),
        make_issue(3, "lvm2 v2.3 (r4.3)", "", author, ["r4.3-host-stable"]),
    ]
    actions = run_script_on_issues(
        monkeypatch, "cleanup-updates-status", [], issues
    )
    assert actions == closed
