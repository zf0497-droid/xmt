# 踩过的坑

## PostgreSQL事务陷阱
- 多条ALTER TABLE不能放在同一个事务里，一条失败整个事务abort
- 解法：每条ALTER用独立的`async with engine.begin() as conn:`

## 重命名服务函数时要全局搜索
- `company_profile_service.get_profile()` 改名为 `get_fields()` 时，chat_service.py 也有import
- 必须用Grep搜索所有引用点，不只是直接调用的文件

## SQLAlchemy reserved attribute names
- `metadata` is reserved in SQLAlchemy Declarative API
- Solution: use `msg_metadata = Column("metadata", Text, ...)` — Python attr name differs from DB column name
- Same issue applies to other reserved names: `registry`, `metadata`, `type`

## Pydantic protected namespaces
- Fields starting with `model_` trigger warnings in Pydantic v2
- Solution: add `model_config = {"protected_namespaces": ()}` to the BaseModel class

## Database NOT NULL constraints
- When changing ORM model from `nullable=False` to `nullable=True`, must also add ALTER TABLE migration
- `ALTER TABLE chat_sessions ALTER COLUMN template_id DROP NOT NULL`
- ORM model change alone is not enough — the DB schema must match

## 前端venv启动
- 项目Python环境在 `backend/venv/`，不是系统Python
- 启动命令：`source venv/bin/activate && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`
- Docker目前不可用（daemon未运行）
