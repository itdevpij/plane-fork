# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for grouped workspace-view issues.

``GET /api/workspaces/<slug>/issues/`` keeps the ungrouped spreadsheet payload
when ``group_by`` is omitted, and returns grouped pagination when Kanban asks
for ``group_by``. Results stay scoped to projects the caller belongs to.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State, User, WorkspaceMember

ISSUES_URL = "/api/workspaces/{slug}/issues/"


def _make_user(prefix):
    unique_id = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{unique_id}@plane.so",
        username=f"{prefix}_{unique_id}",
    )


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _make_issue(name, project, workspace, state, author, priority="none"):
    issue = Issue(name=name, project=project, workspace=workspace, state=state, priority=priority)
    issue.save(created_by_id=author.id)
    return issue


@pytest.fixture
def member(db, workspace):
    user = _make_user("member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def own_project(db, workspace, member):
    project = Project.objects.create(name="Own", identifier="OWN", workspace=workspace, network=0)
    ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=15)
    return project


@pytest.fixture
def secret_project(db, workspace, create_user):
    project = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, network=0)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def grouped_issues(db, workspace, member, own_project, secret_project):
    own_started = State.objects.create(
        name="Doing", project=own_project, workspace=workspace, group="started", default=True
    )
    own_backlog = State.objects.create(name="Backlog", project=own_project, workspace=workspace, group="backlog")
    secret_started = State.objects.create(
        name="Doing", project=secret_project, workspace=workspace, group="started", default=True
    )
    started_issue = _make_issue("Started", own_project, workspace, own_started, member, priority="high")
    backlog_issue = _make_issue("Backlog", own_project, workspace, own_backlog, member, priority="low")
    secret_issue = _make_issue("Secret", secret_project, workspace, secret_started, member, priority="high")
    return {
        "started": started_issue,
        "backlog": backlog_issue,
        "secret": secret_issue,
    }


@pytest.mark.contract
class TestWorkspaceViewIssuesGrouping:
    @pytest.mark.django_db
    def test_ungrouped_list_stays_flat(self, workspace, member, grouped_issues):
        response = _client(member).get(ISSUES_URL.format(slug=workspace.slug))
        assert response.status_code == status.HTTP_200_OK, response.data
        assert isinstance(response.data["results"], list)
        ids = {str(row["id"]) for row in response.data["results"]}
        assert str(grouped_issues["started"].id) in ids
        assert str(grouped_issues["backlog"].id) in ids
        assert str(grouped_issues["secret"].id) not in ids

    @pytest.mark.django_db
    def test_group_by_state_group(self, workspace, member, grouped_issues):
        response = _client(member).get(
            ISSUES_URL.format(slug=workspace.slug),
            {"group_by": "state__group", "per_page": 30},
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        results = response.data["results"]
        assert isinstance(results, dict)
        assert str(grouped_issues["started"].id) in {str(row["id"]) for row in results["started"]["results"]}
        assert str(grouped_issues["backlog"].id) in {str(row["id"]) for row in results["backlog"]["results"]}
        started_ids = {str(row["id"]) for row in results["started"]["results"]}
        assert str(grouped_issues["secret"].id) not in started_ids

    @pytest.mark.django_db
    def test_group_by_priority(self, workspace, member, grouped_issues):
        response = _client(member).get(
            ISSUES_URL.format(slug=workspace.slug),
            {"group_by": "priority", "per_page": 30},
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        results = response.data["results"]
        assert str(grouped_issues["started"].id) in {str(row["id"]) for row in results["high"]["results"]}
        assert str(grouped_issues["backlog"].id) in {str(row["id"]) for row in results["low"]["results"]}
        high_ids = {str(row["id"]) for row in results["high"]["results"]}
        assert str(grouped_issues["secret"].id) not in high_ids
