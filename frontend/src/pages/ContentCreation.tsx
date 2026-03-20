import { useState, useCallback, useRef } from "react"
import { useQuery } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { consumeSSE } from "@/lib/sse"
import { toast } from "sonner"
import { TopBar } from "@/components/creation/TopBar"
import { SessionSidebar } from "@/components/creation/SessionSidebar"
import { ChatMessageList } from "@/components/creation/ChatMessageList"
import { ChatInput } from "@/components/creation/ChatInput"
import type { ChatMessageData } from "@/components/creation/ChatMessage"
import { PromptModuleEditor } from "@/components/creation/PromptModuleEditor"
import { SourceMaterialDialog } from "@/components/creation/SourceMaterialDialog"

interface ImageAttachment {
  data: string
  name: string
}

function getSavedModelSlots(): string[] {
  try {
    const saved = localStorage.getItem("cc_default_models")
    if (saved) {
      const parsed = JSON.parse(saved)
      if (Array.isArray(parsed) && parsed.length > 0) return parsed
    }
  } catch {}
  const single = localStorage.getItem("cc_default_model")
  return single ? [single] : ["default"]
}

export default function ContentCreation() {

  // ── 会话状态 ──
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [messages, setMessages] = useState<ChatMessageData[]>([])
  const [isStreaming, setIsStreaming] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  // ── 提示词 ──
  const [selectedPromptId, setSelectedPromptId] = useState<number | null>(null)
  const { data: promptsData } = useQuery({
    queryKey: ["creation-prompts"],
    queryFn: creationApi.listPrompts,
  })
  const prompts: any[] = promptsData?.items ?? promptsData ?? []
  const effectivePromptId = selectedPromptId

  // ── 输入框工具栏配置 ──
  const [wordCount, setWordCount] = useState(() => Number(localStorage.getItem("cc_word_count") ?? "150") || 150)
  const [versionCount, setVersionCount] = useState(1)
  const [defaultModelSlot, setDefaultModelSlot] = useState(() => localStorage.getItem("cc_default_model") || "default")
  const [modelSlots, setModelSlots] = useState<string[]>(getSavedModelSlots)
  const [contextTurns, setContextTurns] = useState(4)

  // 兼容：单模型slot取第一个
  const modelSlot = modelSlots[0] || "default"

  // ── UI ──
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [moduleEditorOpen, setModuleEditorOpen] = useState(false)
  const [creationDialogOpen, setCreationDialogOpen] = useState(false)
  const [hasExtractedSource, setHasExtractedSource] = useState(false)

  // ── 会话列表 ──
  const { data: sessionsData, refetch: refetchSessions } = useQuery({
    queryKey: ["chat-sessions"],
    queryFn: () => creationApi.listChatSessions(),
  })
  const sessions: any[] = sessionsData?.items ?? sessionsData ?? []

  // ── 当前会话标题 ──
  const currentSession = sessions.find((s: any) => s.id === sessionId)
  const sessionTitle = currentSession?.title || "新对话"

  // ── 提示词变更时应用默认值 ──
  const handlePromptChange = useCallback((id: number) => {
    setSelectedPromptId(id)
    const p = prompts.find((t: any) => t.id === id)
    if (p) {
      if (p.default_version_count) setVersionCount(p.default_version_count)
      setCreationDialogOpen(true)
    }
  }, [prompts])

  // ── 清除提示词（回到对话模式）──
  const handlePromptClear = useCallback(() => {
    setSelectedPromptId(null)
  }, [])

  // ── 字数变更（用户手动）：写入 localStorage 作为原创默认值 ──
  const handleWordCountChange = useCallback((v: number) => {
    setWordCount(v)
    localStorage.setItem("cc_word_count", String(v))
  }, [])

  // ── 素材弹窗用 ──
  const selectedPromptName = prompts.find((p: any) => p.id === selectedPromptId)?.name

  // ── 确保会话存在 ──
  const ensureSession = useCallback(async (): Promise<number | null> => {
    if (sessionId) return sessionId
    try {
      const res = await creationApi.createChatSession({
        template_id: effectivePromptId,
        model_slot: modelSlot,
        context_turns: contextTurns,
      })
      const id = res.id ?? res.session_id
      setSessionId(id)
      refetchSessions()
      return id
    } catch (e: any) {
      toast.error(e.message || "创建对话失败")
      return null
    }
  }, [sessionId, effectivePromptId, modelSlot, contextTurns, refetchSessions])

  // ── 加载会话消息 ──
  const loadSession = useCallback(async (sid: number) => {
    setSessionId(sid)
    setMessages([])
    try {
      const data = await creationApi.getChatSession(sid)
      if (data.messages) {
        setMessages(data.messages.map((m: any) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          attachments: m.attachments,
          token_count: m.token_count,
          metadata: m.metadata,
          created_at: m.created_at,
        })))
      }
      if (data.session) {
        setModelSlots(getSavedModelSlots())
        setContextTurns(data.session.context_turns || 4)
        if (data.session.template_id) {
          setSelectedPromptId(data.session.template_id)
        }
      }
    } catch (e: any) {
      toast.error("加载会话失败")
    }
  }, [])

  // ── 新建会话 ──
  const handleNewSession = useCallback(async () => {
    try {
      const slots = getSavedModelSlots()
      const res = await creationApi.createChatSession({
        model_slot: slots[0] || "default",
        context_turns: contextTurns,
      })
      const id = res.id ?? res.session_id
      setSessionId(id)
      setMessages([])
      setHasExtractedSource(false)
      setSelectedPromptId(null)
      setModelSlots(slots)
      setVersionCount(1)
      setWordCount(0)
      refetchSessions()
    } catch {
      toast.error("创建对话失败")
    }
  }, [contextTurns, refetchSessions])

  // ── 删除会话 ──
  const handleDeleteSession = useCallback(async (sid: number) => {
    try {
      await creationApi.deleteChatSession(sid)
      if (sessionId === sid) {
        setSessionId(null)
        setMessages([])
      }
      refetchSessions()
    } catch (e: any) {
      toast.error("删除会话失败")
    }
  }, [sessionId, refetchSessions])

  // ── 更新会话标题 ──
  const handleTitleChange = useCallback(async (title: string) => {
    if (!sessionId) return
    try {
      await creationApi.updateChatSession(sessionId, { title })
      refetchSessions()
    } catch {}
  }, [sessionId, refetchSessions])

  // ── 更新模型/上下文 ──
  const handleModelSlotsChange = useCallback(async (slots: string[]) => {
    setModelSlots(slots)
    // 所有勾选的模型都是默认
    const firstSlot = slots[0] || "default"
    setDefaultModelSlot(firstSlot)
    localStorage.setItem("cc_default_model", firstSlot)
    localStorage.setItem("cc_default_models", JSON.stringify(slots))
    if (sessionId) {
      try { await creationApi.updateChatSession(sessionId, { model_slot: firstSlot }) } catch {}
    }
  }, [sessionId])

  const handleContextTurnsChange = useCallback(async (turns: number) => {
    setContextTurns(turns)
    if (sessionId) {
      try { await creationApi.updateChatSession(sessionId, { context_turns: turns }) } catch {}
    }
  }, [sessionId])

  // ── 模型列表 ──
  const { data: modelsData } = useQuery({
    queryKey: ["creation-models"],
    queryFn: creationApi.getModels,
  })
  const models = Array.isArray(modelsData) && modelsData.length > 0 ? modelsData : []

  // ── 提取文案回调（保存为source_text消息） ──
  const handleSourceExtracted = useCallback(async (text: string, platform?: string) => {
    setHasExtractedSource(true)

    // 复用当前会话，没有才新建（不允许系统自动创建新对话）
    let sid = sessionId
    if (!sid) {
      try {
        const res = await creationApi.createChatSession({
          model_slot: defaultModelSlot,
          context_turns: contextTurns,
        })
        sid = res.id ?? res.session_id
        setSessionId(sid)
        refetchSessions()
      } catch (e: any) {
        toast.error(e.message || "创建对话失败")
        return
      }
    }
    if (!sid) return

    const wordLen = text.replace(/\s/g, "").length
    const sourceMsg: ChatMessageData = {
      role: "user",
      content: text,
      metadata: { type: "source_text", platform, word_count: wordLen },
    }
    setMessages((prev) => [...prev, sourceMsg])
    if (wordLen > 0) setWordCount(Math.round(wordLen / 10) * 10)

    // 保存到后端
    try {
      const res = await fetch(`/api/creation/chat/sessions/${sid}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          content: text,
          model_slot: defaultModelSlot,
          source_text_meta: { type: "source_text", platform, word_count: wordLen },
        }),
      })
      const data = await res.json()
      if (data.id) {
        setMessages((prev) => {
          const updated = [...prev]
          const lastIdx = updated.length - 1
          if (updated[lastIdx]?.metadata?.type === "source_text" && !updated[lastIdx].id) {
            updated[lastIdx] = { ...updated[lastIdx], id: data.id }
          }
          return updated
        })
      }
    } catch {}
  }, [sessionId, contextTurns, defaultModelSlot, refetchSessions])

  // ── 统一提交（合并发送+生成） ──
  const handleSubmit = useCallback(async (params: {
    text: string
    sourceText?: string
    attachments?: ImageAttachment[]
    isGenerate: boolean
    generateConfig?: { wordCount?: number; versionCount?: number; templateId?: number | null }
  }) => {
    const { text, sourceText, attachments: imageAttachments, isGenerate, generateConfig } = params
    // 优先使用直接传入的 generateConfig，避免 React state 闭包导致值过期
    const effectiveWordCount = generateConfig?.wordCount ?? wordCount
    const effectiveVersionCount = generateConfig?.versionCount ?? versionCount
    const effectiveTemplateId = generateConfig?.templateId !== undefined ? generateConfig.templateId : effectivePromptId
    // 判断当前提示词是否需要原文（非原创模式）
    const currentPrompt = prompts.find((p: any) => p.id === effectiveTemplateId)
    const needsSource = currentPrompt?.requires_source ?? false
    // 原创模式：不传 source_text；非原创模式：取提取的原文
    const effectiveSourceText = needsSource
      ? (sourceText || messages.find(m => (m.metadata as any)?.type === "source_text")?.content || "")
      : ""

    if (modelSlots.length > 1) {
      // 多模型对比路径（优先级最高）
      const sid = await ensureSession()
      if (!sid) return

      const attachments = imageAttachments?.map((img) => {
        const match = img.data.match(/^data:([^;]+);base64,(.+)$/)
        if (match) return { type: "image", media_type: match[1], data: match[2] }
        return { type: "image", media_type: "image/png", data: img.data }
      })

      const userContent = isGenerate ? (text || (sourceText ? "创作文案" : "生成文案")) : text
      const userMsg: ChatMessageData = {
        role: "user", content: userContent, attachments,
        status: "sending",
        _retryParams: { text: params.text, sourceText: params.sourceText, attachments: params.attachments, isGenerate: params.isGenerate, generateConfig: params.generateConfig },
      }
      setMessages((prev) => [...prev, userMsg])
      setSelectedPromptId(null)
      setIsStreaming(true)

      const controller = new AbortController()
      abortRef.current = controller

      const body: any = { content: userContent, model_slot: modelSlot, model_slots: modelSlots, attachments }
      if (isGenerate) {
        body.generate_params = {
          template_id: effectiveTemplateId,
          word_count: effectiveWordCount,
          version_count: 1, // 多模型时每个模型只生成1个版本
          topic: text || "",
          source_text: effectiveSourceText,
        }
      }

      try {
        const res = await fetch(`/api/creation/chat/sessions/${sid}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
          signal: controller.signal,
        })

        await consumeSSE(
          res,
          (event, data) => {
            if (event === "user_message") {
              setMessages((prev) => {
                const updated = [...prev]
                for (let i = updated.length - 1; i >= 0; i--) {
                  if (updated[i].role === "user" && !updated[i].id) {
                    updated[i] = { ...updated[i], id: data.id, status: undefined, _retryParams: undefined }
                    break
                  }
                }
                return updated
              })
              refetchSessions()
            } else if (event === "model_start") {
              setMessages((prev) => [...prev, {
                role: "assistant",
                content: "",
                metadata: { type: "chat", model_name: data.model_name, compare_group_id: data.compare_group_id, slot: data.slot },
              }])
            } else if (event === "token") {
              setMessages((prev) => {
                const updated = [...prev]
                for (let i = updated.length - 1; i >= 0; i--) {
                  const m = updated[i]
                  if (m.role === "assistant" && (m.metadata as any)?.slot === data.slot) {
                    updated[i] = { ...m, content: m.content + (data.text ?? "") }
                    break
                  }
                }
                return updated
              })
            } else if (event === "model_done") {
              setMessages((prev) => {
                const updated = [...prev]
                for (let i = updated.length - 1; i >= 0; i--) {
                  const m = updated[i]
                  if (m.role === "assistant" && (m.metadata as any)?.slot === data.slot) {
                    updated[i] = {
                      ...m,
                      id: data.message_id,
                      content: data.content,
                      token_count: data.token_count,
                      metadata: {
                        ...m.metadata,
                        token_count: data.token_count,
                        debug_context: data.debug_context,
                        debug_request: data.debug_request,
                        debug_response: data.debug_response,
                      },
                    }
                    break
                  }
                }
                return updated
              })
            } else if (event === "done") {
              setIsStreaming(false)
              setModelSlots(getSavedModelSlots())
              setVersionCount(1)
              setWordCount(0)
              refetchSessions()
            } else if (event === "error" || event === "model_error") {
              toast.error(data.message ?? "发送失败")
              setMessages((prev) => {
                const updated = [...prev]
                for (let i = updated.length - 1; i >= 0; i--) {
                  if (updated[i].role === "user" && updated[i].status === "sending") {
                    updated[i] = { ...updated[i], status: "failed" }
                    break
                  }
                }
                return updated
              })
              setIsStreaming(false)
            }
          },
          () => setIsStreaming(false),
          (err) => {
            toast.error(err)
            setMessages((prev) => {
              const updated = [...prev]
              for (let i = updated.length - 1; i >= 0; i--) {
                if (updated[i].role === "user" && updated[i].status === "sending") {
                  updated[i] = { ...updated[i], status: "failed" }
                  break
                }
              }
              return updated
            })
            setIsStreaming(false)
          },
        )
      } catch (e: any) {
        if (e.name !== "AbortError") toast.error(e.message || "发送失败")
        setMessages((prev) => {
          const updated = [...prev]
          for (let i = updated.length - 1; i >= 0; i--) {
            if (updated[i].role === "user" && updated[i].status === "sending") {
              updated[i] = { ...updated[i], status: "failed" }
              break
            }
          }
          return updated
        })
        setIsStreaming(false)
      }
    } else if (isGenerate) {
      const sid = await ensureSession()
      if (!sid) return

      const userContent = text || (sourceText ? "创作文案" : "生成文案")
      const userMsg: ChatMessageData = {
        role: "user", content: userContent,
        status: "sending",
        _retryParams: { text: params.text, sourceText: params.sourceText, attachments: params.attachments, isGenerate: params.isGenerate, generateConfig: params.generateConfig },
      }
      setMessages((prev) => [...prev, userMsg])
      setSelectedPromptId(null)
      setIsStreaming(true)

      const controller = new AbortController()
      abortRef.current = controller

      const generateParams: any = {
        template_id: effectiveTemplateId,
        word_count: effectiveWordCount,
        version_count: effectiveVersionCount,
        topic: text || "",
        source_text: effectiveSourceText,
      }

      try {
        const res = await fetch(`/api/creation/chat/sessions/${sid}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            content: userContent,
            model_slot: modelSlot,
            generate_params: generateParams,
          }),
          signal: controller.signal,
        })

        await consumeSSE(
          res,
          (event, data) => {
            if (event === "user_message") {
              setMessages((prev) => {
                const updated = [...prev]
                for (let i = updated.length - 1; i >= 0; i--) {
                  if (updated[i].role === "user" && !updated[i].id) {
                    updated[i] = { ...updated[i], id: data.id, status: undefined, _retryParams: undefined }
                    break
                  }
                }
                return updated
              })
              refetchSessions()
            } else if (event === "version_start") {
              setMessages((prev) => [...prev, {
                role: "assistant",
                content: "",
                metadata: {
                  type: "generate",
                  generate_group_id: data.generate_group_id,
                  version_index: data.version_index,
                  version_total: data.version_total,
                },
              }])
            } else if (event === "token") {
              setMessages((prev) => {
                const updated = [...prev]
                const last = updated[updated.length - 1]
                if (last?.role === "assistant") {
                  updated[updated.length - 1] = { ...last, content: last.content + (data.text ?? "") }
                }
                return updated
              })
            } else if (event === "version_done") {
              setMessages((prev) => {
                const updated = [...prev]
                const last = updated[updated.length - 1]
                if (last?.role === "assistant") {
                  updated[updated.length - 1] = {
                    ...last,
                    id: data.message_id,
                    content: data.content,
                    token_count: data.token_count,
                    metadata: {
                      ...last.metadata,
                      token_count: data.token_count,
                      word_count: data.word_count,
                      model_name: data.model_name,
                      debug_context: data.debug_context,
                      debug_request: data.debug_request,
                      debug_response: data.debug_response,
                    },
                  }
                }
                return updated
              })
            } else if (event === "done") {
              setIsStreaming(false)
              setModelSlots(getSavedModelSlots())
              setVersionCount(1)
              setWordCount(0)
              refetchSessions()
            } else if (event === "error") {
              toast.error(data.message ?? "生成失败")
              setMessages((prev) => {
                const updated = [...prev]
                for (let i = updated.length - 1; i >= 0; i--) {
                  if (updated[i].role === "user" && updated[i].status === "sending") {
                    updated[i] = { ...updated[i], status: "failed" }
                    break
                  }
                }
                return updated
              })
              setIsStreaming(false)
            }
          },
          () => setIsStreaming(false),
          (err) => {
            toast.error(err)
            setMessages((prev) => {
              const updated = [...prev]
              for (let i = updated.length - 1; i >= 0; i--) {
                if (updated[i].role === "user" && updated[i].status === "sending") {
                  updated[i] = { ...updated[i], status: "failed" }
                  break
                }
              }
              return updated
            })
            setIsStreaming(false)
          },
        )
      } catch (e: any) {
        if (e.name !== "AbortError") toast.error(e.message || "生成失败")
        setMessages((prev) => {
          const updated = [...prev]
          for (let i = updated.length - 1; i >= 0; i--) {
            if (updated[i].role === "user" && updated[i].status === "sending") {
              updated[i] = { ...updated[i], status: "failed" }
              break
            }
          }
          return updated
        })
        setIsStreaming(false)
      }
    } else {
      // 普通对话路径（单模型）
      const sid = await ensureSession()
      if (!sid) return

      const attachments = imageAttachments?.map((img) => {
        const match = img.data.match(/^data:([^;]+);base64,(.+)$/)
        if (match) return { type: "image", media_type: match[1], data: match[2] }
        return { type: "image", media_type: "image/png", data: img.data }
      })

      const userMsg: ChatMessageData = {
        role: "user", content: text, attachments,
        status: "sending",
        _retryParams: { text: params.text, sourceText: params.sourceText, attachments: params.attachments, isGenerate: params.isGenerate, generateConfig: params.generateConfig },
      }
      const assistantMsg: ChatMessageData = { role: "assistant", content: "" }
      setMessages((prev) => [...prev, userMsg, assistantMsg])
      setSelectedPromptId(null)
      setIsStreaming(true)

      const controller = new AbortController()
      abortRef.current = controller

      try {
        const res = await fetch(`/api/creation/chat/sessions/${sid}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ content: text, model_slot: modelSlot, attachments }),
          signal: controller.signal,
        })

        await consumeSSE(
          res,
          (event, data) => {
            if (event === "token") {
              setMessages((prev) => {
                const updated = [...prev]
                const last = updated[updated.length - 1]
                if (last?.role === "assistant") {
                  updated[updated.length - 1] = { ...last, content: last.content + (data.text ?? "") }
                }
                return updated
              })
            } else if (event === "done") {
              setMessages((prev) => {
                const updated = [...prev]
                const last = updated[updated.length - 1]
                if (last?.role === "assistant" && data.message_id) {
                  updated[updated.length - 1] = {
                    ...last,
                    id: data.message_id,
                    token_count: data.token_count,
                    metadata: {
                      type: "chat",
                      token_count: data.token_count,
                      model_name: data.model_name,
                      debug_context: data.debug_context,
                      debug_request: data.debug_request,
                      debug_response: data.debug_response,
                    },
                  }
                }
                return updated
              })
              setIsStreaming(false)
              refetchSessions()
            } else if (event === "user_message") {
              setMessages((prev) => {
                const updated = [...prev]
                const userIdx = updated.length - 2
                if (userIdx >= 0 && updated[userIdx]?.role === "user") {
                  updated[userIdx] = { ...updated[userIdx], id: data.id, status: undefined, _retryParams: undefined }
                }
                return updated
              })
              refetchSessions()
            } else if (event === "error") {
              toast.error(data.message ?? "发送失败")
              setMessages((prev) => {
                const updated = prev.filter((m) => !(m.role === "assistant" && !m.id && !m.content))
                for (let i = updated.length - 1; i >= 0; i--) {
                  if (updated[i].role === "user" && updated[i].status === "sending") {
                    updated[i] = { ...updated[i], status: "failed" }
                    break
                  }
                }
                return updated
              })
              setIsStreaming(false)
            }
          },
          () => setIsStreaming(false),
          (err) => {
            toast.error(err)
            setMessages((prev) => {
              const updated = prev.filter((m) => !(m.role === "assistant" && !m.id && !m.content))
              for (let i = updated.length - 1; i >= 0; i--) {
                if (updated[i].role === "user" && updated[i].status === "sending") {
                  updated[i] = { ...updated[i], status: "failed" }
                  break
                }
              }
              return updated
            })
            setIsStreaming(false)
          },
        )
      } catch (e: any) {
        if (e.name !== "AbortError") toast.error(e.message || "发送失败")
        setMessages((prev) => {
          const updated = prev.filter((m) => !(m.role === "assistant" && !m.id && !m.content))
          for (let i = updated.length - 1; i >= 0; i--) {
            if (updated[i].role === "user" && updated[i].status === "sending") {
              updated[i] = { ...updated[i], status: "failed" }
              break
            }
          }
          return updated
        })
        setIsStreaming(false)
      }
    }
  }, [ensureSession, effectivePromptId, wordCount, versionCount, modelSlot, modelSlots, messages, prompts, refetchSessions])

  // ── 创作弹窗回调（统一素材+配置） ──
  const handleCreationDialogConfirm = useCallback((result: {
    sourceText?: string
    sourceMeta?: { platform?: string; filename?: string }
    config: { topic: string; wordCount: number; versionCount: number }
  }) => {
    setCreationDialogOpen(false)
    const { sourceText, sourceMeta, config } = result
    setWordCount(config.wordCount)
    setVersionCount(config.versionCount)
    localStorage.setItem("cc_word_count", String(config.wordCount))
    if (sourceText) {
      handleSourceExtracted(sourceText, sourceMeta?.platform)
    }
    // 直接通过 generateConfig 传递参数，避免 React state 闭包导致值过期
    setTimeout(() => {
      handleSubmit({
        text: config.topic,
        isGenerate: true,
        generateConfig: {
          wordCount: config.wordCount,
          versionCount: config.versionCount,
        },
      })
    }, 0)
  }, [handleSourceExtracted, handleSubmit])

  const handleCreationDialogCancel = useCallback(() => {
    setCreationDialogOpen(false)
    setSelectedPromptId(null)
  }, [])

  // ── 重发失败消息 ──
  const handleRetry = useCallback((message: ChatMessageData) => {
    setMessages((prev) => prev.filter((m) => m !== message))
    if (message._retryParams) {
      handleSubmit(message._retryParams)
    }
  }, [handleSubmit])

  // ── 删除消息 ──
  const handleDeleteMessage = useCallback(async (messageId: number) => {
    if (!sessionId) return
    try {
      await creationApi.deleteMessage(sessionId, messageId)
      setMessages((prev) => prev.filter((m) => m.id !== messageId))
    } catch {
      toast.error("删除失败")
    }
  }, [sessionId])

  // ── 编辑消息 ──
  const handleEditMessage = useCallback(async (messageId: number, newContent: string) => {
    if (!sessionId) return
    try {
      await fetch(`/api/creation/chat/sessions/${sessionId}/messages/${messageId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: newContent }),
      })
      setMessages((prev) => prev.map((m) => m.id === messageId ? { ...m, content: newContent } : m))
    } catch {
      toast.error("编辑失败")
    }
  }, [sessionId])

  // ── 入库 ──
  const handleToLibrary = useCallback(async (messageId: number) => {
    if (!sessionId) return
    try {
      // 默认入第一个分类
      const cats = await creationApi.listContentCategories()
      const catList = cats?.items ?? cats ?? []
      if (catList.length === 0) {
        toast.error("请先创建文案分类")
        return
      }
      await creationApi.messageToLibrary(sessionId, messageId, { category_id: catList[0].id })
      toast.success("已加入文案库")
    } catch {
      toast.error("入库失败")
    }
  }, [sessionId])

  // ── 重新提取（删除当前source_text消息） ──
  const handleReExtract = useCallback(async (messageId: number) => {
    if (!sessionId) return
    try {
      await creationApi.deleteMessage(sessionId, messageId)
      setMessages((prev) => prev.filter((m) => m.id !== messageId))
      toast.success("已删除，请重新提取文案")
    } catch {
      toast.error("删除失败")
    }
  }, [sessionId])
  const handleRegenerate = useCallback(async (messageId?: number) => {
    if (!sessionId || !messageId) return
    setIsStreaming(true)

    // 检查目标消息前面的用户消息，判断是否是 generate 类型
    let generateParams: Record<string, unknown> | null = null
    const targetIdx = messages.findIndex((m) => m.id === messageId)
    if (targetIdx > 0) {
      for (let i = targetIdx - 1; i >= 0; i--) {
        if (messages[i].role === "user") {
          const meta = messages[i].metadata
          if (meta?.type === "generate") {
            generateParams = {
              template_id: meta.template_id,
              word_count: meta.word_count || 0,
              version_count: meta.version_count || 1,
              topic: messages[i].content,
            }
          }
          break
        }
      }
    }

    try {
      const res = await fetch(
        `/api/creation/chat/sessions/${sessionId}/messages/${messageId}/regenerate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            model_slot: modelSlot,
            generate_params: generateParams,
          }),
        },
      )

      // 移除该消息及之后的所有消息
      setMessages((prev) => {
        const idx = prev.findIndex((m) => m.id === messageId)
        if (idx >= 0) return prev.slice(0, idx)
        return prev
      })

      await consumeSSE(
        res,
        (event, data) => {
          if (event === "token") {
            setMessages((prev) => {
              const updated = [...prev]
              const last = updated[updated.length - 1]
              if (last?.role === "assistant") {
                updated[updated.length - 1] = { ...last, content: last.content + (data.text ?? "") }
              }
              return updated
            })
          } else if (event === "version_start") {
            setMessages((prev) => [...prev, {
              role: "assistant" as const,
              content: "",
              metadata: {
                type: "generate" as const,
                generate_group_id: data.generate_group_id,
                version_index: data.version_index,
                version_total: data.version_total,
              },
            }])
          } else if (event === "version_done") {
            setMessages((prev) => {
              const updated = [...prev]
              const last = updated[updated.length - 1]
              if (last?.role === "assistant") {
                updated[updated.length - 1] = {
                  ...last,
                  id: data.message_id,
                  content: data.content,
                  token_count: data.token_count,
                  metadata: {
                    ...last.metadata,
                    token_count: data.token_count,
                    word_count: data.word_count,
                    model_name: data.model_name,
                    debug_context: data.debug_context,
                    debug_request: data.debug_request,
                    debug_response: data.debug_response,
                  },
                }
              }
              return updated
            })
          } else if (event === "status") {
            setMessages((prev) => [...prev, { role: "assistant" as const, content: "" }])
          } else if (event === "done") {
            if (data.message_id) {
              setMessages((prev) => {
                const updated = [...prev]
                const last = updated[updated.length - 1]
                if (last?.role === "assistant") {
                  updated[updated.length - 1] = {
                    ...last,
                    id: data.message_id,
                    token_count: data.token_count,
                    metadata: {
                      type: "chat" as const,
                      token_count: data.token_count,
                      model_name: data.model_name,
                      debug_context: data.debug_context,
                      debug_request: data.debug_request,
                      debug_response: data.debug_response,
                    },
                  }
                }
                return updated
              })
            }
            setIsStreaming(false)
            refetchSessions()
          } else if (event === "error") {
            toast.error(data.message ?? "重新生成失败")
            setIsStreaming(false)
          }
        },
        () => setIsStreaming(false),
        (err) => { toast.error(err); setIsStreaming(false) },
      )
    } catch (e: any) {
      if (e.name !== "AbortError") toast.error(e.message || "重新生成失败")
      setIsStreaming(false)
    }
  }, [sessionId, modelSlot, messages, refetchSessions])

  return (
    <div className="flex -m-6 -mb-10 h-[calc(100vh-3.5rem-1.75rem)] overflow-hidden">
      {/* 左侧：会话侧边栏 */}
      <SessionSidebar
        sessions={sessions}
        currentSessionId={sessionId}
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(!sidebarOpen)}
        onSelectSession={loadSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
      />

      {/* 右侧：主内容区 */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* 顶部工具栏 */}
        <TopBar
          sessionTitle={sessionTitle}
          onTitleChange={handleTitleChange}
          sidebarOpen={sidebarOpen}
          onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
        />

        {/* 消息列表 */}
        <ChatMessageList
          messages={messages}
          isStreaming={isStreaming}
          sessionId={sessionId ?? undefined}
          onRegenerate={handleRegenerate}
          onDelete={handleDeleteMessage}
          onToLibrary={handleToLibrary}
          onEditMessage={handleEditMessage}
          onReExtract={handleReExtract}
          onRetry={handleRetry}
        />

        {/* 输入区域 */}
        <ChatInput
          onSubmit={handleSubmit}
          disabled={isStreaming}
          prompts={prompts}
          selectedPromptId={effectivePromptId}
          onPromptChange={handlePromptChange}
          onPromptClear={handlePromptClear}
          modelSlots={modelSlots}
          onModelSlotsChange={handleModelSlotsChange}
          contextTurns={contextTurns}
          onContextTurnsChange={handleContextTurnsChange}
          models={models}
          onEditModules={() => setModuleEditorOpen(true)}
          onOpenSourceDialog={() => setCreationDialogOpen(true)}
          hasExtractedSource={hasExtractedSource}
        />
      </div>

      {/* 创作弹窗（素材+配置一体） */}
      <SourceMaterialDialog
        open={creationDialogOpen}
        promptName={selectedPromptName}
        requiresSource={prompts.find((p: any) => p.id === selectedPromptId)?.requires_source ?? false}
        defaultWordCount={wordCount}
        defaultVersionCount={versionCount}
        hideVersionCount={modelSlots.length > 1}
        onConfirm={handleCreationDialogConfirm}
        onCancel={handleCreationDialogCancel}
      />

      {/* 提示词编辑Sheet */}
      <PromptModuleEditor
        open={moduleEditorOpen}
        onClose={() => setModuleEditorOpen(false)}
        promptId={effectivePromptId}
        onPromptChange={handlePromptChange}
      />
    </div>
  )
}
