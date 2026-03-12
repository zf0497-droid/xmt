# Phase 1: LLM逻辑清理 - 执行摘要

**执行日期**: 2026-03-11
**状态**: 准备就绪，等待执行

---

## 📋 清理范围概览

### 1. 服务层 (3个文件)
- ✅ `work_quality_service.py` - 已标记废弃，保留（有依赖）
- ✅ `content_quality_service.py` - 已标记废弃，可删除（无依赖）
- ✅ `llm_service.py` - 保留（基础设施）

### 2. 数据库字段 (3张表，38个字段)
- `comments` 表: 3个字段
- `videos` 表: 7个字段
- `discovered_authors_old` 表: 18个字段

### 3. 配置模型
- `demand_profile.py` - 保留模型，标记8个LLM相关字段为废弃
- `author_discovery_config.py` - 保留（不依赖LLM）
- `viral_config.py` - 保留（不依赖LLM）

---

## ⚠️ 关键发现

### 活跃依赖
**scheduler_service.py** 中有2个定时任务依赖work_quality_service:
1. `_author_demand_match_job()` (行1024)
2. `_periodic_refilter_job()` (行1114)

这些任务使用以下字段：
- `quality_evaluated_at`
- `quality_work_ratio`
- `quality_work_count`
- `avg_content_score`

### 无依赖项
- ✅ API层无调用
- ✅ content_quality_service无调用方

---

## 📦 已交付文件

### 1. 文档
- `PHASE1_CLEANUP_REPORT.md` - 详细清理报告
- `PHASE1_CLEANUP_SUMMARY.md` - 本文件

### 2. 迁移脚本
- `migrations/deprecate_llm_fields.py` - 数据库字段删除脚本
  - 支持 `--dry-run` 预览模式
  - 支持 `--execute` 执行模式
  - 包含安全确认机制

### 3. 工具
- `app/services/scheduler_disable_patch.py` - 定时任务禁用装饰器

### 4. 备份
- `.cleanup_backup/phase1_llm_cleanup/` - 原始文件备份
  - work_quality_service.py
  - content_quality_service.py
  - llm_service.py

---

## 🚀 执行计划

### 阶段1: 立即执行（已完成）
- [x] 备份原始文件
- [x] 标记服务为废弃
- [x] 创建迁移脚本
- [x] 检查依赖关系

### 阶段2: 准备阶段（待执行）
```bash
# 1. 禁用scheduler任务（可选，如果不需要这些功能）
# 编辑 scheduler_service.py，在任务函数上添加装饰器：
from app.services.scheduler_disable_patch import DISABLED_JOB

@DISABLED_JOB("_author_demand_match_job", "Phase 1 LLM清理")
async def _author_demand_match_job():
    ...

# 2. 预览数据库变更
cd /backend
python migrations/deprecate_llm_fields.py --dry-run
```

### 阶段3: 观察期（2-4周）
- 监控系统运行状态
- 确认无功能异常
- 收集用户反馈

### 阶段4: 执行清理（观察期后）
```bash
# 1. 备份数据库
cp data/douyin_monitor.db data/douyin_monitor.db.backup_$(date +%Y%m%d)

# 2. 执行字段删除
python migrations/deprecate_llm_fields.py --execute

# 3. 验证系统功能
# 检查关键功能是否正常
```

---

## 🔄 回滚方案

### 如果需要回滚代码：
```bash
cd /backend
cp .cleanup_backup/phase1_llm_cleanup/*.py app/services/
```

### 如果需要回滚数据库：
```bash
# 恢复备份
cp data/douyin_monitor.db.backup_YYYYMMDD data/douyin_monitor.db
```

---

## 📊 影响评估

### 高风险项
- ❌ **无** - 所有变更都是渐进式的

### 中风险项
- ⚠️ scheduler定时任务 - 可能影响自动化作者评估
  - 缓解措施：提供禁用装饰器，可随时恢复

### 低风险项
- ✅ content_quality_service删除 - 无调用方
- ✅ 数据库字段删除 - 观察期后执行

---

## 🎯 预期收益

### 代码简化
- 移除2个复杂的LLM评估服务
- 减少38个数据库字段
- 降低系统复杂度

### 性能提升
- 减少LLM API调用
- 降低数据库存储开销
- 加快查询速度

### 维护性提升
- 减少需要维护的代码量
- 降低LLM依赖风险
- 简化数据模型

---

## 📝 注意事项

1. **不要立即执行字段删除**
   - 先完成观察期
   - 确认无功能异常

2. **scheduler任务禁用是可选的**
   - 如果需要保留自动评估功能，可以不禁用
   - 但要注意LLM API成本

3. **保留llm_service.py**
   - 其他功能可能需要LLM能力
   - 作为基础设施保留

4. **前端依赖未检查**
   - 需要前端团队确认是否使用被清理的字段
   - 特别是quality相关字段

---

## 📞 联系方式

如有问题，请查阅：
- 详细报告: `PHASE1_CLEANUP_REPORT.md`
- 迁移脚本: `migrations/deprecate_llm_fields.py`
- 备份目录: `.cleanup_backup/phase1_llm_cleanup/`

---

**最后更新**: 2026-03-11
**版本**: 1.0
