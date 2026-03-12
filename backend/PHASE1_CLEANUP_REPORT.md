# Phase 1: LLM逻辑清理报告

## 执行时间
2026-03-11

## 清理目标
移除LLM相关的复杂逻辑和冗余配置，简化系统架构

---

## 1. 服务层清理

### 1.1 work_quality_service.py - 标记为废弃
**位置**: `/backend/app/services/work_quality_service.py`

**当前功能**:
- 使用LLM批量评估作者视频质量
- 评论意向分类（intent_category）
- 内容类型判断（marketing/ip_building/traffic）
- 质量评分（content_score, effect_metric）

**清理决策**: **保留但标记废弃**
- 该服务被work_quality相关API调用
- 包含复杂的评论清理和打包逻辑
- 建议：添加@deprecated装饰器，在文档中标记为"待重构"

**依赖方**:
- 需要检查API层是否有调用

---

### 1.2 content_quality_service.py - 评估删除
**位置**: `/backend/app/services/content_quality_service.py`

**当前功能**:
- 4维度内容质量评分（hook_power, conversion_power, reuse_value, emotional_drive）
- 独立于互动数据的质量评估

**清理决策**: **标记为废弃**
- 功能与work_quality_service重叠
- 如无API直接调用，可考虑删除

**依赖方**:
- 需要检查是否被其他服务引用

---

### 1.3 llm_service.py - 保留
**位置**: `/backend/app/services/llm_service.py`

**当前功能**:
- 统一LLM调用接口
- 多模型槽位路由（FAST/STANDARD/ADVANCED）
- OpenAI兼容API封装

**清理决策**: **保留**
- 基础设施服务，其他功能可能依赖
- 提供标准化的LLM调用能力
- 建议：保持不变，作为可选能力

---

## 2. 数据库字段清理

### 2.1 comments表
**需要移除的字段**:
- `intent_category` VARCHAR(20) - 评论意向分类
- `intent_confidence` FLOAT - 分类置信度
- `intent_classified_at` DATETIME - 分类时间

**影响范围**:
- work_quality_service.py 中的 `_persist_comment_intents()` 函数
- 评论意向统计相关查询

**清理策略**: 创建迁移脚本，不立即执行

---

### 2.2 videos表
**需要移除的字段**:
- `content_score` FLOAT - 内容质量分
- `effect_metric` FLOAT - 效果指标
- `effect_metric_name` VARCHAR(30) - 效果指标名称
- `is_quality_work` BOOLEAN - 是否优质作品
- `quality_reason` TEXT - 质量评价理由
- `quality_evaluated_at` DATETIME - 评估时间
- `evaluation_status` VARCHAR(20) - 评估状态

**影响范围**:
- work_quality_service.py 中的评估结果持久化
- 视频质量筛选查询
- 推荐系统可能依赖这些字段

**清理策略**: 创建迁移脚本，观察期后执行

---

### 2.3 discovered_authors表
**需要移除的复杂评分字段**:
- `demand_match_score` FLOAT - 需求匹配分
- `content_alignment_score` FLOAT - 内容契合度
- `conversion_power_score` FLOAT - 转化力
- `viral_reproduction_score` FLOAT - 爆款复现力
- `low_fan_viral_score` FLOAT - 低粉爆款力
- `engagement_quality_score` FLOAT - 互动质量
- `update_activity_score` FLOAT - 更新活跃度
- `negative_filter_score` FLOAT - 负向过滤
- `demand_match_label` VARCHAR(20) - 匹配标签
- `demand_match_reason` TEXT - 匹配理由
- `intent_comment_ratio` FLOAT - 意向评论比例
- `conversion_power_index` FLOAT - 转化力指数
- `intent_comment_summary` TEXT - 意向评论摘要
- `quality_work_count` INTEGER - 优质作品数
- `quality_work_ratio` FLOAT - 优质作品比例
- `avg_content_score` FLOAT - 平均内容分
- `avg_effect_metric` FLOAT - 平均效果指标
- `quality_evaluated_at` DATETIME - 质量评估时间

**影响范围**:
- 作者发现和评分系统
- 需求匹配算法
- 作者推荐列表

**清理策略**: 分批标记废弃，观察期后删除

---

## 3. 配置模型清理

### 3.1 demand_profile.py
**需要清理的字段**:
- `quality_eval_instructions` TEXT - 自定义质量评估指令
- `content_quality_baseline` FLOAT - 内容质量基线
- `marketing_intent_baseline` FLOAT - 营销意向基线
- `ip_stickiness_baseline` FLOAT - IP粘性基线
- `traffic_engagement_baseline` FLOAT - 流量互动基线
- `analysis_top_percent` FLOAT - 分析Top百分比
- `min_analysis_count` INTEGER - 最小分析数
- `max_analysis_count` INTEGER - 最大分析数

**清理决策**: **保留模型，标记字段为废弃**
- DemandProfile是核心配置模型
- 仅标记LLM相关字段为废弃
- 在代码中忽略这些字段

---

### 3.2 author_discovery_config.py
**评估结果**: **保留**
- 7维度权重配置仍然有用
- 不依赖LLM
- 用于基础评分系统

---

### 3.3 viral_config.py
**评估结果**: **保留**
- 爆款评分配置
- 基于数据指标，不依赖LLM
- 核心功能

---

## 4. 迁移脚本

已创建迁移脚本: `migrations/deprecate_llm_fields.py`

**执行策略**:
1. 第一阶段（立即）: 在代码中标记废弃，停止写入
2. 观察期（2-4周）: 监控是否有功能异常
3. 第二阶段（观察期后）: 执行数据库字段删除

---

## 5. 代码引用检查

### 已完成检查:
- [x] app/api/*.py - ✅ 无API层调用work_quality_service
- [x] app/services/*.py - ⚠️ scheduler_service.py有3处调用
  - _author_demand_match_job() - 行1034
  - _periodic_refilter_job() - 行1124, 1184
- [ ] 前端代码 - 需要检查是否依赖被清理的字段

### 关键发现:
**scheduler_service.py 依赖 work_quality_service**
- 定期作者质量评估任务使用batch_evaluate_works()
- 这些任务依赖quality_evaluated_at, quality_work_ratio等字段
- **建议**: 先禁用这些定时任务，再执行字段清理

---

## 6. 风险评估

### 高风险项:
- videos表的quality字段可能被推荐系统使用
- discovered_authors的评分字段可能影响作者排序

### 低风险项:
- comments表的intent字段（仅用于统计）
- content_quality_service（独立服务）

---

## 7. 回滚方案

所有原始文件已备份至: `.cleanup_backup/phase1_llm_cleanup/`

如需回滚:
```bash
cp .cleanup_backup/phase1_llm_cleanup/*.py app/services/
```

---

## 8. 后续步骤

1. ✅ 备份原始文件
2. ✅ 创建数据库迁移脚本
3. ✅ 标记服务为废弃
4. ✅ 检查API层依赖 - 无依赖
5. ✅ 检查服务层依赖 - 发现scheduler依赖
6. ⏳ 禁用scheduler中的质量评估任务
7. ⏳ 更新文档
8. ⏳ 观察期监控（2-4周）
9. ⏳ 执行字段删除迁移

---

## 9. 保留原因说明

### 为什么保留llm_service.py?
- 提供标准化的LLM调用能力
- 其他功能（如内容生成）可能需要
- 作为可选基础设施保留

### 为什么不立即删除字段?
- 需要确认前端和API层的依赖关系
- 观察期确保无功能异常
- 渐进式清理降低风险
