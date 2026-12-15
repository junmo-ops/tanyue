import { useEffect, useRef } from 'react'

export function validateDetail(payload, tid) {
  const thread = payload?.thread
  if (!thread?.tid || String(thread.tid) !== String(tid) || !thread.title?.trim()) {
    throw new Error('帖子详情无效')
  }
  return payload
}

// Both detail views are keyed by tid. Keep the guard across comment requests.
export default function useDetailSeen(thread, seen, onSeen, onSaveError) {
  const attempted = useRef(false)
  useEffect(() => {
    if (!thread || !onSeen || attempted.current || seen[thread.tid] || Number(thread.seen)) return
    attempted.current = true
    onSeen(thread.tid).then(saved => {
      if (!saved) onSaveError?.('已看状态保存失败，请重新打开帖子再试。')
    })
  }, [thread, seen, onSeen, onSaveError])
}
