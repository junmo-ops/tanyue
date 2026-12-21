// Run with Playwright on NODE_PATH and a built frontend: node tests/local_comments.cjs web
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const path = require('node:path')

async function regression() {
  const browser = await chromium.launch({ channel: 'chrome' })
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
    page.setDefaultTimeout(5000)
    const items = ['A', 'B'].map(tid => ({ tid, title: tid, seen: 0 }))
    const writes = [], visits = []
    await page.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin !== 'https://forum.test') return route.abort()
      const send = (json, status = 200) => route.fulfill({ json, status })
      switch (url.pathname) {
        case '/api/sites': return send({ items: [{ id: 'default', name: 'Test' }] })
        case '/api/forums': return send({ items: [] })
        case '/api/threads': return send({ items, total: 2, total_pages: 1, page_size: 50 })
        case '/api/history':
          visits.push(route.request().postDataJSON().tid)
          return send({ ok: true })
        case '/api/seen':
          writes.push(route.request().postDataJSON().tid)
          return send({ ok: true })
        case '/api/thread':
          if (url.searchParams.get('tid') === 'A') return send({ error: '加载失败' }, 404)
          return send({ thread: items[1], comments: [{ content_text: '评论页' + url.searchParams.get('page') }], total: 51 })
        default:
          if (url.pathname.startsWith('/api/')) return route.abort()
          return route.fulfill({ path: path.join(process.argv[2], url.pathname === '/' ? 'index.html' : url.pathname) })
      }
    })
    await page.goto('https://forum.test/?view=hot&hide_seen=1')
    const open = async tid => {
      await page.getByRole('button', { name: '帖子操作：' + tid }).click()
      await page.getByRole('button', { name: '查看本地评论' }).click()
    }
    await open('A')
    await page.getByText('加载失败').waitFor()
    await page.goBack()
    await open('B')
    await page.getByText('评论页1').waitFor()
    await page.getByRole('button', { name: '下一页' }).click()
    await page.getByText('评论页2').waitFor()
    await page.goBack()
    await page.locator('.ty-feed-toolbar').waitFor()
    assert.deepEqual(visits, ['B'])
    assert.deepEqual({ visible: await page.locator('.ty-feed-row a').allTextContents(), writes },
      { visible: ['A'], writes: ['B'] })
  } finally {
    await browser.close()
  }
}

regression().catch(error => { console.error(error); process.exitCode = 1 })
