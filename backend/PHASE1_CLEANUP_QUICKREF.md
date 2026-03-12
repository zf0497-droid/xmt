# Phase 1 清理快速参考

## 🎯 一句话总结
移除LLM意向分类和质量评估逻辑，简化为基于数据的评估系统。

---

## 📁 关键文件位置

```
backend/
├── PHASE1_CLEANUP_SUMMARY.md          # 执行摘要（本文件）
├── PHASE1_CLEANUP_REPORT.md           # 详细报告
├── migrations/
│   └── deprecate_llm_fields.py        # 字段删除脚本
├── app/services/
│   ├── work_quality_service.py        # ⚠️ 已标记废弃
│   ├── content_quality_service.py     # ⚠️ 已标记废弃
│   ├── llm_service.py                 # ✅ 保留
│   └── scheduler_disable_patch.py     # 任务禁用工具
└── .cleanup_backup/phase1_llm_cleanup/
    └── *.py                           # 原始文件备份
```

---

## ⚡ 快速执行

### 预览变更
```bash
cd backend
python migrations/deprecate_llm_fields.py --dry-run
```

### 执行清理（观察期后）
```bash
# 1. 备份数据库
cp data/douyin_monitor.db data/douyin_monitor.db.backup

# 2. 执行删除
python migrations/deprecate_llm_fields.py --execute
```

---

## 🔍 清理内容

| 类别 | 数量 | 状态 |
|------|------|------|
| 服务文件 | 2个 | 已标记废弃 |
| 数据库字段 | 38个 | 待删除 |
| 配置字段 | 8个 | 标记废弃 |

---

## ⚠️ 依赖警告

**scheduler_service.py** 有2个任务依赖质量评估：
- `_author_demand_match_job()`
- `_periodic_refilter_job()`

如需禁用：
```python
from app.services.scheduler_disable_patch import DISABLED_JOB

@DISABLED_JOB("_author_demand_match_job", "Phase 1清理")
async def _author_demand_match_job():
    ...
```

---

## 🔄 回滚

### 代码回滚
```bash
cp .cleanup_backup/phase1_llm_cleanup/*.py app/services/
```

### 数据库回滚
```bash
cp data/douyin_monitor.db.backup data/douyin_monitor.db
```

---

## 📋 检查清单

- [x] 备份原始文件
- [x] 标记服务废弃
- [x] 创建迁移脚本
- [x] 检查依赖关系
- [ ] 禁用scheduler任务（可选）
- [ ] 观察期（2-4周）
- [ ] 执行字段删除
- [ ] 验证系统功能

---

## 📞 问题排查

### Q: 执行迁移后系统报错？
A: 检查scheduler任务是否已禁用，或回滚数据库。

### Q: 需要恢复LLM评估功能？
A: 从备份目录恢复服务文件，回滚数据库。

### Q: 前端显示异常？
A: 检查前端是否使用了被删除的字段，需要前端同步更新。

---

**快速链接**:
- 详细报告: [PHASE1_CLEANUP_REPORT.md](./PHASE1_CLEANUP_REPORT.md)
- 迁移脚本: [migrations/deprecate_llm_fields.py](./migrations/deprecate_llm_fields.py)
