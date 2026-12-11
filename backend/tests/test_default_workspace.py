"""
默认工作区测试

覆盖:
  - 首次打开首页自动创建默认工作区
  - 默认工作区不可删除
  - 删除其他工作区时，其下项目自动迁移到默认工作区
  - 默认工作区可以参与拖拽排序
"""


def _workspaces(client, headers):
    return client.get("/workspaces/", headers=headers).json()


def _create_project(client, headers, name, workspace_id):
    resp = client.post(
        "/projects/",
        json={"name": name, "workspace_id": workspace_id},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.json()


def test_default_workspace_auto_created(client, auth_headers):
    """没有工作区时，首页拉取列表会自动补一个默认工作区"""
    data = _workspaces(client, auth_headers)
    assert len(data) == 1
    assert data[0]["is_default"] is True
    assert data[0]["name"] == "默认工作区"

    # 再次请求不会重复创建
    assert len(_workspaces(client, auth_headers)) == 1


def test_new_workspace_is_not_default(client, auth_headers):
    _workspaces(client, auth_headers)
    resp = client.post("/workspaces/", json={"name": "工作"}, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.json()["is_default"] is False


def test_default_workspace_cannot_be_deleted(client, auth_headers):
    default_ws = _workspaces(client, auth_headers)[0]
    _create_project(client, auth_headers, "留在默认工作区", default_ws["id"])

    resp = client.delete(f"/workspaces/{default_ws['id']}", headers=auth_headers)
    assert resp.status_code == 400
    assert resp.json()["detail"] == "默认工作区不可删除"

    remaining = _workspaces(client, auth_headers)
    assert [w["id"] for w in remaining] == [default_ws["id"]]
    projects = client.get(
        "/projects/", params={"workspace_id": default_ws["id"]}, headers=auth_headers
    ).json()
    assert [p["name"] for p in projects] == ["留在默认工作区"]


def test_delete_workspace_moves_projects_to_default(client, auth_headers):
    default_ws = _workspaces(client, auth_headers)[0]
    _create_project(client, auth_headers, "默认里的项目", default_ws["id"])

    temp_ws = client.post("/workspaces/", json={"name": "临时工作区"}, headers=auth_headers).json()
    project_a = _create_project(client, auth_headers, "项目A", temp_ws["id"])
    project_b = _create_project(client, auth_headers, "项目B", temp_ws["id"])

    resp = client.delete(f"/workspaces/{temp_ws['id']}", headers=auth_headers)
    assert resp.status_code == 204

    # 工作区没了，项目都还在，并且按原顺序追加到默认工作区末尾
    assert [w["id"] for w in _workspaces(client, auth_headers)] == [default_ws["id"]]
    moved = client.get(
        "/projects/", params={"workspace_id": default_ws["id"]}, headers=auth_headers
    ).json()
    assert [p["name"] for p in moved] == ["默认里的项目", "项目A", "项目B"]
    assert all(p["workspace_id"] == default_ws["id"] for p in moved)
    assert [p["id"] for p in moved][1:] == [project_a["id"], project_b["id"]]

    # 项目详情、分组、待办都还能正常访问
    assert client.get(f"/projects/{project_a['id']}", headers=auth_headers).status_code == 200
    assert client.get(
        "/groups/", params={"project_id": project_a["id"]}, headers=auth_headers
    ).status_code == 200


def test_default_workspace_can_be_reordered(client, auth_headers):
    default_ws = _workspaces(client, auth_headers)[0]
    other_ws = client.post("/workspaces/", json={"name": "工作"}, headers=auth_headers).json()

    resp = client.post(
        "/workspaces/reorder",
        json={"ordered_ids": [other_ws["id"], default_ws["id"]]},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    ordered = resp.json()
    assert [w["id"] for w in ordered] == [other_ws["id"], default_ws["id"]]
    assert ordered[1]["is_default"] is True
    # 位置变了，默认标记不变
    assert [w["name"] for w in _workspaces(client, auth_headers)] == ["工作", "默认工作区"]


def test_default_workspace_cannot_be_renamed(client, auth_headers):
    default_ws = client.get("/workspaces/", headers=auth_headers).json()[0]
    resp = client.patch(
        f"/workspaces/{default_ws['id']}", json={"name": "想改名"}, headers=auth_headers
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "默认工作区不可重命名"

    # 名字没被改掉
    after = client.get("/workspaces/", headers=auth_headers).json()[0]
    assert after["name"] == default_ws["name"]

    # 普通工作区照旧可以改名
    other = client.post("/workspaces/", json={"name": "旧名"}, headers=auth_headers).json()
    assert (
        client.patch(
            f"/workspaces/{other['id']}", json={"name": "新名"}, headers=auth_headers
        ).json()["name"]
        == "新名"
    )
