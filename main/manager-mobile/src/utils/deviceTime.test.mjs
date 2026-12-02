/* eslint-disable test/no-import-node-test -- this zero-dependency gate intentionally uses Node's built-in runner */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { parseDateTime } from './deviceTime.mjs'

// 真实时刻 2026-07-10 13:21:42Z，即北京时间 2026-07-10 21:21:42
const REAL_INSTANT = 1783689702000
const LEGACY_TEXT = '2026-07-10 21:21:42'

test('parses both string and numeric timestamps', () => {
  // 后端 Long 经 ToStringSerializer 下发为字符串，也兼容数字
  assert.equal(parseDateTime(String(REAL_INSTANT))?.getTime(), REAL_INSTANT)
  assert.equal(parseDateTime(REAL_INSTANT)?.getTime(), REAL_INSTANT)
})

test('stays on the real instant whatever the device time zone is', () => {
  const offsetMinutes = -new Date(REAL_INSTANT).getTimezoneOffset()

  // 旧写法把无时区的墙钟串当设备本地时间解析，偏差恒等于「+08 与设备时区之差」
  const legacyDeviation = new Date(LEGACY_TEXT.replace(' ', 'T')).getTime() - REAL_INSTANT
  assert.equal(legacyDeviation, (480 - offsetMinutes) * 60000)

  assert.equal(parseDateTime(String(REAL_INSTANT))?.getTime(), REAL_INSTANT)
})

test('rejects missing and malformed values', () => {
  assert.equal(parseDateTime(null), null)
  assert.equal(parseDateTime(undefined), null)
  assert.equal(parseDateTime(''), null)
  assert.equal(parseDateTime('   '), null)
  assert.equal(parseDateTime('not-a-timestamp'), null)
  assert.equal(parseDateTime(Number.NaN), null)
  assert.equal(parseDateTime(null, 'also bad'), null)
})

test('falls back to the legacy wall clock text when the timestamp is missing', () => {
  // 旧服务端不下发时间戳时走这条路，解析结果与改动前一致（按设备本地时区解释）
  const fallback = parseDateTime(undefined, LEGACY_TEXT)
  assert.equal(fallback?.getTime(), new Date(LEGACY_TEXT.replace(' ', 'T')).getTime())

  // 时间戳存在时永远优先用它，不被兼容分支影响
  assert.equal(parseDateTime(String(REAL_INSTANT), LEGACY_TEXT)?.getTime(), REAL_INSTANT)
})

test('chat history pages read createdAtTimestamp and fall back to createdAt', () => {
  for (const page of ['../pages/chat-history/index.vue', '../pages/chat-history/detail.vue']) {
    const source = readFileSync(new URL(page, import.meta.url), 'utf8')

    assert.ok(source.includes('parseDateTime'), `${page} 未接入 parseDateTime`)
    assert.doesNotMatch(source, /chatTimeUtils/, `${page} 仍引用已删除的 chatTimeUtils`)
    assert.match(
      source,
      /formatTime\((\w+)\.createdAtTimestamp, \1\.createdAt\)/,
      `${page} 未把 createdAtTimestamp 与兼容字段一起传给 formatTime`,
    )
    assert.doesNotMatch(source, /new Date\(\w+\.createdAt\)/, `${page} 又在按本地时区解析墙钟串`)
  }
})

test('device page reads lastConnectedAtTimestamp through parseDateTime', () => {
  const source = readFileSync(new URL('../pages/device/index.vue', import.meta.url), 'utf8')

  assert.ok(source.includes('parseDateTime'), 'device/index.vue 未接入 parseDateTime')
  assert.doesNotMatch(source, /deviceTimeUtils/, 'device/index.vue 仍引用已删除的 deviceTimeUtils')
  assert.match(source, /formatTime\((\w+)\.lastConnectedAtTimestamp\)/, 'device/index.vue 未传 lastConnectedAtTimestamp')
})
