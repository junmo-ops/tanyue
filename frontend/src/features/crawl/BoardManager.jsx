import { useEffect, useRef, useState } from 'react'
import { postJson } from '../../api/client.js'
import './BoardManager.css'

export default function BoardManager({ siteName, forums, presets, onClose, onSaved }) {
  const dialog = useRef(null)
  const [previous] = useState(() => Object.fromEntries(forums.map(f => [f.value, f.label])))
  const [selected, setSelected] = useState(() => new Set(Object.keys(previous)))
  const [boards, setBoards] = useState(null)
  const [query, setQuery] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [busy, setBusy] = useState('load')
  const [error, setError] = useState('')

  useEffect(() => {
    const node = dialog.current
    node.showModal()
    return () => node.close()
  }, [])

  useEffect(() => {
    const ctrl = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const result = await postJson('/api/crawl-admin/boards/discover', {}, ctrl.signal)
        if (!ctrl.signal.aborted) {
          setBoards(result.forums)
          setSelected(ids => new Set([...ids].filter(id => previous[id] || result.forums[id])))
        }
      } catch (err) {
        if (!ctrl.signal.aborted) setError(err.message)
      } finally {
        if (!ctrl.signal.aborted) setBusy('')
      }
    }, 0)
    return () => { clearTimeout(timer); ctrl.abort() }
  }, [refresh, previous])

  const all = Object.entries({ ...previous, ...boards })
  const visible = all.filter(([id, name]) => (name + ' ' + id).toLowerCase().includes(query.trim().toLowerCase()))
  const affected = presets.filter(p => p.steps.some(s => s.kind === 'sync' &&
    (s.fids ?? (s.fid ? [s.fid] : [])).some(fid => !selected.has(String(fid)))))
  function change(ids, action) {
    const next = new Set(selected)
    for (const id of ids) {
      if (action === 'remove' || (action === 'invert' && next.has(id))) next.delete(id)
      else next.add(id)
    }
    setSelected(next)
  }
  async function save() {
    setBusy('save')
    setError('')
    try {
      const fids = all.map(([id]) => id).filter(id => selected.has(id))
      const result = await postJson('/api/crawl-admin/boards', { previous, fids })
      onSaved(result.forums)
    } catch (err) {
      setBusy('')
      setError(err.message)
    }
  }
  return <dialog className="board-manager" ref={dialog} aria-labelledby="board-title"
    onCancel={e => { e.preventDefault(); if (busy !== 'save') onClose() }}>
    <header>
      <h2 id="board-title">板块管理</h2>
      <button disabled={!!busy} onClick={() => { setBusy('load'); setError(''); setRefresh(n => n + 1) }}>
        {busy === 'load' ? '正在读取…' : '刷新列表'}
      </button>
    </header>
    <p>{siteName} · 取消勾选会停止同步该板块的列表，已采集的帖子会保留。</p>
    <input type="search" aria-label="搜索板块" placeholder="搜索板块名称或 ID" value={query} onChange={e => setQuery(e.target.value)} />
    <div className="board-tools">
      <span>已选 {selected.size} / {all.length}</span>
      {['全选', '反选', '清空'].map((text, i) => <button key={text} disabled={!!busy || !visible.length}
        onClick={() => change(visible.map(([id]) => id), ['add', 'invert', 'remove'][i])}>{text}</button>)}
    </div>
    {query.trim() && <p>匹配 {visible.length} 个板块，批量操作仅作用于搜索结果。</p>}
    <div className="board-options">
      {visible.map(([id, name]) => <label key={id}>
        <input type="checkbox" checked={selected.has(id)} disabled={!!busy} onChange={() => change([id], 'invert')} />
        <span>{name}{boards && !boards[id] && <small>（本次未识别）</small>}</span><small>#{id}</small>
      </label>)}
    </div>
    {!!affected.length && <p role="alert">以下方案指定了未选板块，请在运行前调整：{affected.map(p => p.name).join('、')}</p>}
    {error && <p role="alert">{error}</p>}
    <footer>
      <button disabled={busy === 'save'} onClick={onClose}>取消</button>
      <button disabled={!!busy || !selected.size} onClick={save}>{busy === 'save' ? '保存中…' : '保存板块'}</button>
    </footer>
  </dialog>
}
