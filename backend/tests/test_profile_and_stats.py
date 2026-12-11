"""
用户资料（昵称/头像）与任务统计测试

覆盖：
  - 昵称必填的回退规则、老用户回填效果
  - 头像只接受本站 /uploads/ 路径
  - 成员接口与项目列表返回昵称、头像、头像预览
  - 任务统计走聚合，不受列表筛选与分页影响
"""

import pytest

PASSWORD = "password123"


def register(client, username: str, nickname: str | None = None) -> None:
    payload = {
        "username": username,
        "email": f"{username}@example.com",
        "password": PASSWORD,
    }
    if nickname is not None:
        payload["nickname"] = nickname
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text


def login(client, username: str) -> dict:
    token = client.post(
        "/auth/login", data={"username": username, "password": PASSWORD}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def headers_for(client, username: str, nickname: str | None = None) -> dict:
    register(client, username, nickname)
    return login(client, username)


def add_todo(client, headers, project_id: int, title: str, group_id=None, completed=False):
    resp = client.post(
        "/todos/",
        json={"title": title, "project_id": project_id, "group_id": group_id},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    todo = resp.json()
    if completed:
        resp = client.patch(f"/todos/{todo['id']}", json={"completed": True}, headers=headers)
        assert resp.status_code == 200, resp.text
    return todo


@pytest.fixture
def owner(client):
    return headers_for(client, "owner1", "项目负责人")


@pytest.fixture
def project(client, owner):
    """给 owner 单独建一个工作区 + 项目（不能沿用 conftest 里 testuser 的项目）"""
    ws = client.post(
        "/workspaces/", json={"name": "统计工作区"}, headers=owner
    ).json()
    proj = client.post(
        "/projects/",
        json={"name": "统计项目", "workspace_id": ws["id"]},
        headers=owner,
    ).json()
    return proj["id"]


class TestUserProfile:
    def test_nickname_defaults_to_username(self, client):
        headers = headers_for(client, "nonick")
        me = client.get("/auth/me", headers=headers).json()
        assert me["nickname"] == "nonick"
        assert me["avatar_url"] is None

    def test_register_with_nickname(self, client):
        headers = headers_for(client, "withnick", "小明")
        me = client.get("/auth/me", headers=headers).json()
        assert me["nickname"] == "小明"
        assert me["username"] == "withnick"

    def test_update_nickname_and_avatar(self, client, owner):
        resp = client.patch(
            "/auth/me",
            json={"nickname": "新昵称", "avatar_url": "/uploads/abc.jpg"},
            headers=owner,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["nickname"] == "新昵称"
        assert body["avatar_url"] == "/uploads/abc.jpg"

    def test_clear_avatar(self, client, owner):
        client.patch("/auth/me", json={"avatar_url": "/uploads/abc.jpg"}, headers=owner)
        resp = client.patch("/auth/me", json={"avatar_url": None}, headers=owner)
        assert resp.status_code == 200, resp.text
        assert resp.json()["avatar_url"] is None

    def test_partial_update_keeps_other_field(self, client, owner):
        client.patch(
            "/auth/me",
            json={"nickname": "只改昵称", "avatar_url": "/uploads/keep.jpg"},
            headers=owner,
        )
        resp = client.patch("/auth/me", json={"nickname": "再改一次"}, headers=owner)
        assert resp.json()["avatar_url"] == "/uploads/keep.jpg"

    @pytest.mark.parametrize(
        "bad_url",
        ["https://evil.example.com/a.jpg", "/uploads/../etc/passwd", "uploads/a.jpg"],
    )
    def test_reject_foreign_avatar_url(self, client, owner, bad_url):
        resp = client.patch("/auth/me", json={"avatar_url": bad_url}, headers=owner)
        assert resp.status_code == 400, resp.text

    def test_blank_nickname_rejected(self, client, owner):
        resp = client.patch("/auth/me", json={"nickname": "   "}, headers=owner)
        assert resp.status_code == 400, resp.text

    def test_member_list_exposes_profile(self, client, owner, project):
        member_headers = headers_for(client, "member1", "协作同学")
        client.post(
            f"/projects/{project}/members",
            json={"username": "member1", "role": "editor"},
            headers=owner,
        )
        members = client.get(f"/projects/{project}/members", headers=owner).json()
        target = next(m for m in members if m["username"] == "member1")
        assert target["nickname"] == "协作同学"
        assert target["avatar_url"] is None
        assert target["email"] == "member1@example.com"
        assert member_headers  # 保证成员账号可登录


class TestProjectAggregates:
    def test_project_stats_ignore_list_filters(self, client, owner, project):
        group = client.post(
            "/groups/", json={"name": "本周", "project_id": project}, headers=owner
        ).json()
        add_todo(client, owner, project, "分组-未完成1", group_id=group["id"])
        add_todo(client, owner, project, "分组-未完成2", group_id=group["id"])
        add_todo(client, owner, project, "分组-已完成", group_id=group["id"], completed=True)
        add_todo(client, owner, project, "未分组-未完成")
        add_todo(client, owner, project, "未分组-已完成", completed=True)

        stats = client.get(f"/projects/{project}/stats", headers=owner).json()
        assert stats["total"] == 5
        assert stats["pending"] == 3
        assert stats["completed"] == 2
        by_group = {item["group_id"]: item for item in stats["groups"]}
        assert by_group[group["id"]]["total"] == 3
        assert by_group[group["id"]]["pending"] == 2
        assert by_group[None]["total"] == 2
        assert by_group[None]["pending"] == 1

        # 列表筛选后统计口径不变
        client.get(
            "/todos/", params={"project_id": project, "completed": True}, headers=owner
        )
        stats_again = client.get(f"/projects/{project}/stats", headers=owner).json()
        assert stats_again == stats

    def test_stats_count_beyond_list_page(self, client, owner, project):
        for index in range(25):
            add_todo(client, owner, project, f"任务{index}")
        stats = client.get(f"/projects/{project}/stats", headers=owner).json()
        assert stats["total"] == 25
        assert stats["pending"] == 25

    def test_project_list_has_preview_and_counts(self, client, owner, project):
        client.patch(
            "/auth/me",
            json={"nickname": "负责人昵称", "avatar_url": "/uploads/owner.jpg"},
            headers=owner,
        )
        other = headers_for(client, "mate2", "搭档")
        client.post(
            f"/projects/{project}/members",
            json={"username": "mate2", "role": "viewer"},
            headers=owner,
        )
        add_todo(client, owner, project, "任务A")
        add_todo(client, owner, project, "任务B", completed=True)

        workspaces = client.get("/workspaces/", headers=owner).json()
        ws_id = workspaces[0]["id"]
        projects = client.get(
            "/projects/", params={"workspace_id": ws_id}, headers=owner
        ).json()
        target = next(p for p in projects if p["id"] == project)
        assert target["todo_total"] == 2
        assert target["todo_pending"] == 1
        assert target["member_count"] == 2
        names = [m["username"] for m in target["member_preview"]]
        assert names == ["owner1", "mate2"]  # owner 排在最前
        assert target["member_preview"][0]["nickname"] == "负责人昵称"
        assert "email" not in target["member_preview"][0]
        assert other  # 邀请的成员账号可正常使用

    def test_member_preview_capped(self, client, owner, project):
        # 预览最多带 8 位成员，保证前端「+N」能算出真实溢出数量
        for index in range(10):
            headers_for(client, f"guest{index}", f"访客{index}")
            client.post(
                f"/projects/{project}/members",
                json={"username": f"guest{index}", "role": "viewer"},
                headers=owner,
            )
        workspaces = client.get("/workspaces/", headers=owner).json()
        projects = client.get(
            "/projects/", params={"workspace_id": workspaces[0]["id"]}, headers=owner
        ).json()
        target = next(p for p in projects if p["id"] == project)
        assert len(target["member_preview"]) == 8
        assert target["member_count"] == 11
