import { useState } from 'react'
import './TaskBoards.css'

export default function TaskBoards({ forums, value, onChange, id, plan = false }) {
  const [query, setQuery] = useState('')
  const selected = new Set(value ?? forums.map(f => f.value))
  const matches = forums.filter(f => (f.label + ' ' + f.value).toLowerCase().includes(query.trim().toLowerCase()))
  const count = forums.filter(f => selected.has(f.value)).length
  function change(items, action) {
    const next = new Set(selected)
    for (const item of items) {
      if (action === 'clear' || (action === 'invert' && next.has(item.value))) next.delete(item.value)
      else next.add(item.value)
    }
    onChange(forums.map(f => f.value).filter(fid => next.has(fid)))
  }
  return <div className="task-boards" role="group" aria-label="采集板块" id={id}>
    {plan && <div className="task-board-mode">
      {value == null ? <span>跟随全部已配置板块，含以后新增的板块。</span> : <>
        <span>仅采集勾选的板块</span>
        <button type="button" onClick={() => { setQuery(''); onChange(undefined) }}>恢复跟随全部</button>
      </>}
    </div>}
    {(forums.length > 6 || query) && <input type="search" aria-label="搜索采集板块" placeholder="搜索板块名称或 ID"
      value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') e.preventDefault() }} />}
    <div className="task-boards-tools">
      <span>已选 {count} / {forums.length}</span>
      <button type="button" disabled={!matches.length} onClick={() => change(matches, 'all')}>全选</button>
      <button type="button" disabled={!matches.length} onClick={() => change(matches, 'invert')}>反选</button>
      <button type="button" disabled={!matches.length} onClick={() => change(matches, 'clear')}>清空</button>
    </div>
    {query.trim() && <small>匹配 {matches.length} 个板块，批量操作仅影响搜索结果。</small>}
    <div className="task-board-list">
      {matches.map(f => <label key={f.value}>
        <input type="checkbox" checked={selected.has(f.value)} onChange={() => change([f], 'invert')} />
        <span>{f.label}</span>
      </label>)}
    </div>
    {count !== selected.size && <small role="alert">板块配置已改变，请重新勾选。</small>}
    {!selected.size && <small role="alert">请至少选择一个采集板块。</small>}
  </div>
}
