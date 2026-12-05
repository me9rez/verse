/**
 * 极简 Markdown → HTML（聊天场景够用，且默认安全）。
 *
 * 先整体转义，再做行内/块级替换；链接只放行 http(s)/mailto，代码块原样显示。
 * 不引入第三方解析器：桌面端只需要标题、列表、引用、代码、粗斜体、删除线和链接。
 */

export function escapeHtml(input: string): string {
  return input
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function safeUrl(url: string): string | null {
  const trimmed = url.trim()
  if (/^(https?:|mailto:)/i.test(trimmed)) return trimmed
  return null
}

/** 行内样式：代码 > 粗体 > 斜体 > 删除线 > 链接。输入已转义。 */
export function renderInline(escaped: string): string {
  const codes: string[] = []
  // 行内代码先摘出来，避免里面的 * _ 被当成强调
  let out = escaped.replace(/`([^`\n]+)`/g, (_m, code: string) => {
    const token = `\u0000${codes.length}\u0000`
    codes.push(`<code>${code}</code>`)
    return token
  })
  out = out.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
  out = out.replace(/~~([^~\n]+)~~/g, '<del>$1</del>')
  out = out.replace(/(^|[\s(（])\*([^*\n]+)\*(?=[\s)）.,!?，。！？]|$)/g, '$1<em>$2</em>')
  out = out.replace(/_([^_\n]+)_/g, '<em>$1</em>')
  out = out.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, (_m, label: string, url: string) => {
    const href = safeUrl(url)
    if (!href) return label
    return `<a href="${href}" target="_blank" rel="noreferrer noopener">${label}</a>`
  })
  return out.replace(/\u0000(\d+)\u0000/g, (_m, i: string) => codes[Number(i)] ?? '')
}

const FENCE = /^```([\w+-]*)\s*$/
const HEADING = /^(#{1,4})\s+(.*)$/
const UL = /^\s*[-*+]\s+(.*)$/
const OL = /^\s*(\d+)[.)]\s+(.*)$/
const QUOTE = /^>\s?(.*)$/
const HR = /^\s*([-*_])(?:\s*\1){2,}\s*$/

export function renderMarkdown(source: string): string {
  const lines = source.replace(/\r\n?/g, '\n').split('\n')
  const out: string[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i] ?? ''

    if (!line.trim()) {
      i++
      continue
    }

    const fence = FENCE.exec(line)
    if (fence) {
      const lang = fence[1] ?? ''
      const body: string[] = []
      i++
      while (i < lines.length && !/^```\s*$/.test(lines[i] ?? '')) {
        body.push(lines[i] ?? '')
        i++
      }
      i++ // 跳过收尾的 ```
      const cls = lang ? ` class="language-${escapeHtml(lang)}"` : ''
      out.push(`<pre class="code"><code${cls}>${escapeHtml(body.join('\n'))}</code></pre>`)
      continue
    }

    const heading = HEADING.exec(line)
    if (heading) {
      const level = (heading[1] ?? '#').length
      out.push(`<h${level}>${renderInline(escapeHtml(heading[2] ?? ''))}</h${level}>`)
      i++
      continue
    }

    if (HR.test(line)) {
      out.push('<hr />')
      i++
      continue
    }

    if (QUOTE.test(line)) {
      const body: string[] = []
      while (i < lines.length && QUOTE.test(lines[i] ?? '')) {
        body.push(QUOTE.exec(lines[i] ?? '')?.[1] ?? '')
        i++
      }
      out.push(`<blockquote>${renderInline(escapeHtml(body.join('\n'))).replaceAll('\n', '<br />')}</blockquote>`)
      continue
    }

    if (UL.test(line) || OL.test(line)) {
      const ordered = OL.test(line)
      const items: string[] = []
      while (i < lines.length && (ordered ? OL.test(lines[i] ?? '') : UL.test(lines[i] ?? ''))) {
        const text = ordered ? (OL.exec(lines[i] ?? '')?.[2] ?? '') : (UL.exec(lines[i] ?? '')?.[1] ?? '')
        items.push(`<li>${renderInline(escapeHtml(text))}</li>`)
        i++
        // 列表项之间的空行不结束列表（Markdown 的松散列表）
        if ((i < lines.length) && !(lines[i] ?? '').trim()) {
          let j = i
          while (j < lines.length && !(lines[j] ?? '').trim()) j++
          if (j < lines.length && (ordered ? OL.test(lines[j] ?? '') : UL.test(lines[j] ?? ''))) {
            i = j
            continue
          }
          break
        }
      }
      out.push(ordered ? `<ol>${items.join('')}</ol>` : `<ul>${items.join('')}</ul>`)
      continue
    }

    // 段落：连续非空行合成一段，保留软换行
    const para: string[] = [line]
    i++
    while (i < lines.length) {
      const next = lines[i] ?? ''
      if (!next.trim() || FENCE.test(next) || HEADING.test(next) || UL.test(next) ||
          OL.test(next) || QUOTE.test(next) || HR.test(next)) {
        break
      }
      para.push(next)
      i++
    }
    out.push(`<p>${renderInline(escapeHtml(para.join('\n'))).replaceAll('\n', '<br />')}</p>`)
  }

  return out.join('\n')
}
