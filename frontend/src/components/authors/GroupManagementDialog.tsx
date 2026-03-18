import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { FolderPlus, X, Plus } from "lucide-react"
import { toast } from "sonner"

export function GroupManagementDialog({ authorId, authorName, trigger }: {
  authorId: number
  authorName: string
  trigger?: React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  const [newGroup, setNewGroup] = useState("")
  const queryClient = useQueryClient()

  const { data: groups = [] } = useQuery({
    queryKey: ["author-groups", authorId],
    queryFn: () => fetch(`/api/authors/${authorId}/groups`).then(r => r.json()).then(d => d.groups),
    enabled: open,
  })

  const { data: allGroups = [] } = useQuery({
    queryKey: ["all-groups"],
    queryFn: () => fetch(`/api/authors/groups`).then(r => r.json()).then(d => d.groups),
    enabled: open,
  })

  const availableGroups = allGroups.filter((g: string) => !groups.includes(g))

  const addMutation = useMutation({
    mutationFn: (groupName: string) =>
      fetch(`/api/authors/${authorId}/groups?group_name=${encodeURIComponent(groupName)}`, {
        method: "POST",
      }).then(r => r.json()),
    onSuccess: async () => {
      await queryClient.refetchQueries({ queryKey: ["authors"] })
      queryClient.invalidateQueries({ queryKey: ["author-groups", authorId] })
      queryClient.invalidateQueries({ queryKey: ["author", authorId] })
      setNewGroup("")
      setOpen(false)
      toast.success("已添加到分组，新分组标签已显示在筛选栏")
    },
    onError: (error: any) => {
      toast.error(error.message || "添加分组失败")
    },
  })

  const removeMutation = useMutation({
    mutationFn: (groupName: string) =>
      fetch(`/api/authors/${authorId}/groups/${encodeURIComponent(groupName)}`, {
        method: "DELETE",
      }).then(r => r.json()),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["author-groups", authorId] })
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      toast.success("已从分组移除")
    },
  })

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger || (
          <Button size="sm" variant="outline" className="h-8 text-xs">
            <FolderPlus className="h-3 w-3 mr-1" />
            分组
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>管理分组 - {authorName}</DialogTitle>
        </DialogHeader>

        <div className="space-y-4">
          {/* Current Groups */}
          <div>
            <p className="text-sm text-muted-foreground mb-2">当前分组</p>
            <div className="flex flex-wrap gap-2">
              {groups.length === 0 ? (
                <p className="text-xs text-muted-foreground">暂无分组</p>
              ) : (
                groups.map((group: string) => (
                  <Badge key={group} variant="secondary" className="gap-1">
                    {group}
                    <button
                      onClick={() => removeMutation.mutate(group)}
                      className="ml-1 hover:text-destructive"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </Badge>
                ))
              )}
            </div>
          </div>

          {/* Available Groups to Join */}
          {availableGroups.length > 0 && (
            <div>
              <p className="text-sm text-muted-foreground mb-2">加入已有分组</p>
              <div className="flex flex-wrap gap-2">
                {availableGroups.map((group: string) => (
                  <Badge
                    key={group}
                    variant="outline"
                    className="cursor-pointer hover:bg-primary hover:text-primary-foreground transition-colors"
                    onClick={() => addMutation.mutate(group)}
                  >
                    <Plus className="h-3 w-3 mr-1" />
                    {group}
                  </Badge>
                ))}
              </div>
            </div>
          )}

          {/* Add New Group */}
          <div>
            <p className="text-sm text-muted-foreground mb-2">创建新分组</p>
            <div className="flex gap-2">
              <Input
                placeholder="输入分组名称"
                value={newGroup}
                onChange={(e) => setNewGroup(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && newGroup.trim()) {
                    addMutation.mutate(newGroup.trim())
                  }
                }}
              />
              <Button
                size="sm"
                onClick={() => newGroup.trim() && addMutation.mutate(newGroup.trim())}
                disabled={!newGroup.trim() || addMutation.isPending}
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
