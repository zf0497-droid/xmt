import { useQuery } from "@tanstack/react-query"

const BASE = "/api"

async function request<T>(url: string): Promise<T> {
  const res = await fetch(`${BASE}${url}`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

interface AuthorData {
  sec_uid: string
  nickname?: string
  avatar?: string
  signature?: string
  follower_count?: number
  total_favorited?: number
  aweme_count?: number
  [key: string]: any
}

interface VideoData {
  aweme_id: string
  desc?: string
  author?: any
  statistics?: any
  [key: string]: any
}

export function useAuthorData(
  secUid: string | null,
  fields?: string[],
  includeComputed = false
) {
  return useQuery<AuthorData>({
    queryKey: ["author", secUid, fields, includeComputed],
    queryFn: () => {
      const params = new URLSearchParams()
      if (fields?.length) params.set("fields", fields.join(","))
      if (includeComputed) params.set("include_computed", "true")
      return request(`/authors/${secUid}?${params}`)
    },
    enabled: !!secUid,
    staleTime: 30000,
  })
}

export function useVideoData(
  awemeId: string | null,
  fields?: string[],
  includeComputed = false
) {
  return useQuery<VideoData>({
    queryKey: ["video", awemeId, fields, includeComputed],
    queryFn: () => {
      const params = new URLSearchParams()
      if (fields?.length) params.set("fields", fields.join(","))
      if (includeComputed) params.set("include_computed", "true")
      return request(`/videos/${awemeId}?${params}`)
    },
    enabled: !!awemeId,
    staleTime: 30000,
  })
}

export function useBatchAuthors(secUids: string[], fields?: string[]) {
  return useQuery<AuthorData[]>({
    queryKey: ["authors-batch", secUids, fields],
    queryFn: () => {
      const params = new URLSearchParams()
      params.set("sec_uids", secUids.join(","))
      if (fields?.length) params.set("fields", fields.join(","))
      return request(`/authors/batch?${params}`)
    },
    enabled: secUids.length > 0,
    staleTime: 30000,
  })
}
