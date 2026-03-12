# Safe Bug Fix — Skill + Rule 实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 douyin-monitor 项目创建 Bug Fix Skill（五阶段修复流程）+ Project Rule（项目常驻安全约束），解决 AI 过度修改、破坏现有功能、不理解调用链等 6 大痛点。

**Architecture:** 两个独立文件协作——Skill 定义"怎么修"的流程（REPRODUCE → TRACE → SCOPE → FIX → VERIFY），Rule 定义"什么不能碰"的约束（红线保护、前后端同步、数据库安全）。Rule 自动生效提供常驻护栏，Skill 在 bug 修复场景激活提供结构化流程。

**Tech Stack:** Cursor Skill (SKILL.md)、Cursor Rule (.mdc)、Markdown

---

### Task 1: 创建 Bug Fix Skill 目录

**Files:**
- Create: `~/.cursor/skills/safe-bugfix/SKILL.md`

**Step 1: 创建目录**

```bash
mkdir -p ~/.cursor/skills/safe-bugfix
```

**Step 2: 编写 SKILL.md**

创建 `~/.cursor/skills/safe-bugfix/SKILL.md`，内容要求：

- frontmatter: name=safe-bugfix, description 包含触发词（bug、报错、异常、fix、修复、crash、error）
- 五阶段流程：REPRODUCE → TRACE → SCOPE → FIX → VERIFY
- REPRODUCE 阶段：读报错/日志，确认能复现才继续
- TRACE 阶段：从报错点向上追溯调用链，使用 Grep/SemanticSearch
- SCOPE 阶段：输出影响范围清单模板，强制等待用户确认
- FIX 阶段：严格按确认范围修改，附带理由
- VERIFY 阶段：linter + 相邻功能 + 接口一致性检查
- 特殊场景：找不到根因（3 轮上限）、范围超出预期（二次确认）
- 引用 systematic-debugging 和 verification-before-completion 技能
- 总行数控制在 500 行以内

**Step 3: 验证 Skill 文件**

```bash
wc -l ~/.cursor/skills/safe-bugfix/SKILL.md
# 预期：< 500 行
head -5 ~/.cursor/skills/safe-bugfix/SKILL.md
# 预期：YAML frontmatter 正确
```

**Step 4: Commit**

此文件在用户 home 目录，不属于项目 git 仓库，无需 commit。

---

### Task 2: 创建 Project Rule 文件

**Files:**
- Create: `.cursor/rules/douyin-monitor.mdc`

**Step 1: 创建目录**

```bash
mkdir -p .cursor/rules
```

**Step 2: 编写 douyin-monitor.mdc**

创建 `.cursor/rules/douyin-monitor.mdc`，内容要求：

- frontmatter: description 描述项目约束, alwaysApply=true
- 板块 1：项目架构声明（三层后端 + 前端结构 + 数据库 + 调度器）
- 板块 2：红线区域（crawler.py, cookie_pool_service.py, llm_service.py）及其下游依赖
- 板块 3：前后端同步规则（API 变更 → 检查 api.ts，Model 变更 → 检查前端展示）
- 板块 4：数据库安全（新字段要 default/nullable，删字段要警告）
- 板块 5：修改范围控制（≤5 文件正常，>5 需确认，禁止顺便重构）
- 总行数控制在 50 行左右（Rule 要求简洁）

**Step 3: 验证 Rule 文件**

```bash
wc -l .cursor/rules/douyin-monitor.mdc
# 预期：< 100 行
head -5 .cursor/rules/douyin-monitor.mdc
# 预期：frontmatter 正确，alwaysApply: true
```

**Step 4: Commit**

```bash
git add .cursor/rules/douyin-monitor.mdc docs/plans/
git commit -m "feat: add safe-bugfix skill and project rule for douyin-monitor"
```
