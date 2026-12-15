import { useCallback, useEffect, useRef, useState } from 'react'
import { requestJson } from '../../api/client.js'
import { requestBatch } from '../../api/batch.js'
import { siteId } from '../../api/site.js'
import { buildQuery } from './filters.js'

const emptyPage = { items: [], total: 0, total_pages: 0, page_size: 50 }

export default function useThreads(active) {
  const [data, setDataState] = useState(emptyPage)
  const dataRef = useRef(data)
  const recommendationsRef = useRef(new Map())
  const currentRecommendationRef = useRef(null)
  // Keep local marks/removals in the saved batch as well as the visible list.
  const setData = useCallback(update => {
    const next = typeof update === 'function' ? update(dataRef.current) : update
    dataRef.current = next
    if (currentRecommendationRef.current !== null) {
      recommendationsRef.current.set(currentRecommendationRef.current, next)
    }
    setDataState(next)
  }, [])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const requestIdRef = useRef(0)
  const controllerRef = useRef(null)
  const shuffleRef = useRef(null)
  useEffect(() => () => controllerRef.current?.abort(), [])
  useEffect(() => {
    if (!active) return
    return () => shuffleRef.current?.abort()
  }, [active])
  const loadThreads = useCallback(async (filters, page, { refresh = false, restart = false, afterTid } = {}) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    const requestId = ++requestIdRef.current
    const recommend = filters.view_mode === 'recommend'
    const query = recommend ? buildQuery(filters, 1)
      : buildQuery(filters, page) + (afterTid ? '&after_tid=' + encodeURIComponent(afterTid) : '')
    const recommendationKey = recommend ? JSON.stringify([siteId, query]) : null
    const saved = recommendationsRef.current.get(recommendationKey)
    shuffleRef.current = saved && refresh ? controller : null
    setLoadError('')
    if (saved && !refresh && !restart) {
      currentRecommendationRef.current = recommendationKey
      setData(saved)
      setLoading(false)
      return true
    }
    if (recommend && !saved) {
      currentRecommendationRef.current = null
      setData(emptyPage)
    }
    setLoading(true)
    try {
      const url = `/api/threads?${query}`
      const payload = recommend
        ? await requestBatch(url, restart ? null : saved, controller.signal)
        : await requestJson(url, { signal: controller.signal })
      if (controller.signal.aborted || requestId !== requestIdRef.current) return false
      // A first query with no matches is an empty filter result, not a finished round.
      if (recommend && !payload.items.length && !saved) {
        currentRecommendationRef.current = null
        setData(emptyPage)
      } else {
        currentRecommendationRef.current = recommendationKey
        setData(payload)
      }
      return true
    } catch (error) {
      if (!controller.signal.aborted && requestId === requestIdRef.current && error.name !== 'AbortError') {
        setLoadError(error.message)
        if (saved) return false
        currentRecommendationRef.current = null
        setData(emptyPage)
      }
      return false
    } finally {
      if (requestId === requestIdRef.current) setLoading(false)
    }
  }, [setData])
  return { data, setData, loading, loadError, loadThreads, requestIdRef }
}
