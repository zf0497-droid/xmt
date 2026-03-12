# 需求模板 vs 质量评价 — 字段与功能对比

便于判断是否将「需求模板管理」与「质量评价体系」整合为一块。

---

## 一、当前结构简述

| 板块 | 位置 | 编辑对象 | 保存方式 |
|------|------|----------|----------|
| **需求模板管理** | 设置页上方 Card | 选中某个画像后点「编辑」→ 改 `editForm` | 保存到**该画像**（demandProfileApi.update(id, data)） |
| **质量评价体系** | 设置页下方 Card | 始终针对**当前激活画像**，改 `qf` | 保存到**当前激活画像**（demandProfileApi.update(activeId, qf)） |

因此：同一画像的「质量相关」字段，一部分只在需求模板编辑里、一部分只在质量评价里，存在**重复**和**割裂**。

---

## 二、字段逐项对比

### 1. 完全重合（同一字段两处出现，建议只保留一处）

| 字段 | 需求模板里 | 质量评价里 | 后端是否使用 | 整合建议 |
|------|------------|------------|--------------|----------|
| **自定义评价指令** `quality_eval_instructions` | 有（AI 智能评估参数 → 自定义质量评分指令） | 有（优质作品判定基线 → 自定义评价指令） | ✅ work_quality_service 等 | **合并为一处**，避免两处改同一字段 |

---

### 2. 语义相近、易混淆（建议统一命名或合并）

| 需求模板里的名称 | 质量评价里的名称 | 对应字段 | 后端用途 | 说明 |
|------------------|------------------|----------|----------|------|
| 评估窗口期（天） | 分析窗口期（天） | `evaluation_window_days` vs `analysis_window_days` | evaluation → author_filter_service；analysis → author_funnel_service | **两个不同字段**：一个用于「作者筛选」窗口，一个用于「漏斗分析」窗口。命名接近，容易混。 |
| （无） | Top% 漏斗筛选 | `analysis_top_percent` | author_funnel_service | 仅质量评价有，需求模板编辑里没有。 |
| （无） | 漏斗最少/最多分析数 | `min_analysis_count`, `max_analysis_count` | work_quality / 漏斗 | 仅质量评价有。 |
| （无） | 内容质量基线 (0–10) | `content_quality_baseline` | work_quality_service | 仅质量评价有。 |
| （无） | 内容侧重 + 三维度达标阈值 + LLM 深评 Top% | `enable_*`, `*_fast_threshold`, `llm_deep_eval_top_percent` | work_quality / 推荐 / 新作 | **当前推荐主逻辑**，仅质量评价有。 |

整合建议：若合并为一版「需求画像」编辑，建议把「分析窗口期、Top%、最少/最多分析数、内容质量基线、内容侧重、三维阈值、LLM 深评 Top%」都放进**同一编辑表单**，并和「评估窗口期」区分命名（如：分析窗口期 / 评估窗口期）。

---

### 3. 仅出现在「需求模板」编辑里的项

| 项目 | 字段/含义 | 后端是否使用 | 说明 |
|------|-----------|--------------|------|
| 模板名称 | `name` | ✅ 展示/列表 | 必留。 |
| 目标类型 | `goal_type` | ✅ 展示/部分逻辑 | 必留。 |
| 目标关键词 | `goal_keywords` | ✅ 搜索/发现/转化词 | 必留。 |
| 转化信号词 | `conversion_keywords` | ✅ 营销快速分等 | 必留。 |
| 排除词 | `negative_keywords` | ✅ 过滤 | 必留。 |
| 评分权重 (5 个) | `w_viral_potential` 等 | ✅ demand_scoring_service、feedback_learning | 当前推荐若以「三维达标」为主，权重可能弱化，但仍被读取。 |
| 推荐阈值 | `min_score_threshold` | ✅ demand_scoring_service 过滤 composite_score | 与「三维达标」并存，可能弱化。 |
| 自动化深度 | `auto_depth` | 需代码确认 | 可能仅前端或少数流程使用。 |
| 跨行业 | `cross_industry` | 需代码确认 | 同上。 |
| 评估窗口期（天） | `evaluation_window_days` | ✅ author_filter_service | 与「分析窗口期」不同，保留并区分命名。 |
| 最低爆款比例 | `min_viral_ratio` | ❌ 未在业务逻辑中查到使用 | **可能未接入**，可考虑隐藏或标注「预留」。 |
| 三维分类配置 | `target_content_types`, `marketing_window_days`, `ip_window_days`, `traffic_window_days`, `*_viral_threshold`, `*_top_n_percent`, `max_inactive_days` | 部分 ✅ type_specific_scoring_service（discovery 流程） | 与质量评价的「内容侧重 + 三维度达标阈值」不是同一套；若主流程已以「三维快速分+阈值」为主，这里偏「分类/同赛道 Top N%」逻辑，可标为「高级/发现用」或合并说明。 |

---

### 4. 仅出现在「质量评价」里的项（当前推荐主逻辑）

| 项目 | 字段 | 后端是否使用 |
|------|------|--------------|
| 内容侧重（营销型/IP型/流量型/综合） | `enable_marketing_dimension`, `enable_ip_dimension`, `enable_traffic_dimension` | ✅ 推荐/新作/漏斗 |
| 内容质量基线 (0–10) | `content_quality_baseline` | ✅ work_quality_service |
| Top% 漏斗筛选 | `analysis_top_percent` | ✅ author_funnel_service |
| 分析窗口期（天） | `analysis_window_days` | ✅ author_funnel_service |
| 漏斗最少/最多分析数 | `min_analysis_count`, `max_analysis_count` | ✅ 漏斗/LLM 量控制 |
| 三维度达标阈值 (0–100) | `marketing_fast_threshold`, `ip_fast_threshold`, `traffic_fast_threshold` | ✅ 推荐/新作/漏斗 |
| LLM 深评 Top% | `llm_deep_eval_top_percent` | ✅ work_quality_service |

以上都在当前「优质作品判定 + 推荐」主流程里使用，若整合，应全部并入「需求画像」编辑，而不是只放在单独的质量评价 Card。

---

## 三、可能未接入或已弱化的项（建议你确认后再决定是否保留/隐藏）

| 项 | 说明 |
|----|------|
| `min_viral_ratio`（最低爆款比例） | 仅在 API/模型中有定义，未在 author_funnel、work_quality、demand_scoring 等主流程中查到使用，可能未接入。 |
| 五个评分权重 `w_*` | 仍被 demand_scoring、feedback_learning 读取；若推荐完全按「三维达标」决定，综合分权重的实际作用可能较小。 |
| `min_score_threshold` | 用于 composite_score 过滤；若推荐入口主要看「是否三维达标」，该阈值可能退化为次要条件。 |
| 三维分类配置（各类型 window_days / viral_threshold / top_n_percent） | 被 type_specific_scoring 使用，在 discovery 流程中有调用；与「质量评价」里的「内容侧重 + 三维度达标阈值」是两套参数，需确认是否都保留、是否合并到同一区块并加说明。 |

---

## 四、整合建议小结

1. **完全重合**：`quality_eval_instructions` 只保留一处，与「质量评价」相关项一起放在同一编辑区。
2. **质量评价专属项**：内容侧重、内容质量基线、Top% 漏斗、分析窗口期、最少/最多分析数、三维度达标阈值、LLM 深评 Top% — 全部并入「需求画像」的**同一编辑表单**（例如在「需求模板管理」里点编辑某画像时，就能一起改这些），不再单独一个「质量评价体系」Card 改当前画像。
3. **窗口期**：保留两个字段，命名区分清楚，例如「评估窗口期(天)」与「分析窗口期(天)」，并在旁边简短说明用途。
4. **可能未接入**：`min_viral_ratio` 建议先标注「预留」或从主表单隐藏，确认无再用再删。
5. **三维分类配置**：若继续使用 type_specific_scoring，可保留为「发现/高级」配置，与「内容侧重 + 三维度达标阈值」放在同一大块下、分两个子区块说明，避免与「质量评价」混淆。

按上述方式整合后，「需求模板」= 一个画像的完整配置（名称、目标、关键词、权重、阈值、漏斗、三维、LLM 等），「质量评价体系」不再作为单独可编辑区块，仅保留说明或收起到同一表单内的「优质作品判定」子区块即可。
