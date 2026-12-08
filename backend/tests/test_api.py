"""
Todo API 测试
教程要点: 测试 CRUD 操作、权限隔离、参数校验
"""


class TestTodoCRUD:
    def test_create_todo(self, client, auth_headers):
        resp = client.post("/todos/", json={"title": "学习 FastAPI", "priority": 3}, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "学习 FastAPI"
        assert data["priority"] == 3
        assert data["completed"] is False

    def test_list_todos(self, client, auth_headers):
        client.post("/todos/", json={"title": "任务1"}, headers=auth_headers)
        client.post("/todos/", json={"title": "任务2"}, headers=auth_headers)
        resp = client.get("/todos/", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_get_todo(self, client, auth_headers):
        create_resp = client.post("/todos/", json={"title": "测试"}, headers=auth_headers)
        todo_id = create_resp.json()["id"]
        resp = client.get(f"/todos/{todo_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "测试"

    def test_update_todo(self, client, auth_headers):
        create_resp = client.post("/todos/", json={"title": "原标题"}, headers=auth_headers)
        todo_id = create_resp.json()["id"]
        resp = client.patch(f"/todos/{todo_id}", json={"title": "新标题", "completed": True}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "新标题"
        assert resp.json()["completed"] is True

    def test_delete_todo(self, client, auth_headers):
        create_resp = client.post("/todos/", json={"title": "要删除的"}, headers=auth_headers)
        todo_id = create_resp.json()["id"]
        resp = client.delete(f"/todos/{todo_id}", headers=auth_headers)
        assert resp.status_code == 204
        resp = client.get(f"/todos/{todo_id}", headers=auth_headers)
        assert resp.status_code == 404

    def test_filter_by_completed(self, client, auth_headers):
        client.post("/todos/", json={"title": "未完成"}, headers=auth_headers)
        create_resp = client.post("/todos/", json={"title": "已完成"}, headers=auth_headers)
        todo_id = create_resp.json()["id"]
        client.patch(f"/todos/{todo_id}", json={"completed": True}, headers=auth_headers)
        resp = client.get("/todos/?completed=true", headers=auth_headers)
        assert len(resp.json()) == 1
        assert resp.json()[0]["completed"] is True

    def test_todo_not_found(self, client, auth_headers):
        resp = client.get("/todos/9999", headers=auth_headers)
        assert resp.status_code == 404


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
