import { useState, useRef } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Mic, History, Music, Upload, Play, Pause, Trash2, Loader2, AlertTriangle,
} from "lucide-react"
import { mediaApi, bgmApi } from "@/lib/api"
import { cn } from "@/lib/utils"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { toast } from "sonner"

const SUB_TABS = [
  { id: "voices", icon: Mic, label: "音色样本" },
  { id: "history", icon: History, label: "创作历史" },
  { id: "bgm", icon: Music, label: "BGM" },
] as const

type SubTab = (typeof SUB_TABS)[number]["id"]
const SUB_LABELS: Record<SubTab, string> = { voices: "音色样本", history: "创作历史", bgm: "BGM" }

export default function AudioLibraryTab() {
  const queryClient = useQueryClient()
  const [sub, setSub] = useState<SubTab>("voices")
  const [clearConfirm, setClearConfirm] = useState(false)

  const clearMut = useMutation({
    mutationFn: async () => {
      switch (sub) {
        case "voices": return mediaApi.clearAllVoiceProfiles()
        case "history": return mediaApi.clearAllLibrary("tts")
        case "bgm": return bgmApi.clearAll()
      }
    },
    onSuccess: () => {
      toast.success(`${SUB_LABELS[sub]} 已全部清除`)
      setClearConfirm(false)
      queryClient.invalidateQueries()
    },
    onError: (e: Error) => { toast.error(`清除失败: ${e.message}`); setClearConfirm(false) },
  })

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-1 border-b pb-2">
        {SUB_TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => { setSub(t.id); setClearConfirm(false) }}
            className={cn(
              "flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors",
              sub === t.id ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground hover:bg-accent"
            )}
          >
            <t.icon className="h-3.5 w-3.5" />
            {t.label}
          </button>
        ))}
        <Button
          variant="ghost" size="sm"
          className="ml-auto h-7 text-[11px] text-muted-foreground hover:text-red-400"
          onClick={() => setClearConfirm(true)}
          disabled={clearMut.isPending}
        >
          {clearMut.isPending ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Trash2 className="h-3 w-3 mr-1" />}
          清空{SUB_LABELS[sub]}
        </Button>
      </div>

      {clearConfirm && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-red-400 shrink-0 mt-0.5" />
          <div className="flex-1 space-y-2">
            <p className="text-sm font-medium text-red-400">确认清空 {SUB_LABELS[sub]}？</p>
            <p className="text-xs text-muted-foreground">此操作不可恢复。</p>
            <div className="flex gap-2">
              <Button size="sm" variant="destructive" className="h-7 text-xs" onClick={() => clearMut.mutate()} disabled={clearMut.isPending}>
                {clearMut.isPending && <Loader2 className="h-3 w-3 mr-1 animate-spin" />}确认清空
              </Button>
              <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => setClearConfirm(false)}>取消</Button>
            </div>
          </div>
        </div>
      )}

      {sub === "voices" && <VoiceSamples />}
      {sub === "history" && <AudioHistory />}
      {sub === "bgm" && <BgmLibrary />}
    </div>
  )
}

function VoiceSamples() {
  const { data, isLoading } = useQuery({ queryKey: ["voice-profiles"], queryFn: () => mediaApi.listVoiceProfiles() })
  const profiles = data?.items || []
  if (isLoading) return <div className="text-sm text-muted-foreground py-8 text-center">加载中...</div>
  if (profiles.length === 0) return <div className="text-sm text-muted-foreground py-8 text-center">暂无音色样本</div>
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      {profiles.map((vp: any) => (
        <Card key={vp.id} className="p-3 space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium truncate">{vp.name}</p>
            <Badge variant="outline" className="text-[10px]">{vp.gender || "未知"}</Badge>
          </div>
          <p className="text-xs text-muted-foreground">{vp.description || "无描述"}</p>
          <div className="flex items-center justify-between text-[10px] text-muted-foreground">
            <span>{vp.sample_duration ? `${vp.sample_duration.toFixed(1)}s` : ""}</span>
            <span>{vp.preferred_engine || ""}</span>
          </div>
        </Card>
      ))}
    </div>
  )
}

function AudioHistory() {
  const { data, isLoading } = useQuery({ queryKey: ["media-library-tts"], queryFn: () => mediaApi.listLibrary({ type: "tts", page_size: 50 }) })
  const items = data?.items || []
  if (isLoading) return <div className="text-sm text-muted-foreground py-8 text-center">加载中...</div>
  if (items.length === 0) return <div className="text-sm text-muted-foreground py-8 text-center">暂无音频创作记录</div>
  return (
    <div className="space-y-2">
      {items.map((task: any) => (
        <Card key={task.id} className="p-3">
          <div className="flex items-center justify-between gap-3">
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{task.name || `TTS #${task.id}`}</p>
              <div className="flex items-center gap-2 mt-0.5">
                <Badge variant="outline" className="text-[10px]">{task.status}</Badge>
                <span className="text-[10px] text-muted-foreground">{task.output_duration ? `${task.output_duration.toFixed(1)}s` : ""}</span>
                <span className="text-[10px] text-muted-foreground">{task.created_at ? new Date(task.created_at).toLocaleString("zh-CN") : ""}</span>
              </div>
            </div>
            {task.status === "completed" && task.output_path && (
              <audio controls className="h-8 w-40" preload="none"><source src={`/api/media/library/${task.id}/play`} /></audio>
            )}
          </div>
        </Card>
      ))}
    </div>
  )
}

function BgmLibrary() {
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [playingId, setPlayingId] = useState<number | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)

  const { data, isLoading } = useQuery({ queryKey: ["bgm-list"], queryFn: () => bgmApi.list({ page_size: 100 }) })
  const uploadMut = useMutation({
    mutationFn: (formData: FormData) => bgmApi.upload(formData),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["bgm-list"] }); toast.success("BGM 上传成功") },
    onError: () => toast.error("上传失败"),
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => bgmApi.delete(id),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["bgm-list"] }); toast.success("已删除") },
  })

  const handleUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]; if (!file) return
    const fd = new FormData(); fd.append("file", file); fd.append("name", file.name.replace(/\.[^.]+$/, ""))
    uploadMut.mutate(fd); e.target.value = ""
  }
  const togglePlay = (id: number) => {
    if (playingId === id) { audioRef.current?.pause(); setPlayingId(null) } else {
      if (audioRef.current) audioRef.current.pause()
      const audio = new Audio(bgmApi.playUrl(id)); audio.onended = () => setPlayingId(null); audio.play()
      audioRef.current = audio; setPlayingId(id)
    }
  }
  const items = data?.items || []

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">{items.length} 首 BGM</p>
        <div>
          <input ref={fileInputRef} type="file" accept=".mp3,.wav,.m4a,.flac,.ogg,.aac" className="hidden" onChange={handleUpload} />
          <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => fileInputRef.current?.click()} disabled={uploadMut.isPending}>
            {uploadMut.isPending ? <Loader2 className="h-3 w-3 animate-spin mr-1" /> : <Upload className="h-3 w-3 mr-1" />}上传 BGM
          </Button>
        </div>
      </div>
      {isLoading ? (
        <div className="text-sm text-muted-foreground py-8 text-center">加载中...</div>
      ) : items.length === 0 ? (
        <div className="text-sm text-muted-foreground py-8 text-center">暂无 BGM，点击上传按钮添加</div>
      ) : (
        <div className="space-y-2">
          {items.map((bgm: any) => (
            <Card key={bgm.id} className="p-3">
              <div className="flex items-center gap-3">
                <button className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center hover:bg-primary/20 transition-colors shrink-0" onClick={() => togglePlay(bgm.id)}>
                  {playingId === bgm.id ? <Pause className="h-3.5 w-3.5 text-primary" /> : <Play className="h-3.5 w-3.5 text-primary ml-0.5" />}
                </button>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate">{bgm.name}</p>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-[10px] text-muted-foreground">{bgm.duration ? `${Math.floor(bgm.duration / 60)}:${String(Math.floor(bgm.duration % 60)).padStart(2, "0")}` : ""}</span>
                    {bgm.genre && <Badge variant="outline" className="text-[9px] h-4">{bgm.genre}</Badge>}
                    {bgm.mood && <Badge variant="outline" className="text-[9px] h-4">{bgm.mood}</Badge>}
                  </div>
                </div>
                <button className="p-1.5 rounded hover:bg-accent text-muted-foreground hover:text-red-400 transition-colors" onClick={() => { if (confirm("确认删除?")) deleteMut.mutate(bgm.id) }}>
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
