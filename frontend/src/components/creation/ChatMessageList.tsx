import { useEffect, useRef, useState, useMemo } from "react"
import { ChatMessage } from "./ChatMessage"
import type { ChatMessageData } from "./ChatMessage"

interface ChatMessageListProps {
  messages: ChatMessageData[]
  isStreaming: boolean
  sessionId?: number
  onRegenerate?: (messageId?: number) => void
  onDelete?: (messageId: number) => void
  onToLibrary?: (messageId: number) => void
  onEditMessage?: (messageId: number, newContent: string) => void
  onReExtract?: (messageId: number) => void
  onRetry?: (message: ChatMessageData) => void
}

interface GroupedMessages {
  type: "single" | "version_group" | "compare_group"
  messages: ChatMessageData[]
  groupId?: string
}

function groupMessages(messages: ChatMessageData[]): GroupedMessages[] {
  const groups: GroupedMessages[] = []
  const versionMap = new Map<string, ChatMessageData[]>()
  const compareMap = new Map<string, ChatMessageData[]>()

  for (let idx = 0; idx < messages.length; idx++) {
    const msg = messages[idx]
    const genGroupId = msg.metadata?.generate_group_id
    const cmpGroupId = msg.metadata?.compare_group_id

    // 多模型对比组
    if (cmpGroupId && msg.role === "assistant") {
      if (!compareMap.has(cmpGroupId)) {
        compareMap.set(cmpGroupId, [])
      }
      compareMap.get(cmpGroupId)!.push(msg)

      const next = messages[idx + 1]
      const nextCmpId = next?.metadata?.compare_group_id
      if (nextCmpId !== cmpGroupId) {
        const grpMsgs = compareMap.get(cmpGroupId)!
        groups.push({ type: "compare_group", messages: grpMsgs, groupId: cmpGroupId })
        compareMap.delete(cmpGroupId)
      }
      continue
    }

    // 多版本生成组
    if (genGroupId && msg.role === "assistant") {
      if (!versionMap.has(genGroupId)) {
        versionMap.set(genGroupId, [])
      }
      versionMap.get(genGroupId)!.push(msg)

      const next = messages[idx + 1]
      const nextGenId = next?.metadata?.generate_group_id
      if (nextGenId !== genGroupId) {
        const grpMsgs = versionMap.get(genGroupId)!
        if (grpMsgs.length > 1) {
          groups.push({ type: "version_group", messages: grpMsgs, groupId: genGroupId })
        } else {
          groups.push({ type: "single", messages: grpMsgs })
        }
        versionMap.delete(genGroupId)
      }
      continue
    }

    groups.push({ type: "single", messages: [msg] })
  }

  return groups
}

function VersionTabGroup({
  messages,
  isStreaming,
  sessionId,
  onRegenerate,
  onDelete,
  onToLibrary,
  onEditMessage,
}: {
  messages: ChatMessageData[]
  isStreaming: boolean
  sessionId?: number
  onRegenerate?: (messageId?: number) => void
  onDelete?: (messageId: number) => void
  onToLibrary?: (messageId: number) => void
  onEditMessage?: (messageId: number, newContent: string) => void
}) {
  const [activeTab, setActiveTab] = useState(0)
  const current = messages[activeTab]

  return (
    <div className="space-y-1">
      <div className="flex gap-0.5">
        {messages.map((_, i) => (
          <button
            key={i}
            onClick={() => setActiveTab(i)}
            className={`px-2.5 py-1 text-xs rounded-t transition-colors ${
              activeTab === i
                ? "bg-accent/50 text-foreground font-medium"
                : "text-muted-foreground hover:bg-accent/30"
            }`}
          >
            版本{i + 1}
          </button>
        ))}
      </div>
      {current && (
        <ChatMessage
          message={current}
          isStreaming={isStreaming && activeTab === messages.length - 1}
          sessionId={sessionId}
          onRegenerate={onRegenerate ? () => onRegenerate(current.id) : undefined}
          onDelete={onDelete}
          onToLibrary={onToLibrary}
          onEditMessage={onEditMessage}
        />
      )}
    </div>
  )
}

function CompareGroup({
  messages,
  isStreaming,
  sessionId,
  onDelete,
  onToLibrary,
  onEditMessage,
}: {
  messages: ChatMessageData[]
  isStreaming: boolean
  sessionId?: number
  onDelete?: (messageId: number) => void
  onToLibrary?: (messageId: number) => void
  onEditMessage?: (messageId: number, newContent: string) => void
}) {
  const cols = messages.length === 2 ? "grid-cols-2" : "grid-cols-3"
  return (
    <div className={`grid ${cols} gap-4`}>
      {messages.map((msg, i) => (
        <div key={msg.id || `cmp-${i}`} className="min-w-0">
          <ChatMessage
            message={msg}
            isStreaming={isStreaming && !msg.id}
            sessionId={sessionId}
            fullWidth
            onDelete={onDelete}
            onToLibrary={onToLibrary}
            onEditMessage={onEditMessage}
          />
        </div>
      ))}
    </div>
  )
}

export function ChatMessageList({ messages, isStreaming, sessionId, onRegenerate, onDelete, onToLibrary, onEditMessage, onReExtract, onRetry }: ChatMessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, isStreaming])

  const grouped = useMemo(() => groupMessages(messages), [messages])

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center text-muted-foreground/40 gap-2">
        <svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1" strokeLinecap="round" strokeLinejoin="round" className="opacity-30"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/><line x1="16" x2="8" y1="13" y2="13"/><line x1="16" x2="8" y1="17" y2="17"/><line x1="10" x2="8" y1="9" y2="9"/></svg>
        <p className="text-sm">选择提示词，输入主题，点击生成</p>
        <p className="text-xs">或直接发送消息与AI对话</p>
      </div>
    )
  }

  return (
    <div className="flex-1 overflow-y-auto space-y-4 px-4 py-3">
      {grouped.map((group, i) => {
        if (group.type === "version_group") {
          return (
            <VersionTabGroup
              key={`g-${i}`}
              messages={group.messages}
              isStreaming={isStreaming && i === grouped.length - 1}
              sessionId={sessionId}
              onRegenerate={onRegenerate}
              onDelete={onDelete}
              onToLibrary={onToLibrary}
              onEditMessage={onEditMessage}
            />
          )
        }
        if (group.type === "compare_group") {
          return (
            <CompareGroup
              key={`cg-${i}`}
              messages={group.messages}
              isStreaming={isStreaming && i === grouped.length - 1}
              sessionId={sessionId}
              onDelete={onDelete}
              onToLibrary={onToLibrary}
              onEditMessage={onEditMessage}
            />
          )
        }
        const msg = group.messages[0]
        const isLast = i === grouped.length - 1
        const isLastAssistant = isLast && msg.role === "assistant"
        return (
          <ChatMessage
            key={msg.id || `m-${i}`}
            message={msg}
            isStreaming={isLastAssistant && isStreaming}
            sessionId={sessionId}
            onRegenerate={isLastAssistant && onRegenerate ? () => onRegenerate(msg.id) : undefined}
            onDelete={onDelete}
            onToLibrary={onToLibrary}
            onEditMessage={onEditMessage}
            onReExtract={onReExtract}
            onRetry={onRetry}
          />
        )
      })}
      <div ref={bottomRef} />
    </div>
  )
}
