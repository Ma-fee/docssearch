import os
import tempfile

# 使用临时文件数据库（WAL+FTS5 在内存库中有兼容性问题）
_db_file = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DOCSEARCH_DATABASE_URL"] = f"sqlite:///{_db_file}"
