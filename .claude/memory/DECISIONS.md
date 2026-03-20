# 技术决策记录

## 2026-03-19: 企业画像动态字段
- 决策：固定schema（7个硬编码Column）→ 动态key-value表（CompanyProfileField）
- 原因：用户需要自定义字段（增删改排序），固定字段不够灵活
- 影响：company_profiles表废弃，新表company_profile_fields

## 2026-03-19: PostgreSQL ALTER TABLE独立事务
- 决策：每条ALTER TABLE在独立的`engine.begin()`中执行
- 原因：PG事务中一条语句失败会导致整个事务aborted，后续语句全部跳过
- 之前的坑：所有ALTER放在一个事务里，第一条已存在的列报错后，后面的新列全部没创建

## 2026-03-19: AI服务配置二级结构
- 决策：llm_providers从扁平列表改为供应商→模型二级结构
- 原因：同一供应商多个模型不需要重复填凭证，UI更清晰
- 结构：provider(id,name,protocol,api_key,base_url) → models(id,name,model,service_type)
- 兼容：model.id就是chat_sessions.model_slot，旧数据按api_key+base_url+protocol分组迁移
- 影响：config.py/settings.py/llm_streaming_service.py/api.ts/Settings.tsx/ModelSlotSelector.tsx/ChatInput.tsx

## 2026-03-19: 提示词管理面板三标签页
- 决策：提示词、文案库、企业画像集成到同一个Sheet的三个标签页
- 原因：这三者都是文案生成的配置，逻辑上属于一体

## 2026-03-19: 多模型并行对比
- 决策：asyncio.Queue + 多Task并发，SSE交错输出，前端grid并排显示
- 原因：用户需要同时对比不同模型的创作结果
- 限制：最多3个模型，超出截断
- 标识：compare_group_id区分对比组，model_name标识来源模型
- 影响：chat_service.py/creation.py/ContentCreation.tsx/ChatInput.tsx/ChatMessageList.tsx/ChatMessage.tsx
