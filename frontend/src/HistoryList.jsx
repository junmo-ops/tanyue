import { useState } from 'react'
import useDiscoveryData from './mobile/useDiscoveryData.js'
import VisitLink from './VisitLink.jsx'
import './HistoryList.css'

export default function HistoryList() {
  const [page, setPage] = useState(1)
  const { data, error, retry } = useDiscoveryData('/api/history?page=' + page)
  return <section className="history-list" aria-label="最近浏览的帖子">
    {error ? <p role="alert">{error} <button onClick={retry}>重试</button></p>
      : !data ? <p role="status">正在加载浏览记录…</p>
      : !data.items.length ? <p>暂无浏览记录</p>
      : <ul>{data.items.map(item => {
        const date = item.visited_at.replace(' ', 'T') + 'Z'
        return <li key={item.tid}><VisitLink thread={item} onRecorded={retry} href={item.url} target="_blank" rel="noreferrer">{item.title}</VisitLink>
          <time dateTime={date}>{new Date(date).toLocaleString('zh-CN', {hour12: false})}</time></li>
      })}</ul>}
    {(page > 1 || data?.has_more) && <nav aria-label="浏览记录分页">
      <button disabled={page === 1} onClick={() => setPage(page - 1)}>上一页</button>
      <span>第 {page} 页</span>
      <button disabled={!data?.has_more} onClick={() => setPage(page + 1)}>下一页</button>
    </nav>}
  </section>
}
