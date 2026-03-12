# Safe Bug Fix — Skill + Rule 协作设计

**日期**: 2026-02-20
**项目**: 抖音智能化短视频生产运营系统 (douyin-monitor)
**方案**: Skill（Bug 修复流程） + Rule（项目常驻约束）

---

## 1. 问题背景

### 1.1 痛点

在本项目（48 个 service、31 个 model、24 个 API 路由、19 个前端页面）的日常 bug 修复中，AI 存在以下问题：

- **过度修改**：只需改 1 个文件却改了 5-10 个，引入新问题
- **破坏现有功能**：修了 A 却把正常的 B 弄坏了
- **不理解调用链**：没看上下游就动手，改了接口但调用方没更新
- **找不到根因**：反复尝试但定位不了，越改越乱
- **前后端不同步**：改了后端 API 但前端没跟上，或反过来
- **数据库迁移问题**：改了 model 但没处理现有数据兼容

### 1.2 成功标准

- AI 修 bug 前必须先复现问题
- 修复前必须输出影响范围清单，用户确认后才动手
- 涉及 API 变更时必须同时检查前后端
- 修复后必须验证相邻功能未受影响
- 红线模块（爬虫核心、LLM 服务）的修改需要特别谨慎

---

## 2. 方案设计

### 2.1 组件 A — Bug Fix Skill

**文件**: `~/.cursor/skills/safe-bugfix/SKILL.md`
**触发**: 用户描述 bug、报错、异常行为时自动激活

#### 五阶段流程

```
REPRODUCE → TRACE → SCOPE(用户确认) → FIX → VERIFY
```

**阶段 1: REPRODUCE（复现）**

- 阅读报错信息/日志/截图，理解 bug 表现
- 定位触发条件（哪个页面/API/操作触发）
- 前端 bug：检查控制台报错 + API 响应
- 后端 bug：检查日志 + traceback
- 硬性要求：**不能复现 = 不能修**，必须先确认问题存在

**阶段 2: TRACE（溯源）**

- 从报错点出发，向上追溯完整调用链
- 使用 Grep/SemanticSearch 找到所有相关代码路径
- 对于 API 变更：追溯前端 `lib/api.ts` 中的调用方
- 对于 Service 变更：追溯所有调用该 Service 的 API 和其他 Service
- 对于 Model 变更：追溯所有使用该字段的 Service 和 API
- 记录完整的调用链路径

**阶段 3: SCOPE（定界）— 需要用户确认**

输出影响范围清单：

```
📋 影响范围清单
━━━━━━━━━━━━━━
根因定位：[文件:行号] [问题描述]

将修改的文件：
  1. [文件路径] — [修改内容] — [修改理由]
  2. ...

受间接影响的模块：
  - [模块名] — [影响方式]

红线区域检查：
  - crawler.py: [是否涉及] [影响说明]
  - llm_service.py: [是否涉及] [影响说明]

前后端同步：
  - [是否需要同步修改前端/后端]

数据库影响：
  - [是否涉及 model 字段变更]
  - [兼容性处理方案]
```

**必须等用户明确确认后才进入下一阶段。**

**阶段 4: FIX（修复）**

- 严格按确认的范围修改，不超出范围
- 每个文件的修改附带理由
- API 变更时同步更新前端调用
- Model 字段变更时处理数据库兼容性（默认值/nullable）
- 不在修 bug 时"顺便重构"不相关代码

**阶段 5: VERIFY（验证）**

- 运行 linter 检查引入的语法错误
- 检查相邻功能是否受影响
- 验证前后端接口一致性（参数名、类型、路径）
- 如果修改了定时任务相关代码，确认调度逻辑未受影响
- 输出验证报告

#### 特殊场景处理

**找不到根因时**：
- 最多尝试 3 轮溯源
- 如果 3 轮后仍无法定位，停下来向用户报告已知信息
- 列出已排查的路径和排除的可能性
- 请求用户提供更多上下文（日志、操作步骤等）
- 绝对不能"猜测性修改"

**修复范围超出预期时**：
- 如果发现实际需要修改的文件超出 SCOPE 阶段确认的范围
- 立即停止，重新输出更新后的影响范围清单
- 等待用户二次确认

---

### 2.2 组件 B — Project Rule

**文件**: `.cursor/rules/douyin-monitor.mdc`
**生效方式**: 所有对话自动生效

#### 规则板块

**板块 1: 项目架构声明**

```
后端三层架构：
  API (backend/app/api/) → Service (backend/app/services/) → Model (backend/app/models/)

前端结构：
  Pages (frontend/src/pages/) → Components (frontend/src/components/) → API Client (frontend/src/lib/api.ts)

数据库：SQLite + WAL 模式，通过 backend/app/database.py 管理
定时任务：APScheduler，通过 backend/app/services/scheduler_service.py 管理
```

**板块 2: 红线区域保护**

```
🔴 红线模块 — 修改前必须列出所有下游依赖并获得用户确认：

1. backend/app/core/crawler.py
   - 角色：数据采集核心，所有博主和视频数据的唯一来源
   - 下游依赖：scheduler_service → author_service → video_service → viral_service ...
   - 约束：任何接口签名变更必须同步检查 scheduler_service.py 中的所有调用

2. backend/app/services/cookie_pool_service.py
   - 角色：Cookie 池管理，反爬虫基础设施
   - 约束：修改可能导致所有数据采集失败

3. backend/app/services/llm_service.py
   - 角色：多模型 LLM 基础服务（Fast/Standard/Advanced 三个槽位）
   - 下游依赖：10+ 个上层服务（content_classify_service, demand_scoring_service, viral_service 等）
   - 约束：任何接口签名变更必须同步检查所有调用方
```

**板块 3: 前后端同步规则**

```
强制同步检查触发条件：
1. 修改 backend/app/api/*.py 中的接口路径、参数、响应结构
   → 必须检查 frontend/src/lib/api.ts 中对应的调用
2. 修改 backend/app/models/*.py 中的字段
   → 必须检查前端是否有对应字段的展示/使用
3. 新增/删除 API 端点
   → 前端路由和 API 客户端必须同步更新
```

**板块 4: 数据库安全规则**

```
1. 新增 Model 字段：必须设置 server_default 或 nullable=True
2. 删除/重命名字段：必须警告用户现有数据受影响，提供迁移方案
3. database.py 的迁移逻辑（ALTER TABLE ADD COLUMN）必须保持向后兼容
4. 不允许删除表或清空数据，除非用户明确要求
```

**板块 5: 修改范围控制**

```
1. 单次修复 ≤ 5 个文件：正常进行
2. 单次修复 > 5 个文件：必须先输出影响范围清单，等待用户确认
3. 禁止在修 bug 时"顺便重构"不相关代码
4. 每个被修改的文件必须有明确的修改理由
5. 禁止在未告知用户的情况下修改 scheduler_service.py 的定时任务配置
```

---

## 3. 两个组件的协作关系

```
用户报告 bug
    ↓
Project Rule 自动生效（红线保护、架构约束始终在线）
    ↓
Bug Fix Skill 激活（五阶段流程启动）
    ↓
TRACE 阶段参考 Rule 中的架构声明理解调用链
    ↓
SCOPE 阶段参考 Rule 中的红线区域进行风险评估
    ↓
FIX 阶段受 Rule 中的前后端同步和数据库安全规则约束
    ↓
VERIFY 阶段按 Rule 中的修改范围控制进行回归检查
```

---

## 4. 文件清单

| 文件 | 类型 | 位置 |
|------|------|------|
| `SKILL.md` | Bug Fix Skill | `~/.cursor/skills/safe-bugfix/SKILL.md` |
| `douyin-monitor.mdc` | Project Rule | `.cursor/rules/douyin-monitor.mdc` |
