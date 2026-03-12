# 项目约束文档

## [2026-03-11] 搜索发现博主的监控状态

- **约束内容**：所有通过搜索发现的博主必须自动启用监控状态（is_monitoring=True）
- **原因**：博主库 API 使用 is_monitoring 标志过滤显示，如果不设置此标志，搜索发现的博主将不会显示在博主库中
- **影响范围**：
  - `app/core/arq_tasks.py` - refresh_author_info_task 函数
  - `app/services/discovery_analysis_service.py` - 博主数据保存逻辑
- **实施方式**：在设置 search_discovered=True 的同时设置 is_monitoring=True

## [2026-03-11] Pydantic 模型字段类型约束

- **约束内容**：所有可能为 NULL 的数据库字段，在 Pydantic 模型中必须声明为 Optional 类型
- **原因**：Pydantic 在使用 from_attributes=True 时会严格验证类型，NULL 值会导致验证失败
- **影响范围**：
  - `app/schemas/author.py` - AuthorResponse 模型
  - 其他所有 Response 模型
- **实施方式**：使用 `Optional[str]` 而不是 `str`，并提供合理的默认值
