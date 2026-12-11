"""
多人协作与权限测试

覆盖四种角色：
  viewer 只读 / editor 读写（可删自己） / admin 管理员 / owner 所有者
"""

import pytest


PASSWORD = "password123"


def register(client, username: str) -> dict:
    """注册并登录，返回认证请求头"""
    client.post(
        "/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": PASSWORD,
        },
    )
    token = client.post(
        "/auth/login", data={"username": username, "password": PASSWORD}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def me(client, headers) -> dict:
    return client.get("/auth/me", headers=headers).json()


def invite(client, headers, project_id: int, username: str, role: str = "editor"):
    resp = client.post(
        f"/projects/{project_id}/members",
        json={"username": username, "role": role},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def add_todo(client, headers, project_id: int, title: str = "任务"):
    resp = client.post(
        "/todos/",
        json={"title": title, "project_id": project_id},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def add_group(client, headers, project_id: int, name: str = "分组"):
    resp = client.post(
        "/groups/", json={"name": name, "project_id": project_id}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture
def owner(client, auth_headers):
    return auth_headers


@pytest.fixture
def project(client, owner, default_project_id):
    return default_project_id


class TestMemberManagement:
    def test_creator_is_owner_and_listed(self, client, owner, project):
        resp = client.get(f"/projects/{project}/members", headers=owner)
        assert resp.status_code == 200
        members = resp.json()
        assert len(members) == 1
        assert members[0]["role"] == "owner"
        assert members[0]["is_owner"] is True

    def test_project_response_includes_role(self, client, owner, project):
        data = client.get(f"/projects/{project}", headers=owner).json()
        assert data["role"] == "owner"
        assert data["member_count"] == 1

    def test_invite_by_username_and_email(self, client, owner, project):
        register(client, "alice")
        register(client, "bob")
        invite(client, owner, project, "alice", "viewer")
        invite(client, owner, project, "bob@example.com", "editor")

        members = client.get(f"/projects/{project}/members", headers=owner).json()
        assert {m["username"]: m["role"] for m in members} == {
            "testuser": "owner",
            "alice": "viewer",
            "bob": "editor",
        }

    def test_invite_unknown_user(self, client, owner, project):
        resp = client.post(
            f"/projects/{project}/members",
            json={"username": "nobody", "role": "viewer"},
            headers=owner,
        )
        assert resp.status_code == 404

    def test_duplicate_invite_rejected(self, client, owner, project):
        register(client, "alice")
        invite(client, owner, project, "alice")
        resp = client.post(
            f"/projects/{project}/members",
            json={"username": "alice", "role": "viewer"},
            headers=owner,
        )
        assert resp.status_code == 400

    def test_editor_cannot_invite(self, client, owner, project):
        register(client, "bob")
        alice_headers = register(client, "alice")
        invite(client, owner, project, "alice", "editor")
        resp = client.post(
            f"/projects/{project}/members",
            json={"username": "bob", "role": "viewer"},
            headers=alice_headers,
        )
        assert resp.status_code == 403

    def test_only_owner_can_grant_admin(self, client, owner, project):
        alice = register(client, "alice")
        bob = register(client, "bob")
        register(client, "carol")
        invite(client, owner, project, "alice", "admin")
        invite(client, owner, project, "carol", "editor")

        # 管理员不能直接授予管理员
        resp = client.post(
            f"/projects/{project}/members",
            json={"username": "bob", "role": "admin"},
            headers=alice,
        )
        assert resp.status_code == 403

        # 所有者可以
        resp = client.post(
            f"/projects/{project}/members",
            json={"username": "bob", "role": "admin"},
            headers=owner,
        )
        assert resp.status_code == 201

    def test_shared_projects_visible_to_member(self, client, owner, project):
        alice = register(client, "alice")
        invite(client, owner, project, "alice", "viewer")

        shared = client.get("/projects/shared", headers=alice).json()
        assert len(shared) == 1
        assert shared[0]["id"] == project
        assert shared[0]["role"] == "viewer"
        # 工作区所有者自己看不到「共享给我的项目」
        assert client.get("/projects/shared", headers=owner).json() == []

    def test_non_member_gets_404(self, client, owner, project):
        bob = register(client, "bob")
        assert client.get(f"/projects/{project}", headers=bob).status_code == 404
        assert (
            client.get(f"/projects/{project}/members", headers=bob).status_code == 404
        )
        assert client.get(f"/groups/?project_id={project}", headers=bob).status_code == 404


class TestViewerPermission:
    @pytest.fixture
    def viewer(self, client, owner, project):
        headers = register(client, "viewer1")
        invite(client, owner, project, "viewer1", "viewer")
        return headers

    def test_can_read_board(self, client, owner, project, viewer):
        todo = add_todo(client, owner, project, "已有任务")
        assert client.get(f"/groups/?project_id={project}", headers=viewer).status_code == 200
        todos = client.get(f"/todos/?project_id={project}", headers=viewer).json()
        assert [t["id"] for t in todos] == [todo["id"]]
        assert client.get(f"/todos/{todo['id']}", headers=viewer).status_code == 200

    def test_cannot_create_todo_or_group(self, client, project, viewer):
        assert (
            client.post(
                "/todos/", json={"title": "x", "project_id": project}, headers=viewer
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/groups/", json={"name": "x", "project_id": project}, headers=viewer
            ).status_code
            == 403
        )

    def test_cannot_toggle_or_delete(self, client, owner, project, viewer):
        todo = add_todo(client, owner, project)
        assert (
            client.patch(
                f"/todos/{todo['id']}", json={"completed": True}, headers=viewer
            ).status_code
            == 403
        )
        assert client.delete(f"/todos/{todo['id']}", headers=viewer).status_code == 403

    def test_cannot_reorder(self, client, owner, project, viewer):
        todo = add_todo(client, owner, project)
        resp = client.post(
            "/todos/reorder",
            json={"project_id": project, "group_id": None, "ordered_ids": [todo["id"]]},
            headers=viewer,
        )
        assert resp.status_code == 403


class TestEditorPermission:
    @pytest.fixture
    def editor(self, client, owner, project):
        headers = register(client, "editor1")
        invite(client, owner, project, "editor1", "editor")
        return headers

    def test_can_create_edit_and_move(self, client, project, editor, owner):
        group = add_group(client, editor, project, "编辑组")
        todo = add_todo(client, editor, project, "编辑的任务")
        assert todo["owner_id"] != me(client, owner)["id"]

        resp = client.patch(
            f"/todos/{todo['id']}",
            json={"title": "改过的标题", "group_id": group["id"]},
            headers=editor,
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == "改过的标题"

    def test_can_delete_own_todo(self, client, project, editor):
        todo = add_todo(client, editor, project, "我建的")
        assert client.delete(f"/todos/{todo['id']}", headers=editor).status_code == 204

    def test_cannot_delete_others_todo(self, client, owner, project, editor):
        todo = add_todo(client, owner, project, "别人建的")
        assert client.delete(f"/todos/{todo['id']}", headers=editor).status_code == 403

    def test_cannot_delete_group_or_edit_project(self, client, owner, project, editor):
        group = add_group(client, owner, project, "业主分组")
        assert client.delete(f"/groups/{group['id']}", headers=editor).status_code == 403
        assert (
            client.patch(f"/projects/{project}", json={"name": "改名"}, headers=editor).status_code
            == 403
        )


class TestAdminPermission:
    @pytest.fixture
    def admin(self, client, owner, project):
        headers = register(client, "admin1")
        invite(client, owner, project, "admin1", "admin")
        return headers

    def test_can_delete_any_todo_and_group(self, client, owner, project, admin):
        group = add_group(client, owner, project, "待删分组")
        todo = add_todo(client, owner, project, "待删待办")
        assert client.delete(f"/todos/{todo['id']}", headers=admin).status_code == 204

        other = add_todo(client, owner, project, "组内待办")
        client.patch(f"/todos/{other['id']}", json={"group_id": group["id"]}, headers=admin)
        assert client.delete(f"/groups/{group['id']}", headers=admin).status_code == 204
        # 分组删除后待办仍在，只是回到未分组
        resp = client.get(f"/todos/{other['id']}", headers=admin)
        assert resp.status_code == 200
        assert resp.json()["group_id"] is None

    def test_can_edit_project_but_not_delete(self, client, project, admin):
        resp = client.patch(
            f"/projects/{project}", json={"name": "管理员改的名字"}, headers=admin
        )
        assert resp.status_code == 200
        assert client.delete(f"/projects/{project}", headers=admin).status_code == 403

    def test_cannot_touch_other_admin_or_owner(self, client, owner, project, admin):
        admin2 = register(client, "admin2")
        invite(client, owner, project, "admin2", "admin")

        admin2_id = me(client, admin2)["id"]
        owner_id = me(client, owner)["id"]

        assert (
            client.patch(
                f"/projects/{project}/members/{admin2_id}",
                json={"role": "viewer"},
                headers=admin,
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/projects/{project}/members/{admin2_id}", headers=admin
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/projects/{project}/members/{owner_id}", headers=admin
            ).status_code
            == 400
        )

    def test_owner_can_remove_admin(self, client, owner, project, admin):
        admin_id = me(client, admin)["id"]
        assert (
            client.delete(f"/projects/{project}/members/{admin_id}", headers=owner).status_code
            == 204
        )
        assert client.get(f"/projects/{project}", headers=admin).status_code == 404


class TestOwnershipTransfer:
    def test_transfer_downgrades_old_owner(self, client, owner, project):
        heir = register(client, "heir")
        invite(client, owner, project, "heir", "editor")
        heir_id = me(client, heir)["id"]

        resp = client.post(
            f"/projects/{project}/transfer", json={"user_id": heir_id}, headers=owner
        )
        assert resp.status_code == 200
        roles = {m["user_id"]: m["role"] for m in resp.json()}
        assert roles[heir_id] == "owner"
        assert roles[me(client, owner)["id"]] == "admin"

        # 新所有者可以删除项目，原所有者不行
        assert client.delete(f"/projects/{project}", headers=owner).status_code == 403
        assert client.delete(f"/projects/{project}", headers=heir).status_code == 204

    def test_owner_must_transfer_before_leaving(self, client, owner, project):
        owner_id = me(client, owner)["id"]
        assert (
            client.delete(f"/projects/{project}/members/{owner_id}", headers=owner).status_code
            == 400
        )

    def test_member_can_leave(self, client, owner, project):
        quitter = register(client, "quitter")
        invite(client, owner, project, "quitter", "viewer")
        quitter_id = me(client, quitter)["id"]
        assert (
            client.delete(
                f"/projects/{project}/members/{quitter_id}", headers=quitter
            ).status_code
            == 204
        )
        assert client.get(f"/projects/{project}", headers=quitter).status_code == 404


class TestCreateProjectWithMembers:
    """新建项目时一步把参与人员加进来（首页弹窗用）"""

    def _workspace_id(self, client, headers) -> int:
        return client.get("/workspaces/", headers=headers).json()[0]["id"]

    def test_create_project_with_members(self, client, owner):
        register(client, "carol")
        register(client, "dave")
        wid = self._workspace_id(client, owner)
        resp = client.post(
            "/projects/",
            json={
                "name": "带成员的看板",
                "workspace_id": wid,
                "members": [
                    {"username": "carol", "role": "viewer"},
                    {"username": "dave@example.com", "role": "admin"},
                ],
            },
            headers=owner,
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["member_count"] == 3
        assert data["role"] == "owner"

        members = client.get(f"/projects/{data['id']}/members", headers=owner).json()
        assert {m["username"]: m["role"] for m in members} == {
            "testuser": "owner",
            "carol": "viewer",
            "dave": "admin",
        }

    def test_create_project_with_unknown_member_creates_nothing(self, client, owner):
        wid = self._workspace_id(client, owner)
        before = len(client.get(f"/projects/?workspace_id={wid}", headers=owner).json())
        resp = client.post(
            "/projects/",
            json={
                "name": "不该建出来",
                "workspace_id": wid,
                "members": [{"username": "nobody", "role": "editor"}],
            },
            headers=owner,
        )
        assert resp.status_code == 404
        assert "nobody" in resp.json()["detail"]
        after = len(client.get(f"/projects/?workspace_id={wid}", headers=owner).json())
        assert after == before

    def test_create_project_with_self_or_duplicate_member(self, client, owner):
        register(client, "erin")
        wid = self._workspace_id(client, owner)
        resp = client.post(
            "/projects/",
            json={
                "name": "重复邀请",
                "workspace_id": wid,
                "members": [
                    {"username": "erin", "role": "editor"},
                    {"username": "erin@example.com", "role": "viewer"},
                ],
            },
            headers=owner,
        )
        assert resp.status_code == 400

        resp = client.post(
            "/projects/",
            json={
                "name": "邀请自己",
                "workspace_id": wid,
                "members": [{"username": "testuser", "role": "editor"}],
            },
            headers=owner,
        )
        assert resp.status_code == 400
