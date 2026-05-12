# DocSearch — 轻量级全文检索引擎

基于 FastAPI + SQLite FTS5 的文档检索服务，支持中英文全文搜索、相关性排序、标签过滤。

## 快速开始

```bash
# 安装依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 启动服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

浏览器打开 http://localhost:8000/docs 查看 Swagger 交互文档。

## API 端点

| 方法 | 端点 | 说明 |
|------|------|------|
| `POST` | `/api/documents` | 索引文档 |
| `GET` | `/api/documents` | 分页列表，支持 `tag` 过滤 |
| `GET` | `/api/documents/search?q=` | 全文检索，相关性排序 |
| `GET` | `/api/documents/{id}` | 获取文档 |
| `PATCH` | `/api/documents/{id}` | 更新文档 |
| `DELETE` | `/api/documents/{id}` | 软删除 |
| `GET` | `/health` | 健康检查 |

### 示例

```bash
# 索引文档
curl -X POST http://localhost:8000/api/documents \
  -H 'Content-Type: application/json' \
  -d '{"title":"FastAPI 入门","content":"FastAPI 是一个现代 Python Web 框架...","tags":["python","web"]}'

# 全文搜索
curl "http://localhost:8000/api/documents/search?q=Python"

# 标签过滤
curl "http://localhost:8000/api/documents?tag=web"

# 获取文档
curl http://localhost:8000/api/documents/<doc_id>

# 更新文档
curl -X PATCH http://localhost:8000/api/documents/<doc_id> \
  -H 'Content-Type: application/json' \
  -d '{"tags":["python","updated"]}'

# 删除文档
curl -X DELETE http://localhost:8000/api/documents/<doc_id>
```

## 搜索特性

- **中英文支持**: SQLite FTS5 trigram 分词器，原生支持 CJK
- **加权评分**: 标题命中权重 2x，正文命中权重 1x
- **匹配片段**: 返回搜索关键词周围的上下文
- **大小写不敏感**
- **前缀匹配**: 输入部分词即可匹配

## Docker 部署

```bash
docker compose up -d
```

## 运行测试

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

## 项目结构

```
docsearch/
├── app/
│   ├── main.py            # FastAPI 应用入口
│   ├── database.py        # SQLite + FTS5 初始化
│   ├── schemas.py         # Pydantic 请求/响应模型
│   ├── service.py         # 业务逻辑层
│   └── routers/
│       └── documents.py   # API 路由
├── tests/
│   ├── conftest.py         # 测试配置
│   └── test_api.py         # 35 个测试用例
├── openapi.yaml            # OpenAPI 3.0 规范
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## 技术栈

- **框架**: FastAPI
- **数据库**: SQLite + FTS5 全文搜索引擎
- **分词器**: trigram（中英文兼容）
- **测试**: pytest + httpx
- **部署**: Docker + docker-compose
