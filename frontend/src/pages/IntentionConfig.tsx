import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Plus, Trash2, Edit2, Save, X } from "lucide-react"
import { toast } from "sonner"

interface IntentionConfig {
  id: number
  industry: string
  intention_keywords: string[]
  is_active: boolean
  description?: string
}

export default function IntentionConfig() {
  const queryClient = useQueryClient()
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editKeywords, setEditKeywords] = useState<string>("")
  const [newIndustry, setNewIndustry] = useState("")
  const [newKeywords, setNewKeywords] = useState("")

  const { data: configs, isLoading } = useQuery({
    queryKey: ["intention-configs"],
    queryFn: async () => {
      const res = await fetch("/api/intention-configs")
      return res.json() as Promise<IntentionConfig[]>
    },
  })

  const createMutation = useMutation({
    mutationFn: async (data: { industry: string; intention_keywords: string[] }) => {
      const res = await fetch("/api/intention-configs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intention-configs"] })
      setNewIndustry("")
      setNewKeywords("")
      toast.success("创建成功")
    },
  })

  const updateMutation = useMutation({
    mutationFn: async ({ id, keywords }: { id: number; keywords: string[] }) => {
      const res = await fetch(`/api/intention-configs/${id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ intention_keywords: keywords }),
      })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intention-configs"] })
      setEditingId(null)
      toast.success("更新成功")
    },
  })

  const deleteMutation = useMutation({
    mutationFn: async (id: number) => {
      const res = await fetch(`/api/intention-configs/${id}`, { method: "DELETE" })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intention-configs"] })
      toast.success("删除成功")
    },
  })

  const handleCreate = () => {
    if (!newIndustry.trim() || !newKeywords.trim()) {
      toast.error("请填写行业和关键词")
      return
    }
    const keywords = newKeywords.split(/[,，\s]+/).filter(Boolean)
    createMutation.mutate({ industry: newIndustry.trim(), intention_keywords: keywords })
  }

  const handleUpdate = (id: number) => {
    const keywords = editKeywords.split(/[,，\s]+/).filter(Boolean)
    updateMutation.mutate({ id, keywords })
  }

  if (isLoading) return <div className="p-8">加载中...</div>

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">意向关键词配置</h1>
      </div>

      {/* 创建新配置 */}
      <Card className="p-4">
        <h2 className="text-lg font-semibold mb-4">新增配置</h2>
        <div className="space-y-3">
          <Input
            placeholder="行业名称（如：美妆）"
            value={newIndustry}
            onChange={(e) => setNewIndustry(e.target.value)}
          />
          <Input
            placeholder="意向关键词（用逗号分隔，如：多少钱,怎么买,链接）"
            value={newKeywords}
            onChange={(e) => setNewKeywords(e.target.value)}
          />
          <Button onClick={handleCreate} disabled={createMutation.isPending}>
            <Plus className="h-4 w-4 mr-2" />
            创建
          </Button>
        </div>
      </Card>

      {/* 配置列表 */}
      <div className="space-y-4">
        {configs?.map((config) => (
          <Card key={config.id} className="p-4">
            <div className="flex items-start justify-between mb-3">
              <div>
                <h3 className="text-lg font-semibold">{config.industry}</h3>
                <p className="text-sm text-muted-foreground">
                  {config.intention_keywords.length} 个关键词
                </p>
              </div>
              <div className="flex gap-2">
                {editingId === config.id ? (
                  <>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleUpdate(config.id)}
                      disabled={updateMutation.isPending}
                    >
                      <Save className="h-4 w-4" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setEditingId(null)}
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  </>
                ) : (
                  <>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setEditingId(config.id)
                        setEditKeywords(config.intention_keywords.join(", "))
                      }}
                    >
                      <Edit2 className="h-4 w-4" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => deleteMutation.mutate(config.id)}
                      disabled={deleteMutation.isPending}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </>
                )}
              </div>
            </div>

            {editingId === config.id ? (
              <Input
                value={editKeywords}
                onChange={(e) => setEditKeywords(e.target.value)}
                placeholder="用逗号分隔关键词"
              />
            ) : (
              <div className="flex flex-wrap gap-2">
                {config.intention_keywords.map((kw, idx) => (
                  <Badge key={idx} variant="secondary">
                    {kw}
                  </Badge>
                ))}
              </div>
            )}
          </Card>
        ))}
      </div>
    </div>
  )
}
