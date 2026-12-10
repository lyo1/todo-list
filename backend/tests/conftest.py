"""
测试配置 - 使用内存数据库隔离测试
教程要点:
  - 用 SQLite 内存数据库避免污染开发数据
  - 通过 dependency_overrides 替换数据库依赖
  - fixture 管理测试数据的创建和清理
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client):
    """注册并登录，返回认证请求头"""
    client.post("/auth/register", json={
        "username": "testuser",
        "email": "test@example.com",
        "password": "password123",
    })
    resp = client.post("/auth/login", data={
        "username": "testuser",
        "password": "password123",
    })
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def default_project_id(client, auth_headers):
    """为测试用户建一个默认工作区 + 项目，返回 project_id"""
    ws = client.post(
        "/workspaces/", json={"name": "测试工作区"}, headers=auth_headers
    ).json()
    proj = client.post(
        "/projects/",
        json={"name": "测试项目", "workspace_id": ws["id"]},
        headers=auth_headers,
    ).json()
    return proj["id"]
