# 洞察优质作品与优质作者 — 系统逻辑说明

本文档描述当前系统中「优质作品」与「优质作者」的发现、评价、推荐与监控的完整逻辑，便于后续打磨细节。

---

## 一、总体数据流概览

```
[搜索] → 持久化快照 + 发现作者(DiscoveredAuthor)
    → [漏斗] 作者 Top% → 拉取窗口期作品 → 作品 Top% → 拉取评论/字幕 → LLM 评价
    → 优质作品写入 Video.is_quality_work + 写入 Recommendation(质量源)
    → 作者三维聚合写入 DiscoveredAuthor

[定时] 对「已入选漏斗」的作者做周期质量复评 → 更新 Recommendation

[监控] 已关注作者(Author) 新作品 → 三维快速评分 → 达标则 Recommendation(新作源)
```

- **优质作品**：来自两条主路径 —— **(1) 搜索后的漏斗 + LLM 评价** 与 **(2) 监控作者新作 + 三维快速评分**，最终都落在 `Recommendation` 表，并在 `Video` 上标记 `is_quality_work` 与三维分数。
- **优质作者**：来自 **(1) 搜索结果的 DiscoveredAuthor 创建/更新**，**(2) 漏斗对作者的 Top% 筛选与标记**，**(3) 周期/手动对作者作品的 LLM 评价后聚合到 DiscoveredAuthor 的三维画像**；部分作者会被用户加入「监控」成为 `Author.is_monitoring`，进而参与新作推荐。

---

## 二、发现作者（DiscoveredAuthor）从哪来

### 2.1 主入口：搜索后的分析

- **触发**：用户或定时任务执行关键词搜索，得到 `all_items`（原始搜索结果列表）。
- **持久化**：`search_persist_service.persist_search_results()` 写入 `SearchSnapshot`、`SearchResult`（每条结果对应一条记录，含 `author_sec_uid`、作者昵称、头像、互动数等）。
- **发现作者**：搜索提交后，后台执行 `_run_post_search_hooks_impl`，其中 **Step 1** 调用 `discovery_analysis_service.analyze_snapshot(snapshot_id)`：
  - 按 `author_sec_uid` 聚合本快照的 `SearchResult`；
  - 对每个作者：`_get_or_create_author()`，不存在则创建 `DiscoveredAuthor`（sec_uid、nickname、avatar_url、follower_count、first_seen_at、last_seen_at、total_appearances 等）；
  - 更新 last_seen_at、total_appearances、keyword_count（跨关键词出现次数）、is_monitored（是否已在 Author 表中且 is_monitoring）；
  - 可选：对 follower_count 为 0 的作者做异步回填。
- **结论**：**DiscoveredAuthor 的创建与更新，完全来自「搜索快照分析」**；其他场景（如竞品发现、话题发现等）若也写 DiscoveredAuthor，逻辑类似，但主链路是搜索后的 `analyze_snapshot`。

---

## 三、优质作者如何被「筛出来」—— 漏斗第一层

- **触发**：同上，在 `_run_post_search_hooks_impl` 的 **Step 3–5** 中，调用 `author_funnel_service.run_full_funnel(db, all_items, profile, cookie_str)`。
- **输入**：当次搜索的原始列表 `all_items`（与持久化到 SearchResult 的是同一批数据），以及当前激活的 `DemandProfile`。

### 3.1 第一层：作者级 Top N%

- **逻辑**：`top_percent_filter.filter_top_percent_authors(all_items, top_percent=profile.analysis_top_percent, min_count=3, max_count=profile.max_analysis_count)`。
- **计算方式**：
  - 按 `author_sec_uid` 聚合；
  - 每个作者一个「作者分」：其名下每条结果的「加权互动 × 时间衰减」之和（衰减半衰期约 14 天）；
  - 加权互动：`compute_weighted_engagement(digg, comment, share, collect)`（点赞/评论/分享/收藏加权）；
  - 按作者分排序，取 **Top N%**（如 15%），且数量限制在 [min_count, max_count]（如 3～50）。
- **结果**：得到 `selected_authors`（入选）与 `skipped_authors`（未入选），每个元素含 sec_uid、nickname、avatar_url、score、items。
- **落库**：
  - 对本次出现的所有作者（selected + skipped），其 `DiscoveredAuthor` 已在 Step 1 存在；
  - 对 **selected** 的 sec_uid：更新 `DiscoveredAuthor.auto_selected = True`、`funnel_selected_at = now`、`funnel_score = 作者分`；
  - 对 **skipped** 的 sec_uid：`auto_selected = False`、`funnel_score = 0`。
- **含义**：**「优质作者」在搜索场景下，首先被定义为「当次搜索结果中互动×时间加权 Top N% 的作者」**，并标记为漏斗入选（auto_selected），后续所有「作者维度」的周期复评、推荐池扩展都基于这批人。

---

## 四、优质作品如何被筛出来—— 漏斗第二层 + 数据准备 + LLM

### 4.1 拉取窗口期作品

- 对 **selected_authors** 逐个调用 `fetch_author_window_works(db, sec_uid, window_days=profile.analysis_window_days)`：
  - 爬取作者作品列表，通过 `upsert_video_ssot` 写入/更新 `Video`，并过滤出 **窗口期内**（如 30 天）的 `Video` 列表返回。
- 得到 `author_videos[sec_uid]`：每个入选作者对应的窗口期作品列表。

### 4.2 第二层：作品级 Top N%

- **逻辑**：对每个作者的窗口期作品列表，调用 `filter_top_percent_works(videos, top_percent=profile.analysis_top_percent, min_count=2, max_count=20)`。
  - 按每条作品的加权互动排序，取 Top N%，且数量在 [2, 20] 之间。
- 得到「精选作品」列表 `_pre_selected`（用于后续数据提取与 LLM）。

### 4.3 数据提取（评论 + 字幕）

- 对 `_pre_selected` 中每条 `Video`：
  - 若 `comments_fetched_at` 为空：调用 `fetch_and_store_comments(db, video, max_pages=15)`，拉取评论并回写唯一评论库，更新 `comments_fetched_at`；
  - 若缺少有效字幕：`extract_transcript(db, video)`（字幕/ASR 等）。
- **原则**：**作品在进入 LLM 评价前，必须先完成评论拉取与回写**，保证「洞察优质作品」基于完整数据，且用户打开评论区时无需再拉取。

### 4.4 LLM 评价与优质标记

- 按作者维度组织：每个入选作者对应其「第二层精选作品」列表，对每个作者调用一次 `work_quality_service.batch_evaluate_works(db, discovered_author, author_vids, profile)`。
- **batch_evaluate_works** 内部：
  - 对每条视频：若未评价或超过缓存期/新评论较多，则组 batch 调用 LLM；
  - LLM 输出：内容类型(content_type)、内容分(content_score)、是否相关、优质原因等；
  - 结合需求画像的基线（content_quality_baseline、各类型 effect 阈值），算 effect_metric、is_quality_work；
  - **三维扩展**：用当前需求画像的 conversion_keywords 等算三维快速分（marketing/ip/traffic），`determine_qualified_dimensions` 得到 qualified_dims；若任一维度达标则置 `is_quality_work=True`；
  - 通过 `_persist_video_evaluation` 写回 `Video`（content_type_label、content_score、effect_metric、is_quality_work、quality_reason、三维分、qualified_dimensions 等）；
  - 通过 `_persist_author_stats` 把本作者本批视频的 **三维分与达标情况聚合到 DiscoveredAuthor**（marketing_score、ip_score、traffic_score、best_dimension、qualified_dimensions、各维度达标比例等）。
- **create_recommendations_from_quality**：对当次漏斗中 **所有被评价过的视频 ID** 中满足 `Video.is_quality_work` 的，写入或更新 `Recommendation`（source 一般为「质量」相关，如 quality），并写入 composite_score、三维分、qualified_dimensions 等。

**小结**：  
- **优质作品（搜索路径）** = 搜索 → 作者 Top% → 拉取窗口期作品 → 作品 Top% → 拉评论/字幕 → LLM + 三维逻辑 → 标记 is_quality_work → 写入 Recommendation。  
- **优质作者（搜索路径）** = 同一批作者先被「作者 Top%」选出并标记 auto_selected，再在其作品被 LLM 评价后，把作品维度的三维结果聚合到 DiscoveredAuthor，形成作者侧三维画像（营销/IP/流量维度强弱）。

---

## 五、手动评价（博主库勾选作者）

- **触发**：用户在「博主库/发现作者」中勾选若干作者，点击「评价」。
- **逻辑**：`author_funnel_service.run_manual_evaluation(db, sec_uids, profile, cookie_str)`。
  - 不做「作者 Top%」筛选，直接对选中的 `sec_uid` 列表执行：拉取窗口期作品 → 作品 Top% → 拉评论/字幕 → `batch_evaluate_works` → `create_recommendations_from_quality`。
- **与自动漏斗的差异**：作者集合由用户指定，不经过 filter_top_percent_authors；作品筛选与 LLM 评价、推荐写入逻辑与自动漏斗一致。
- **作者画像**：同样通过 `_persist_author_stats` 聚合到 DiscoveredAuthor，更新三维分与达标维度。

---

## 六、周期任务：对「漏斗入选作者」做质量复评

### 6.1 _author_demand_match_job（作者质量周期评价）

- **调度**：定时执行（如按小时/天）。
- **候选**：`DiscoveredAuthor.auto_selected == True`，且 `quality_evaluated_at` 为空或早于 7 天；按 `updated_at` 倒序，最多 20 人。
- **流程**：
  - 根据 sec_uid 找到 `Author.id`，再取该作者下最近 20 条 `Video`；
  - 对每个作者调用 `batch_evaluate_works(db, da, videos, profile)`（不强制拉取评论，若 DB 已有则用缓存）；
  - 收集本批所有被评价视频的 video_id，调用 `create_recommendations_from_quality(db, profile, all_video_ids)`，只对其中 `is_quality_work=True` 的写入/更新 Recommendation。
- **优质作者判定（通知用）**：本批候选作者中，若其 DiscoveredAuthor 的 **任一三维分** 达到需求画像对应阈值（marketing_fast_threshold / ip_fast_threshold / traffic_fast_threshold），则记为「优质对标作者」，可发通知。
- **作用**：对曾经被漏斗选中的作者，周期性用最新作品与需求画像重新跑一遍质量评价，使推荐列表保持与当前需求、当前作品状态一致。

### 6.2 _periodic_refilter_job（过期复评）

- **候选**：`auto_selected == True` 且 `quality_evaluated_at` 早于 7 天，按 `avg_content_score` 取前 15 人。
- **逻辑**：与上面类似，对每人取最近 20 条作品，`batch_evaluate_works(..., force=True)`，不再次调用 create_recommendations_from_quality（仅更新 Video/DiscoveredAuthor）。

### 6.3 _smart_reeval_job（按活动/趋势决定是否复评）

- 先对已评价过的作者做活动分析（如 activity_analysis_service），再根据策略决定哪些作者需要 `batch_evaluate_works(..., force=True)`，逻辑上仍是「作者 → 作品 → LLM + 三维 → 更新作者画像」。

---

## 七、监控作者与新作品推荐（new_work）

### 7.1 监控与嗅探

- **Author.is_monitoring**：用户从「发现作者」或 elsewhere 将某作者加入监控后，对应 `Author` 的 `is_monitoring=True`。
- **嗅探**：`_sniff_new_videos_job` 定时用 `fetch_author_aweme_count` 检查每个监控作者的 aweme_count；若比库存大，则把该作者的 `last_check_at` 置空，促使下次 `_monitor_job` 立刻做一次完整检查。
- **完整检查**：`_monitor_job` 遍历需要检查的监控作者，对每人执行 `_check_author(db, author)`。

### 7.2 _check_author 内对新作品的处理

- 拉取作者最近作品（如 max_pages=2），`upsert_video_ssot` 更新/插入 `Video`，并记录 metrics snapshot；
- **新作品**：本次拉取中首次出现的 aweme_id 视为新作品；会发「新作品上线」通知。
- **新作品推荐**：若有新作品，则调用 `_inject_new_work_recommendations(db, new_videos, author)`：
  - 若视频尚未拉取评论：先 `fetch_and_store_comments(db, video)` 并 flush，再查评论；
  - 用需求画像的 conversion_keywords 与三维阈值，对每条新视频做 **三维快速评分**（compute_all_dimension_scores + determine_qualified_dimensions）；
  - **仅当至少一个维度达标** 时才为该视频创建 `Recommendation`，source=`"new_work"`，并写入 composite_score（取三维最高分）、qualified_dimensions、各维 fast_score 等。
- **全量需求评分**：若有新作品，还会调用 `_inject_demand_scoring(db, all_video_ids, source="author/...")`，内部即 `create_recommendations_from_quality`，只对 DB 中已满足 `is_quality_work=True` 的视频写入/更新 Recommendation（多为历史已被 LLM 评价过的作品），不重复做 LLM。

### 7.3 今日新作品补录（Backfill）

- **_backfill_new_work_recommendations_job**：针对「有 author_id 且发布时间在今日（北京时 0 点起）的 Video」，若尚未存在同 demand_profile、source=new_work 的 Recommendation：
  - 同样先按需 `fetch_and_store_comments`，再三维快速评分，达标则写入 Recommendation（source=new_work）。
- **作用**：避免因任务延迟或重启导致「今日新作品」漏进推荐池。

---

## 八、推荐列表的组成与展示

- **API**：`GET /api/demand-profiles/recommendations/pending`（list_pending_recommendations）。
- **数据**：`Recommendation` 表，`status = "pending"`，关联 `Video`、`Author`；可按 source、min_score 过滤，按 composite_score、created_at 排序。
- **推荐来源（source）**：
  1. **quality**：来自 `create_recommendations_from_quality`，即经过 LLM 评价且 `Video.is_quality_work=True` 的作品（搜索漏斗、手动评价、周期作者复评、监控时全量 demand scoring 都会写入或更新这类）；
  2. **new_work**：监控作者的新作品，仅经三维快速评分达标即入池，未必须经过 LLM。
- **前端**：驾驶舱「推荐」Tab 展示上述 pending 列表，可按三维标签、分数、来源筛选与排序；审核后更新 Recommendation.status。

---

## 九、优质作品与优质作者的判定标准（当前实现）

### 9.1 优质作品

- **漏斗/手动/周期复评路径**：  
  - LLM 给出 content_type、content_score、相关性与原因；  
  - 结合需求画像的 content_quality_baseline、各类型 effect 阈值，以及 **三维快速分与 determine_qualified_dimensions**，任一维度达标即可置 `is_quality_work=True`；  
  - 写入 Video 的 content_score、effect_metric、三维分、qualified_dimensions 等。
- **新作品路径**：  
  - 不做 LLM，仅用 **三维快速分 + 需求画像三维阈值**；  
  - 任一维度达标即创建 Recommendation(source=new_work)，并标记 is_quality_work=True。

### 9.2 优质作者（DiscoveredAuthor 侧）

- **漏斗入选**：`auto_selected=True`，且具备 `funnel_score`（作者在当次搜索结果中的加权互动排名）。
- **三维画像**：在任意一次 `batch_evaluate_works` 后，`_persist_author_stats` 会更新：
  - marketing_score / ip_score / traffic_score（作者维度平均）；
  - best_dimension、qualified_dimensions（作者级）；
  - marketing_quality_ratio、ip_quality_ratio、traffic_quality_ratio（达标作品占比）；
  - quality_work_count、quality_work_ratio、quality_evaluated_at。
- **通知用「优质作者」**：在 _author_demand_match_job 中，若作者任一三维分 ≥ 需求画像对应阈值，则发「发现优质对标作者」类通知。

---

## 十、关键配置（DemandProfile / 设置）

- **漏斗**：analysis_top_percent、min_analysis_count、max_analysis_count、analysis_window_days。
- **三维**：enable_marketing_dimension、enable_ip_dimension、enable_traffic_dimension；marketing_fast_threshold、ip_fast_threshold、traffic_fast_threshold；conversion_keywords（营销维快速分）；llm_deep_eval_top_percent（若后续做「仅 top% 进 LLM」可在此扩展）。
- **质量基线**：content_quality_baseline；legacy 下还有 marketing_intent_baseline、ip_stickiness_baseline、traffic_engagement_baseline。
- **评论与数据**：评论在漏斗/手动评价/新作品推荐前会按需拉取并回写，保证「作品优先获取评论、数据及时回写」；空拉取不标记 comments_fetched_at，避免「已获取却无评论」的误展示。

---

## 十一、可打磨的细节方向（供后续迭代）

1. **作者入选条件**：当前仅「搜索当次的作者 Top N%」；是否要加入跨关键词、跨时间多次出现的加分，或与需求画像关键词匹配。
2. **作品入选条件**：第二层目前仅「窗口期 + 互动 Top N%」；是否要加去重、去已推荐、按需求关键词预筛。
3. **三维阈值与权重**：阈值是否按行业/需求画像区分；是否支持「加权综合分」而不只是「任一维度达标」。
4. **周期复评策略**：复评周期（7 天）、人数上限（20）、是否按作者活跃度或三维趋势调整频率。
5. **new_work 与 quality 的融合**：新作品仅快速分入池，是否在展示或排序上区分「待 LLM 深评」与「已 LLM 深评」，或对高潜力 new_work 自动触发一次 LLM。
6. **评论与数据一致性**：已保证漏斗/新作品路径在评价前拉评论；可再检查其它写入 Recommendation 的路径是否都满足「有评论再标记、无评论不标已获取」。

以上为当前系统内「洞察优质作品」与「洞察优质作者」的完整逻辑说明，便于你在此基础上逐条打磨细节。
