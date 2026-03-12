# 项目需求文档

## [2026-03-11] 博主库显示修复

- **描述**：搜索完成后，博主库页面应该显示所有搜索发现的博主数据
- **核心目标**：确保通过搜索发现的博主能够在博主库中正常显示
- **边界**：
  - 包括：所有 search_discovered=True 的博主
  - 包括：自动设置 is_monitoring=True 以启用监控
  - 不包括：手动添加的博主（已有独立流程）
- **技术实现**：
  - ARQ 任务刷新博主时同时设置 search_discovered 和 is_monitoring 标志
  - 博主库 API 通过 is_monitoring 标志过滤显示
