"""
Todo API 测试
教程要点: 测试 CRUD 操作、权限隔离、参数校验
"""

import base64
from pathlib import Path

# 1x1 红色 PNG，用于上传测试
_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class TestWorkspaceCRUD:
    def test_create_workspace(self, client, auth_headers):
        resp = client.post("/workspaces/", json={"name": "我的工作区"}, headers=auth_headers)
        assert resp.status_code == 201
        assert resp.json()["name"] == "我的工作区"
        assert resp.json()["sort_order"] == 1

    def test_list_workspaces(self, client, auth_headers):
        client.post("/workspaces/", json={"name": "A"}, headers=auth_headers)
        client.post("/workspaces/", json={"name": "B"}, headers=auth_headers)
        resp = client.get("/workspaces/", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_update_workspace(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "旧名"}, headers=auth_headers).json()["id"]
        resp = client.patch(f"/workspaces/{wid}", json={"name": "新名"}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["name"] == "新名"

    def test_delete_workspace(self, client, auth_headers):
        # 首次拉取列表会补出默认工作区，普通工作区可以删，删完只剩默认工作区
        default_ws = client.get("/workspaces/", headers=auth_headers).json()[0]
        wid = client.post("/workspaces/", json={"name": "A"}, headers=auth_headers).json()["id"]
        resp = client.delete(f"/workspaces/{wid}", headers=auth_headers)
        assert resp.status_code == 204
        remaining = client.get("/workspaces/", headers=auth_headers).json()
        assert [w["id"] for w in remaining] == [default_ws["id"]]

    def test_workspace_not_found(self, client, auth_headers):
        resp = client.patch("/workspaces/9999", json={"name": "x"}, headers=auth_headers)
        assert resp.status_code == 404

    def test_workspace_isolated_between_users(self, client, auth_headers):
        client.post("/workspaces/", json={"name": "我的工作区"}, headers=auth_headers)
        client.post("/auth/register", json={
            "username": "other", "email": "other@example.com", "password": "password123",
        })
        other_token = client.post("/auth/login", data={
            "username": "other", "password": "password123",
        }).json()["access_token"]
        other_headers = {"Authorization": f"Bearer {other_token}"}
        resp = client.get("/workspaces/", headers=other_headers)
        assert resp.status_code == 200
        # 新用户只会看到自己的默认工作区，看不到别人的
        assert [w["name"] for w in resp.json()] == ["默认工作区"]
        assert resp.json()[0]["is_default"] is True


class TestProjectCRUD:
    def test_create_project(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        resp = client.post("/projects/", json={"name": "P", "workspace_id": wid}, headers=auth_headers)
        assert resp.status_code == 201
        assert resp.json()["workspace_id"] == wid
        assert resp.json()["sort_order"] == 1

    def test_list_projects(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        client.post("/projects/", json={"name": "P1", "workspace_id": wid}, headers=auth_headers)
        client.post("/projects/", json={"name": "P2", "workspace_id": wid}, headers=auth_headers)
        resp = client.get(f"/projects/?workspace_id={wid}", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_create_project_invalid_workspace(self, client, auth_headers):
        resp = client.post("/projects/", json={"name": "P", "workspace_id": 9999}, headers=auth_headers)
        assert resp.status_code == 404

    def test_create_project_with_description_and_cover(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        resp = client.post(
            "/projects/",
            json={
                "name": "P",
                "workspace_id": wid,
                "description": "一个测试项目",
                "cover": "/uploads/sample.png",
            },
            headers=auth_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["description"] == "一个测试项目"
        assert data["cover"] == "/uploads/sample.png"
        got = client.get(f"/projects/{data['id']}", headers=auth_headers).json()
        assert got["description"] == "一个测试项目"
        assert got["cover"] == "/uploads/sample.png"

    def test_delete_project_cascades_groups_and_todos(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        pid = client.post("/projects/", json={"name": "P", "workspace_id": wid}, headers=auth_headers).json()["id"]
        gid = client.post("/groups/", json={"name": "G", "project_id": pid}, headers=auth_headers).json()["id"]
        client.post("/todos/", json={"title": "t", "group_id": gid, "project_id": pid}, headers=auth_headers)

        resp = client.delete(f"/projects/{pid}", headers=auth_headers)
        assert resp.status_code == 204
        assert client.get(f"/todos/?project_id={pid}", headers=auth_headers).status_code == 404


class TestProjectReorder:
    def test_reorder_projects(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        ids = []
        for name in ["A", "B", "C"]:
            ids.append(
                client.post("/projects/", json={"name": name, "workspace_id": wid}, headers=auth_headers).json()["id"]
            )
        new_order = [ids[2], ids[0], ids[1]]
        resp = client.post("/projects/reorder", json={"ordered_ids": new_order}, headers=auth_headers)
        assert resp.status_code == 200
        assert [p["id"] for p in resp.json()] == new_order

    def test_move_project_to_another_workspace(self, client, auth_headers):
        """跨工作区拖拽：带上目标 workspace_id，换归属并按列表顺序排列"""
        ws_a = client.post("/workspaces/", json={"name": "A"}, headers=auth_headers).json()["id"]
        ws_b = client.post("/workspaces/", json={"name": "B"}, headers=auth_headers).json()["id"]
        a1 = client.post("/projects/", json={"name": "A1", "workspace_id": ws_a}, headers=auth_headers).json()
        a2 = client.post("/projects/", json={"name": "A2", "workspace_id": ws_a}, headers=auth_headers).json()
        b1 = client.post("/projects/", json={"name": "B1", "workspace_id": ws_b}, headers=auth_headers).json()

        resp = client.post(
            "/projects/reorder",
            json={"ordered_ids": [b1["id"], a2["id"]], "workspace_id": ws_b},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert [(p["name"], p["workspace_id"]) for p in resp.json()] == [("B1", ws_b), ("A2", ws_b)]

        # 源工作区只剩没被拖走的项目，被拖走的项目归属已变
        left = client.get(f"/projects/?workspace_id={ws_a}", headers=auth_headers).json()
        assert [p["id"] for p in left] == [a1["id"]]
        moved = client.get(f"/projects/{a2['id']}", headers=auth_headers).json()
        assert moved["workspace_id"] == ws_b

        # 拖到别人（不存在）的工作区要被拒绝
        resp = client.post(
            "/projects/reorder",
            json={"ordered_ids": [a1["id"]], "workspace_id": 9999},
            headers=auth_headers,
        )
        assert resp.status_code == 404

    def test_move_project_to_other_users_workspace_forbidden(self, client, auth_headers):
        wid = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        pid = client.post("/projects/", json={"name": "P", "workspace_id": wid}, headers=auth_headers).json()["id"]
        client.post("/auth/register", json={
            "username": "other2", "email": "other2@example.com", "password": "password123",
        })
        other_token = client.post("/auth/login", data={
            "username": "other2", "password": "password123",
        }).json()["access_token"]
        other_headers = {"Authorization": f"Bearer {other_token}"}
        other_ws = client.post("/workspaces/", json={"name": "别人的"}, headers=other_headers).json()["id"]

        resp = client.post(
            "/projects/reorder",
            json={"ordered_ids": [pid], "workspace_id": other_ws},
            headers=auth_headers,
        )
        assert resp.status_code == 404


class TestUpload:
    def test_upload_requires_auth(self, client):
        resp = client.post("/uploads/", files={"file": ("a.png", _PNG_BYTES, "image/png")})
        assert resp.status_code == 401

    def test_upload_image_success(self, client, auth_headers):
        from app.routers.uploads import UPLOAD_DIR
        resp = client.post(
            "/uploads/",
            files={"file": ("cover.png", _PNG_BYTES, "image/png")},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["url"].startswith("/uploads/")
        saved = UPLOAD_DIR / data["filename"]
        assert saved.exists()
        saved.unlink(missing_ok=True)  # 清理测试产物

    def test_upload_rejects_non_image(self, client, auth_headers):
        resp = client.post(
            "/uploads/",
            files={"file": ("a.txt", b"not an image", "text/plain")},
            headers=auth_headers,
        )
        assert resp.status_code == 400


class TestTodoCRUD:
    def test_create_todo(self, client, auth_headers, default_project_id):
        resp = client.post(
            "/todos/",
            json={"title": "学习 FastAPI", "priority": 3, "project_id": default_project_id},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "学习 FastAPI"
        assert data["priority"] == 3
        assert data["completed"] is False
        assert data["group_id"] is None
        assert data["project_id"] == default_project_id

    def test_list_todos(self, client, auth_headers, default_project_id):
        client.post("/todos/", json={"title": "任务1", "project_id": default_project_id}, headers=auth_headers)
        client.post("/todos/", json={"title": "任务2", "project_id": default_project_id}, headers=auth_headers)
        resp = client.get(f"/todos/?project_id={default_project_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_get_todo(self, client, auth_headers, default_project_id):
        create_resp = client.post(
            "/todos/", json={"title": "测试", "project_id": default_project_id}, headers=auth_headers
        )
        todo_id = create_resp.json()["id"]
        resp = client.get(f"/todos/{todo_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "测试"

    def test_update_todo(self, client, auth_headers, default_project_id):
        create_resp = client.post(
            "/todos/", json={"title": "原标题", "project_id": default_project_id}, headers=auth_headers
        )
        todo_id = create_resp.json()["id"]
        resp = client.patch(f"/todos/{todo_id}", json={"title": "新标题", "completed": True}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "新标题"
        assert resp.json()["completed"] is True

    def test_delete_todo(self, client, auth_headers, default_project_id):
        create_resp = client.post(
            "/todos/", json={"title": "要删除的", "project_id": default_project_id}, headers=auth_headers
        )
        todo_id = create_resp.json()["id"]
        resp = client.delete(f"/todos/{todo_id}", headers=auth_headers)
        assert resp.status_code == 204
        resp = client.get(f"/todos/{todo_id}", headers=auth_headers)
        assert resp.status_code == 404

    def test_filter_by_completed(self, client, auth_headers, default_project_id):
        client.post("/todos/", json={"title": "未完成", "project_id": default_project_id}, headers=auth_headers)
        create_resp = client.post(
            "/todos/", json={"title": "已完成", "project_id": default_project_id}, headers=auth_headers
        )
        todo_id = create_resp.json()["id"]
        client.patch(f"/todos/{todo_id}", json={"completed": True}, headers=auth_headers)
        resp = client.get(f"/todos/?project_id={default_project_id}&completed=true", headers=auth_headers)
        assert len(resp.json()) == 1
        assert resp.json()[0]["completed"] is True

    def test_todo_not_found(self, client, auth_headers):
        resp = client.get("/todos/9999", headers=auth_headers)
        assert resp.status_code == 404

    def test_create_todo_with_group(self, client, auth_headers, default_project_id):
        gid = client.post(
            "/groups/", json={"name": "工作", "project_id": default_project_id}, headers=auth_headers
        ).json()["id"]
        resp = client.post(
            "/todos/", json={"title": "写周报", "group_id": gid, "project_id": default_project_id}, headers=auth_headers
        )
        assert resp.status_code == 201
        assert resp.json()["group_id"] == gid

    def test_create_todo_with_invalid_group(self, client, auth_headers, default_project_id):
        resp = client.post(
            "/todos/", json={"title": "x", "group_id": 9999, "project_id": default_project_id}, headers=auth_headers
        )
        assert resp.status_code == 400

    def test_create_todo_with_other_project_group(self, client, auth_headers):
        """跨项目引用分组应被拒绝"""
        ws = client.post("/workspaces/", json={"name": "W"}, headers=auth_headers).json()["id"]
        p1 = client.post("/projects/", json={"name": "P1", "workspace_id": ws}, headers=auth_headers).json()["id"]
        p2 = client.post("/projects/", json={"name": "P2", "workspace_id": ws}, headers=auth_headers).json()["id"]
        gid = client.post("/groups/", json={"name": "G", "project_id": p1}, headers=auth_headers).json()["id"]
        resp = client.post(
            "/todos/", json={"title": "x", "group_id": gid, "project_id": p2}, headers=auth_headers
        )
        assert resp.status_code == 400


class TestTodoReorder:
    def _create_todos(self, client, auth_headers, project_id, titles):
        ids = []
        for title in titles:
            resp = client.post(
                "/todos/", json={"title": title, "project_id": project_id}, headers=auth_headers
            )
            ids.append(resp.json()["id"])
        return ids

    def test_reorder_changes_and_persists_order(self, client, auth_headers, default_project_id):
        ids = self._create_todos(client, auth_headers, default_project_id, ["一", "二", "三"])
        new_order = [ids[2], ids[0], ids[1]]
        resp = client.post(
            "/todos/reorder",
            json={"project_id": default_project_id, "group_id": None, "ordered_ids": new_order},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert [t["id"] for t in resp.json()] == new_order
        listed = client.get(f"/todos/?project_id={default_project_id}", headers=auth_headers).json()
        assert [t["id"] for t in listed] == new_order

    def test_reorder_duplicate_ids_rejected(self, client, auth_headers, default_project_id):
        ids = self._create_todos(client, auth_headers, default_project_id, ["a", "b"])
        resp = client.post(
            "/todos/reorder",
            json={"project_id": default_project_id, "group_id": None, "ordered_ids": [ids[0], ids[0]]},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_reorder_foreign_id_rejected(self, client, auth_headers, default_project_id):
        ids = self._create_todos(client, auth_headers, default_project_id, ["a"])
        resp = client.post(
            "/todos/reorder",
            json={"project_id": default_project_id, "group_id": None, "ordered_ids": [ids[0], 99999]},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_reorder_unauthorized(self, client, default_project_id):
        resp = client.post(
            "/todos/reorder",
            json={"project_id": default_project_id, "group_id": None, "ordered_ids": [1]},
        )
        assert resp.status_code == 401

    def test_new_todo_appended_at_end(self, client, auth_headers, default_project_id):
        ids = self._create_todos(client, auth_headers, default_project_id, ["一", "二"])
        resp = client.post("/todos/", json={"title": "三", "project_id": default_project_id}, headers=auth_headers)
        new_id = resp.json()["id"]
        listed = client.get(f"/todos/?project_id={default_project_id}", headers=auth_headers).json()
        assert [t["id"] for t in listed] == [*ids, new_id]


class TestTodoGroupReorder:
    def test_reorder_within_group(self, client, auth_headers, default_project_id):
        gid = client.post(
            "/groups/", json={"name": "工作", "project_id": default_project_id}, headers=auth_headers
        ).json()["id"]
        ids = []
        for title in ["一", "二", "三"]:
            ids.append(
                client.post(
                    "/todos/",
                    json={"title": title, "group_id": gid, "project_id": default_project_id},
                    headers=auth_headers,
                ).json()["id"]
            )
        new_order = [ids[2], ids[0], ids[1]]
        resp = client.post(
            "/todos/reorder",
            json={"project_id": default_project_id, "group_id": gid, "ordered_ids": new_order},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert [t["id"] for t in resp.json()] == new_order

    def test_reorder_wrong_group_rejected(self, client, auth_headers, default_project_id):
        gid = client.post(
            "/groups/", json={"name": "工作", "project_id": default_project_id}, headers=auth_headers
        ).json()["id"]
        tid = client.post(
            "/todos/",
            json={"title": "x", "group_id": gid, "project_id": default_project_id},
            headers=auth_headers,
        ).json()["id"]
        resp = client.post(
            "/todos/reorder",
            json={"project_id": default_project_id, "group_id": None, "ordered_ids": [tid]},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_move_todo_to_another_group_via_update(self, client, auth_headers, default_project_id):
        gid_a = client.post("/groups/", json={"name": "A", "project_id": default_project_id}, headers=auth_headers).json()["id"]
        gid_b = client.post("/groups/", json={"name": "B", "project_id": default_project_id}, headers=auth_headers).json()["id"]
        tid = client.post(
            "/todos/", json={"title": "x", "group_id": gid_a, "project_id": default_project_id}, headers=auth_headers
        ).json()["id"]
        resp = client.patch(f"/todos/{tid}", json={"group_id": gid_b}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["group_id"] == gid_b


class TestGroupCRUD:
    def test_create_group(self, client, auth_headers, default_project_id):
        resp = client.post(
            "/groups/", json={"name": "工作", "project_id": default_project_id}, headers=auth_headers
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "工作"
        assert data["sort_order"] == 1
        assert data["project_id"] == default_project_id

    def test_list_groups(self, client, auth_headers, default_project_id):
        client.post("/groups/", json={"name": "工作", "project_id": default_project_id}, headers=auth_headers)
        client.post("/groups/", json={"name": "生活", "project_id": default_project_id}, headers=auth_headers)
        resp = client.get(f"/groups/?project_id={default_project_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_update_group(self, client, auth_headers, default_project_id):
        gid = client.post(
            "/groups/", json={"name": "旧名", "project_id": default_project_id}, headers=auth_headers
        ).json()["id"]
        resp = client.patch(f"/groups/{gid}", json={"name": "新名"}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["name"] == "新名"

    def test_delete_group_moves_todos_to_ungrouped(self, client, auth_headers, default_project_id):
        gid = client.post(
            "/groups/", json={"name": "工作", "project_id": default_project_id}, headers=auth_headers
        ).json()["id"]
        client.post(
            "/todos/", json={"title": "任务", "group_id": gid, "project_id": default_project_id}, headers=auth_headers
        )
        assert client.get(f"/todos/?project_id={default_project_id}", headers=auth_headers).json()[0]["group_id"] == gid

        resp = client.delete(f"/groups/{gid}", headers=auth_headers)
        assert resp.status_code == 204

        todos = client.get(f"/todos/?project_id={default_project_id}", headers=auth_headers).json()
        assert len(todos) == 1
        assert todos[0]["group_id"] is None

    def test_group_not_found(self, client, auth_headers):
        resp = client.patch("/groups/9999", json={"name": "x"}, headers=auth_headers)
        assert resp.status_code == 404

    def test_groups_isolated_between_users(self, client, auth_headers, default_project_id):
        client.post(
            "/groups/", json={"name": "我的分组", "project_id": default_project_id}, headers=auth_headers
        )
        # 另一个用户在自己的项目下看不到
        client.post("/auth/register", json={
            "username": "other", "email": "other@example.com", "password": "password123",
        })
        other_token = client.post("/auth/login", data={
            "username": "other", "password": "password123",
        }).json()["access_token"]
        other_headers = {"Authorization": f"Bearer {other_token}"}
        other_ws = client.post("/workspaces/", json={"name": "OW"}, headers=other_headers).json()["id"]
        other_pid = client.post(
            "/projects/", json={"name": "OP", "workspace_id": other_ws}, headers=other_headers
        ).json()["id"]
        resp = client.get(f"/groups/?project_id={other_pid}", headers=other_headers)
        assert resp.status_code == 200
        assert resp.json() == []


class TestGroupReorder:
    def _create_groups(self, client, auth_headers, project_id, names):
        ids = []
        for name in names:
            ids.append(
                client.post(
                    "/groups/", json={"name": name, "project_id": project_id}, headers=auth_headers
                ).json()["id"]
            )
        return ids

    def test_reorder_groups(self, client, auth_headers, default_project_id):
        ids = self._create_groups(client, auth_headers, default_project_id, ["A", "B", "C"])
        new_order = [ids[2], ids[0], ids[1]]
        resp = client.post(
            "/groups/reorder",
            json={"project_id": default_project_id, "ordered_ids": new_order},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert [g["id"] for g in resp.json()] == new_order

    def test_reorder_groups_unauthorized(self, client, default_project_id):
        resp = client.post(
            "/groups/reorder",
            json={"project_id": default_project_id, "ordered_ids": [1]},
        )
        assert resp.status_code == 401


class TestAuth:
    def test_register(self, client):
        resp = client.post("/auth/register", json={
            "username": "newuser",
            "email": "new@example.com",
            "password": "password123",
        })
        assert resp.status_code == 201
        assert resp.json()["username"] == "newuser"
        assert "hashed_password" not in resp.json()

    def test_duplicate_username(self, client):
        user = {"username": "dup", "email": "a@example.com", "password": "password123"}
        client.post("/auth/register", json=user)
        user["email"] = "b@example.com"
        resp = client.post("/auth/register", json=user)
        assert resp.status_code == 400

    def test_login(self, client):
        client.post("/auth/register", json={
            "username": "loginuser",
            "email": "login@example.com",
            "password": "password123",
        })
        resp = client.post("/auth/login", data={
            "username": "loginuser",
            "password": "password123",
        })
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_unauthorized_access(self, client):
        resp = client.get("/todos/")
        assert resp.status_code == 401
