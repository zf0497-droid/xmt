# 统一数据Hook使用指南

## 基本用法

### 获取单个博主数据

```tsx
import { useAuthorData } from "@/hooks/useUnifiedData"

function AuthorProfile({ secUid }) {
  const { data, isLoading } = useAuthorData(secUid)

  if (isLoading) return <div>加载中...</div>
  return <div>{data?.nickname}</div>
}
```

### 获取指定字段

```tsx
const { data } = useAuthorData(
  secUid,
  ["nickname", "follower_count", "avatar"]
)
```

### 包含计算字段

```tsx
const { data } = useAuthorData(secUid, undefined, true)
// 返回包含 engagement_rate, avg_likes 等计算字段
```

### 获取单个视频

```tsx
const { data } = useVideoData(awemeId)
```

### 批量获取博主

```tsx
const { data } = useBatchAuthors(["sec_uid1", "sec_uid2"])
```

## 缓存策略

所有Hook使用30秒缓存，自动去重请求。
