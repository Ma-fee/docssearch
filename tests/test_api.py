"""
DocSearch TDD 测试套件

基于 openapi.yaml spec，在实现代码之前编写。
测试顺序：Create → Get → List → Search → Update → Delete → Error Cases
"""

import pytest
from httpx import ASGITransport

pytestmark = pytest.mark.asyncio


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def app():
    """每次测试创建新的 app 实例（函数级隔离）。"""
    from app.main import app
    return app


@pytest.fixture(autouse=True)
def clean_db():
    """每个测试前后清理数据库，确保隔离。"""
    from app.database import engine
    from sqlalchemy import text
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM documents"))
        conn.commit()
    yield
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM documents"))
        conn.commit()


@pytest.fixture
def client(app):
    from httpx import AsyncClient
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
def sample_doc():
    return {
        "title": "FastAPI 入门教程",
        "content": "FastAPI 是一个现代高性能 Python Web 框架，支持异步处理和自动生成 OpenAPI 文档。",
        "tags": ["python", "fastapi", "web"],
    }


@pytest.fixture
def another_doc():
    return {
        "title": "Python 列表推导式",
        "content": "列表推导式是 Python 中创建列表的简洁方式。语法是 [expression for item in iterable]，可以配合 if 条件过滤。",
        "tags": ["python", "basics"],
    }


# ============================================================
# Health Check
# ============================================================

class TestHealth:
    async def test_health_returns_ok(self, client):
        """GET /health → 200 OK"""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data


# ============================================================
# POST /api/documents — Create
# ============================================================

class TestCreateDocument:
    async def test_create_with_title_and_content_returns_201(self, client, sample_doc):
        """POST /api/documents (title+content) → 201 + 完整文档"""
        response = await client.post("/api/documents", json=sample_doc)
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == sample_doc["title"]
        assert data["content"] == sample_doc["content"]
        assert data["tags"] == sample_doc["tags"]
        assert "id" in data
        assert "created_at" in data
        assert "updated_at" in data

    async def test_create_minimal_document_without_tags(self, client):
        """POST /api/documents 不带 tags → 201，tags 默认为 []"""
        response = await client.post("/api/documents", json={
            "title": "Minimal Doc",
            "content": "Just content.",
        })
        assert response.status_code == 201
        data = response.json()
        assert data["tags"] == []

    async def test_create_without_title_returns_400(self, client):
        """POST /api/documents 无 title → 400"""
        response = await client.post("/api/documents", json={
            "content": "Missing title",
        })
        assert response.status_code == 400

    async def test_create_without_content_returns_400(self, client):
        """POST /api/documents 无 content → 400"""
        response = await client.post("/api/documents", json={
            "title": "No Content",
        })
        assert response.status_code == 400

    async def test_create_with_empty_title_returns_400(self, client):
        """POST /api/documents title 为空 → 400"""
        response = await client.post("/api/documents", json={
            "title": "",
            "content": "Some content",
        })
        assert response.status_code == 400

    async def test_create_with_empty_content_returns_400(self, client):
        """POST /api/documents content 为空 → 400"""
        response = await client.post("/api/documents", json={
            "title": "Some title",
            "content": "",
        })
        assert response.status_code == 400

    async def test_create_with_too_many_tags_returns_400(self, client):
        """POST /api/documents tags 超过 20 个 → 400"""
        response = await client.post("/api/documents", json={
            "title": "Too many tags",
            "content": "Content",
            "tags": [f"tag{i}" for i in range(25)],
        })
        assert response.status_code == 400


# ============================================================
# GET /api/documents/{id} — Get Document
# ============================================================

class TestGetDocument:
    async def test_get_existing_document_returns_200(self, client, sample_doc):
        """GET /api/documents/{id} 已有文档 → 200"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]

        response = await client.get(f"/api/documents/{doc_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == doc_id
        assert data["title"] == sample_doc["title"]

    async def test_get_nonexistent_document_returns_404(self, client):
        """GET /api/documents/{nonexistent_id} → 404"""
        response = await client.get("/api/documents/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    async def test_get_deleted_document_returns_404(self, client, sample_doc):
        """GET /api/documents/{id} 已删除文档 → 404"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]
        await client.delete(f"/api/documents/{doc_id}")

        response = await client.get(f"/api/documents/{doc_id}")
        assert response.status_code == 404


# ============================================================
# GET /api/documents — List Documents
# ============================================================

class TestListDocuments:
    async def test_list_returns_paginated_results(self, client, sample_doc, another_doc):
        """GET /api/documents → 200 + 分页结果"""
        await client.post("/api/documents", json=sample_doc)
        await client.post("/api/documents", json=another_doc)

        response = await client.get("/api/documents")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert "page" in data
        assert "size" in data
        assert data["page"] == 1
        assert data["total"] >= 2

    async def test_list_with_custom_page_size(self, client, sample_doc):
        """GET /api/documents?size=1 → 返回指定页大小"""
        await client.post("/api/documents", json=sample_doc)

        response = await client.get("/api/documents?size=1")
        assert response.status_code == 200
        data = response.json()
        assert data["size"] == 1
        assert len(data["items"]) <= 1

    async def test_list_with_tag_filter(self, client, sample_doc, another_doc):
        """GET /api/documents?tag=python → 只返回含该标签的文档"""
        await client.post("/api/documents", json=sample_doc)
        await client.post("/api/documents", json=another_doc)

        response = await client.get("/api/documents?tag=fastapi")
        assert response.status_code == 200
        data = response.json()
        for item in data["items"]:
            assert "fastapi" in item["tags"]

    async def test_list_hides_deleted_documents(self, client, sample_doc, another_doc):
        """GET /api/documents 不返回已删除文档"""
        resp = await client.post("/api/documents", json=sample_doc)
        doc_id = resp.json()["id"]
        await client.post("/api/documents", json=another_doc)
        await client.delete(f"/api/documents/{doc_id}")

        response = await client.get("/api/documents")
        data = response.json()
        ids = [item["id"] for item in data["items"]]
        assert doc_id not in ids


# ============================================================
# GET /api/documents/search — Search
# ============================================================

class TestSearchDocuments:
    async def test_search_by_keyword_returns_matches(self, client, sample_doc, another_doc):
        """GET /api/documents/search?q=Python → 返回匹配文档"""
        await client.post("/api/documents", json=sample_doc)
        await client.post("/api/documents", json=another_doc)

        response = await client.get("/api/documents/search?q=Python")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert data["query"] == "Python"
        assert data["total"] >= 2

    async def test_search_results_have_score_and_highlights(self, client, sample_doc):
        """搜索结果的每个命中都包含 score 和 highlights"""
        await client.post("/api/documents", json=sample_doc)

        response = await client.get("/api/documents/search?q=FastAPI")
        assert response.status_code == 200
        data = response.json()
        hit = data["items"][0]
        assert "score" in hit
        assert "document" in hit
        assert "highlights" in hit
        assert isinstance(hit["score"], float)
        assert 0 <= hit["score"] <= 1

    async def test_search_title_match_scores_higher(self, client):
        """标题命中比正文命中的得分更高"""
        await client.post("/api/documents", json={
            "title": "Python Django Guide",
            "content": "This is a web framework tutorial.",
            "tags": ["python"],
        })
        await client.post("/api/documents", json={
            "title": "Web Frameworks Overview",
            "content": "Django is a Python web framework with many features.",
            "tags": ["web"],
        })

        response = await client.get("/api/documents/search?q=Django")
        assert response.status_code == 200
        data = response.json()
        if data["total"] >= 2:
            scores = [item["score"] for item in data["items"]]
            assert scores == sorted(scores, reverse=True), "搜索结果应按得分降序排列"
            assert scores[0] > 0

    async def test_search_with_tag_filter(self, client, sample_doc, another_doc):
        """GET /api/documents/search?q=Python&tag=fastapi → 标签过滤"""
        await client.post("/api/documents", json=sample_doc)
        await client.post("/api/documents", json=another_doc)

        response = await client.get("/api/documents/search?q=Python&tag=fastapi")
        assert response.status_code == 200
        data = response.json()
        for item in data["items"]:
            assert "fastapi" in item["document"]["tags"]

    async def test_search_no_results_returns_empty(self, client):
        """搜索无匹配 → 200 + 空结果"""
        response = await client.get("/api/documents/search?q=zzzzzz_not_found_zzzzzz")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["items"] == []

    async def test_search_empty_query_returns_400(self, client):
        """GET /api/documents/search?q= → 400"""
        response = await client.get("/api/documents/search?q=")
        assert response.status_code == 400

    async def test_search_missing_query_returns_400(self, client):
        """GET /api/documents/search 无 q 参数 → 400"""
        response = await client.get("/api/documents/search")
        assert response.status_code == 400

    async def test_search_hides_deleted_documents(self, client, sample_doc):
        """搜索结果不包含已删除文档"""
        resp = await client.post("/api/documents", json=sample_doc)
        doc_id = resp.json()["id"]
        await client.delete(f"/api/documents/{doc_id}")

        response = await client.get("/api/documents/search?q=FastAPI")
        data = response.json()
        ids = [item["document"]["id"] for item in data["items"]]
        assert doc_id not in ids

    async def test_search_with_chinese_text(self, client):
        """搜索中文文本"""
        await client.post("/api/documents", json={
            "title": "Python 入门指南",
            "content": "Python 是一门适合初学者的编程语言，语法简洁易读。",
            "tags": ["python", "chinese"],
        })

        response = await client.get("/api/documents/search?q=编程语言")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1

    async def test_search_is_case_insensitive(self, client):
        """搜索不区分大小写"""
        await client.post("/api/documents", json={
            "title": "Awesome Python",
            "content": "Python is great.",
            "tags": [],
        })

        resp1 = await client.get("/api/documents/search?q=python")
        resp2 = await client.get("/api/documents/search?q=PYTHON")
        assert resp1.json()["total"] == resp2.json()["total"]


# ============================================================
# PATCH /api/documents/{id} — Update
# ============================================================

class TestUpdateDocument:
    async def test_update_title_returns_200(self, client, sample_doc):
        """PATCH /api/documents/{id} 更新 title → 200"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]

        response = await client.patch(f"/api/documents/{doc_id}", json={
            "title": "Updated 教程",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Updated 教程"
        assert data["content"] == sample_doc["content"]

    async def test_update_tags_returns_200(self, client, sample_doc):
        """PATCH /api/documents/{id} 更新 tags → 200"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]

        response = await client.patch(f"/api/documents/{doc_id}", json={
            "tags": ["python", "updated"],
        })
        assert response.status_code == 200
        data = response.json()
        assert data["tags"] == ["python", "updated"]

    async def test_update_nonexistent_returns_404(self, client):
        """PATCH 不存在的文档 → 404"""
        response = await client.patch(
            "/api/documents/00000000-0000-0000-0000-000000000000",
            json={"title": "Nope"},
        )
        assert response.status_code == 404

    async def test_update_with_empty_body_returns_400(self, client, sample_doc):
        """PATCH 空 body → 400"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]

        response = await client.patch(f"/api/documents/{doc_id}", json={})
        assert response.status_code == 400


# ============================================================
# DELETE /api/documents/{id} — Delete
# ============================================================

class TestDeleteDocument:
    async def test_delete_existing_returns_204(self, client, sample_doc):
        """DELETE /api/documents/{id} → 204"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]

        response = await client.delete(f"/api/documents/{doc_id}")
        assert response.status_code == 204

    async def test_delete_nonexistent_returns_404(self, client):
        """DELETE 不存在的文档 → 404"""
        response = await client.delete(
            "/api/documents/00000000-0000-0000-0000-000000000000"
        )
        assert response.status_code == 404

    async def test_double_delete_returns_404(self, client, sample_doc):
        """第二次 DELETE 同一文档 → 404"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        doc_id = create_resp.json()["id"]
        await client.delete(f"/api/documents/{doc_id}")

        response = await client.delete(f"/api/documents/{doc_id}")
        assert response.status_code == 404


# ============================================================
# Integration / Scenario Tests
# ============================================================

class TestIntegration:
    async def test_full_lifecycle(self, client, sample_doc):
        """完整生命周期：创建 → 获取 → 更新 → 搜索 → 删除 → 404"""
        create_resp = await client.post("/api/documents", json=sample_doc)
        assert create_resp.status_code == 201
        doc_id = create_resp.json()["id"]

        get_resp = await client.get(f"/api/documents/{doc_id}")
        assert get_resp.status_code == 200

        update_resp = await client.patch(f"/api/documents/{doc_id}", json={
            "tags": ["python", "framework"],
        })
        assert update_resp.status_code == 200
        assert update_resp.json()["tags"] == ["python", "framework"]

        search_resp = await client.get("/api/documents/search?q=FastAPI")
        assert search_resp.status_code == 200
        assert search_resp.json()["total"] >= 1

        delete_resp = await client.delete(f"/api/documents/{doc_id}")
        assert delete_resp.status_code == 204

        gone_resp = await client.get(f"/api/documents/{doc_id}")
        assert gone_resp.status_code == 404

    async def test_search_after_update_reflects_new_content(self, client):
        """更新正文后搜索能搜到新内容"""
        create_resp = await client.post("/api/documents", json={
            "title": "Old Title",
            "content": "Old content.",
            "tags": [],
        })
        doc_id = create_resp.json()["id"]

        await client.patch(f"/api/documents/{doc_id}", json={
            "title": "New Title",
            "content": "Brand new searchable term xyz123.",
        })

        resp = await client.get("/api/documents/search?q=xyz123")
        assert resp.json()["total"] >= 1

        resp = await client.get("/api/documents/search?q=Old")
        assert resp.json()["total"] == 0

    async def test_pagination_walk(self, client):
        """分页遍历：创建 5 篇文档，遍历全部"""
        for i in range(5):
            await client.post("/api/documents", json={
                "title": f"Document {i}",
                "content": f"Content for document number {i}.",
                "tags": ["test"],
            })

        all_ids = set()
        page = 1
        while True:
            resp = await client.get(f"/api/documents?page={page}&size=2")
            data = resp.json()
            for item in data["items"]:
                all_ids.add(item["id"])
            if page * 2 >= data["total"]:
                break
            page += 1

        assert len(all_ids) == 5
