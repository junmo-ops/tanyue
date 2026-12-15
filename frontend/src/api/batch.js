import { requestJson } from './client.js'

export async function requestBatch(url, previous, signal) {
  const cursor = previous?.next_cursor
  if (previous && !cursor) return previous
  const result = await requestJson(url + (cursor ? '&batch_cursor=' + cursor : ''), { signal })
  signal.throwIfAborted()
  if (!Array.isArray(result.items) ||
      (result.next_cursor !== null && !/^[0-9a-f]{64}$/.test(result.next_cursor))) {
    throw new Error('批次响应无效，请确认服务端已更新。')
  }
  // The remaining candidates may have been removed since the last request.
  return previous && !result.items.length ? { ...previous, next_cursor: null } : result
}
