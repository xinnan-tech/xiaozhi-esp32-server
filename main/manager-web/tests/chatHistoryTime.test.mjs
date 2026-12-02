import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseLegacyDate } from '@/utils/deviceTime.mjs'

const LEGACY_TEXT = '2026-07-10 21:21:42'

describe('ChatHistoryDialog 时间标记', () => {
  const source = readFileSync(resolve(process.cwd(), 'src/components/ChatHistoryDialog.vue'), 'utf8')

  it('会话列表与消息分隔线共用 timestampOf', () => {
    expect(source).toContain('this.formatTime(this.timestampOf(session))')
    expect(source).toContain('parseTimestamp(record.createdAtTimestamp)')
  })

  it('首条分隔线取第一条消息，不取最后一条', () => {
    expect(source).toContain('this.timestampOf(this.messages[0])')
    expect(source).not.toContain('this.messages[this.messages.length - 1]')
  })

  it('时间戳缺失时回退旧的墙钟字段，兼容未升级的服务端', () => {
    expect(source).toContain('parseLegacyDate(record.createdAt)')

    // 回退分支按浏览器本地时区解析，与改动前的行为一致
    expect(parseLegacyDate(LEGACY_TEXT)).toBe(new Date(LEGACY_TEXT).getTime())
  })
})
