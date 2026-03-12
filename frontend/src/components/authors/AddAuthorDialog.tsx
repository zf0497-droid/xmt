import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DialogDescription,
} from "@/components/ui/dialog"
import { authorsApi } from "@/lib/api"
import { toast } from "sonner"

export function AddAuthorDialog() {
  const [open, setOpen] = useState(false)
  const [url, setUrl] = useState("")
  const [group, setGroup] = useState("default")
  const queryClient = useQueryClient()

  const mutation = useMutation({
    mutationFn: () => authorsApi.create({ url, group_name: group }),
    onSuccess: () => {
      toast.success("博主添加成功")
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      setOpen(false)
      setUrl("")
    },
    onError: (err: Error) => {
      toast.error(`添加失败: ${err.message}`)
    },
  })

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="h-4 w-4 mr-1.5" />
          添加博主
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>添加博主</DialogTitle>
          <DialogDescription>粘贴抖音博主主页链接或 sec_uid，监控频率由系统自适应策略自动决定</DialogDescription>
        </DialogHeader>
        <div className="space-y-4 pt-2">
          <div>
            <label className="text-sm text-muted-foreground mb-1.5 block">抖音链接或 sec_uid</label>
            <Input
              placeholder="https://www.douyin.com/user/MS4wLjAB... 或 sec_uid"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
          </div>
          <div>
            <label className="text-sm text-muted-foreground mb-1.5 block">分组</label>
            <Input value={group} onChange={(e) => setGroup(e.target.value)} placeholder="default" />
          </div>
          <Button
            className="w-full"
            onClick={() => mutation.mutate()}
            disabled={!url.trim() || mutation.isPending}
          >
            {mutation.isPending ? (
              <>
                <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />
                正在添加...
              </>
            ) : (
              "确认添加"
            )}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
