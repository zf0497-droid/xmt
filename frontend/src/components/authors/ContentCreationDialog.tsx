import { useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Sparkles, Loader2, Copy, Check } from "lucide-react"
import { toast } from "sonner"

export function ContentCreationDialog({ authorId, authorName, trigger }: {
  authorId: number
  authorName: string
  trigger?: React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  const handleGenerate = async () => {
    setLoading(true)
    setResult(null)
    try {
      const response = await fetch(`/api/authors/${authorId}/create-content`, {
        method: "POST",
      })
      const data = await response.json()

      if (data.error) {
        toast.error(data.error)
      } else {
        setResult(data.content || data.analysis || JSON.stringify(data, null, 2))
      }
    } catch (err: any) {
      toast.error(err.message || "生成失败")
    } finally {
      setLoading(false)
    }
  }

  const handleCopy = () => {
    if (result) {
      navigator.clipboard.writeText(result)
      setCopied(true)
      toast.success("已复制到剪贴板")
      setTimeout(() => setCopied(false), 2000)
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger || (
          <Button size="sm" variant="outline">
            <Sparkles className="h-3 w-3 mr-1" />
            创作
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl max-h-[80vh] flex flex-col">
        <DialogHeader>
          <DialogTitle>AI 内容创作 - {authorName}</DialogTitle>
        </DialogHeader>

        <div className="flex-1 overflow-y-auto space-y-4">
          {!result && !loading && (
            <div className="text-center py-8">
              <p className="text-sm text-muted-foreground mb-4">
                基于该博主的所有作品数据，使用 AI 分析并生成创作建议
              </p>
              <Button onClick={handleGenerate}>
                <Sparkles className="h-4 w-4 mr-2" />
                开始生成
              </Button>
            </div>
          )}

          {loading && (
            <div className="flex flex-col items-center justify-center py-12">
              <Loader2 className="h-8 w-8 animate-spin text-primary mb-4" />
              <p className="text-sm text-muted-foreground">AI 正在分析创作...</p>
            </div>
          )}

          {result && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium">生成结果</p>
                <Button size="sm" variant="outline" onClick={handleCopy}>
                  {copied ? (
                    <>
                      <Check className="h-3 w-3 mr-1" />
                      已复制
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3 mr-1" />
                      复制
                    </>
                  )}
                </Button>
              </div>
              <div className="p-4 rounded-lg bg-muted/50 border">
                <pre className="text-sm whitespace-pre-wrap">{result}</pre>
              </div>
              <Button size="sm" variant="outline" onClick={handleGenerate} className="w-full">
                重新生成
              </Button>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
