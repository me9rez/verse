import { describe, expect, test } from 'vitest'
import { escapeHtml, renderInline, renderMarkdown } from '../src/markdown'

describe('markdown', () => {
  test('转义 HTML，挡掉注入', () => {
    const html = renderMarkdown('<img src=x onerror=alert(1)>')
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
    expect(escapeHtml('<b>')).toBe('&lt;b&gt;')
  })

  test('代码块保留原文且不被行内格式污染', () => {
    const html = renderMarkdown('```ts\nconst x = **not bold**\n```')
    expect(html).toContain('<pre class="code"><code class="language-ts">')
    expect(html).toContain('**not bold**')
    expect(html).not.toContain('<strong>')
  })

  test('行内代码优先于粗体', () => {
    const html = renderInline(escapeHtml('`**x**` 与 **真粗体**'))
    expect(html).toContain('<code>**x**</code>')
    expect(html).toContain('<strong>真粗体</strong>')
  })

  test('标题 / 列表 / 引用 / 分割线', () => {
    const html = renderMarkdown('# 标题\n\n- 一\n- 二\n\n> 引用\n\n---')
    expect(html).toContain('<h1>标题</h1>')
    expect(html).toContain('<ul><li>一</li><li>二</li></ul>')
    expect(html).toContain('<blockquote>引用</blockquote>')
    expect(html).toContain('<hr />')
  })

  test('链接只放行 http(s)/mailto', () => {
    expect(renderMarkdown('[站点](https://example.com)')).toContain(
      '<a href="https://example.com" target="_blank" rel="noreferrer noopener">站点</a>',
    )
    const bad = renderMarkdown('[点我](javascript:alert(1))')
    expect(bad).toContain('点我')
    expect(bad).not.toContain('href')
  })
})
