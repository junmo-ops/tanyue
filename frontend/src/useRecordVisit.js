import { useEffect } from 'react'
import { postJson } from './api/client.js'

export function recordVisit(tid, title) {
  return postJson('/api/history', { tid, title })
}

export function useRecordVisit(thread) {
  const tid = thread?.tid
  const title = thread?.title
  useEffect(() => {
    if (tid && title) recordVisit(tid, title).catch(error => console.warn('浏览记录保存失败', error))
  }, [tid, title])
}

