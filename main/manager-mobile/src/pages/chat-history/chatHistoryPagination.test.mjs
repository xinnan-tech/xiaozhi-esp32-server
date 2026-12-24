/* eslint-disable test/no-import-node-test -- uses the project's Node test runner */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { setImmediate as nextTurn } from 'node:timers/promises'
import { runInNewContext } from 'node:vm'
import { createAlova } from 'alova'
import ts from 'typescript'
import * as vue from 'vue'
import { compileScript, parse } from 'vue/compiler-sfc'

const filename = 'index.vue'
const source = readFileSync(new URL(filename, import.meta.url), 'utf8')
const { descriptor } = parse(source, { filename })
const script = compileScript(descriptor, { id: 'chat-history' })
const outputText = transpile(script.content)

function transpile(source) {
  return ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText
}

function createPage(getChatSessions) {
  const hooks = {}
  const modules = {
    'vue': { ...vue, onMounted: fn => hooks.mount = fn, onUnmounted: fn => hooks.unmount = fn },
    '@/api/chat-history/chat-history': { getChatSessions },
    '@/i18n': { t: key => key },
    '@/utils/deviceTime.mjs': {},
  }
  const exports = {}
  runInNewContext(outputText, {
    exports,
    require: name => modules[name],
    uni: { getWindowInfo: () => ({}), getSystemInfoSync: () => ({}) },
    onShow: fn => hooks.show = fn,
  })
  let actions
  const state = exports.default.setup({ agentId: 'demo' }, { expose: value => actions = value })
  return { hooks, actions, ids: () => Array.from(state.sessionList.value, row => row.sessionId) }
}

const sessions = Array.from({ length: 25 }, (_, index) => ({ sessionId: String(index + 1) }))
function pageOf(rows, page, limit) {
  return { total: rows.length, list: rows.slice((page - 1) * limit, page * limit) }
}

test('refreshing two full pages keeps each session once, then continues at the next page', async () => {
  const requests = []
  let rows = sessions.slice(0, 20)
  const { actions, hooks, ids } = createPage(async (_, { page, limit }) => {
    requests.push([page, limit])
    return pageOf(rows, page, limit)
  })

  await hooks.mount()
  await actions.loadMore()
  await actions.refresh()
  await actions.loadMore()
  assert.deepEqual(ids(), rows.map(row => row.sessionId))
  assert.deepEqual(requests, [[1, 10], [2, 10], [1, 10]])

  rows = [sessions[24], ...sessions.slice(0, 23)]
  hooks.show()
  await nextTurn()
  assert.deepEqual(ids(), rows.slice(0, 20).map(row => row.sessionId))
  await actions.loadMore()
  assert.deepEqual(ids(), rows.map(row => row.sessionId))
  assert.deepEqual(requests.slice(-2), [[1, 10], [3, 10]])
})

test('a new session between refresh and the next page does not displace or duplicate a row', async () => {
  const rows = [...sessions]
  const { actions, ids } = createPage(async (_, { page, limit }) => pageOf(rows, page, limit))
  await actions.refresh()
  await actions.loadMore()
  await actions.refresh()
  rows.unshift({ sessionId: 'new' })
  await actions.loadMore()
  assert.deepEqual(ids(), rows.map(row => row.sessionId))
})

test('a changed total reveals two new pages even without overlapping IDs', async () => {
  const rows = [...sessions]
  const { actions, ids } = createPage(async (_, { page, limit }) => pageOf(rows, page, limit))
  await actions.refresh()
  rows.unshift(...Array.from({ length: 20 }, (_, i) => ({ sessionId: `new-${i}` })))
  await actions.loadMore()
  assert.deepEqual(ids(), rows.slice(0, 20).map(row => row.sessionId))
})

test('a later session moving to the top is detected even when total is unchanged', async () => {
  const rows = [...sessions]
  const { actions, ids } = createPage(async (_, { page, limit }) => pageOf(rows, page, limit))
  await actions.refresh()
  await actions.loadMore()
  rows.unshift(rows.pop())
  await actions.loadMore()
  assert.deepEqual(ids(), rows.map(row => row.sessionId))
})

test('a second change during page repair does not leave a gap between pages', async () => {
  const rows = sessions.slice(0, 20)
  const requests = []
  const { actions, ids } = createPage(async (_, { page, limit }) => {
    requests.push(page)
    const result = pageOf(rows, page, limit)
    if (requests.length === 2)
      rows.unshift(rows.pop())
    return result
  })
  await actions.refresh()
  rows.unshift({ sessionId: 'new' })
  await actions.loadMore()
  assert.deepEqual(ids(), rows.slice(0, 20).map(row => row.sessionId))
  assert.deepEqual(requests, [1, 2, 1, 2])
  await actions.loadMore()
  assert.deepEqual(ids(), rows.map(row => row.sessionId))
})

test('when the entire first page has new messages the old second page cannot be trusted', async () => {
  const rows = sessions.map(row => ({ ...row, chatCount: 1 }))
  const { actions, ids } = createPage(async (_, { page, limit }) => pageOf(rows, page, limit))
  await actions.refresh()
  await actions.loadMore()
  const [moved] = rows.splice(14, 1)
  rows.splice(10, 0, { ...moved, chatCount: 2 })
  for (let i = 0; i < 10; i++)
    rows[i] = { ...rows[i], chatCount: 2 }
  await actions.refresh()
  await actions.loadMore()
  assert.deepEqual(ids(), rows.slice(0, 20).map(row => row.sessionId))
})

test('reaching the bottom during a refresh queues just one next page', async () => {
  const requests = []
  let finishRefresh
  const { actions, hooks, ids } = createPage(async (_, { page, limit }) => {
    requests.push(page)
    if (requests.length === 2)
      await new Promise(resolve => finishRefresh = resolve)
    return pageOf(sessions, page, limit)
  })
  await hooks.mount()
  hooks.show()
  const pending = [actions.loadMore(), actions.loadMore()]
  assert.deepEqual(requests, [1, 1])
  finishRefresh()
  await Promise.all(pending)
  await nextTurn()
  assert.deepEqual(requests, [1, 1, 2])
  assert.deepEqual(ids(), sessions.slice(0, 20).map(row => row.sessionId))
})

test('returning from detail after 30 pages checks only the first page and keeps the next page correct', async () => {
  const rows = Array.from({ length: 315 }, (_, i) => ({ sessionId: String(i) }))
  const requests = []
  const { actions, hooks, ids } = createPage(async (_, { page, limit }) => {
    requests.push([page, limit])
    return pageOf(rows, page, limit)
  })
  await hooks.mount()
  for (let page = 2; page <= 30; page++)
    await actions.loadMore()
  hooks.show()
  await nextTurn()
  assert.deepEqual(requests.slice(30), [[1, 10]])
  assert.deepEqual(ids(), rows.slice(0, 300).map(row => row.sessionId))
  await actions.loadMore()
  assert.deepEqual(requests.at(-1), [31, 10])
  assert.deepEqual(ids(), rows.slice(0, 310).map(row => row.sessionId))
})

test('a page requested before refresh cannot append stale sessions after it', async () => {
  let finishOldPage
  let rows = sessions
  const { actions, ids } = createPage(async (_, { page, limit }) => {
    const result = pageOf(rows, page, limit)
    if (page === 2)
      await new Promise(resolve => finishOldPage = resolve)
    return result
  })
  await actions.refresh()
  const oldPage = actions.loadMore()
  rows = sessions.slice(-3)
  await actions.refresh()
  finishOldPage()
  await oldPage
  await actions.loadMore()
  assert.deepEqual(ids(), rows.map(row => row.sessionId))
})

test('two overlapping refreshes get separate responses and only the latest one is displayed', async () => {
  const replies = []
  const http = createAlova({
    requestAdapter() {
      const result = new Promise(resolve => replies.push(resolve))
      return { response: () => result, headers: () => ({}), abort() {} }
    },
  })
  const api = readFileSync(new URL('../../api/chat-history/chat-history.ts', import.meta.url), 'utf8')
  const exports = {}
  runInNewContext(transpile(api), { exports, require: () => ({ http }) })
  const { actions, ids } = createPage(exports.getChatSessions)
  const old = actions.refresh()
  await nextTurn()
  const latest = actions.refresh()
  await nextTurn()
  assert.equal(replies.length, 2)
  replies[1](pageOf(sessions.slice(-1), 1, 10))
  await latest
  replies[0](pageOf(sessions, 1, 10))
  await old
  assert.deepEqual(ids(), ['25'])
})

test('leaving the tab cancels pending work even when the page keeps its show callback', async () => {
  let requests = 0
  let finishRefresh
  const { actions, hooks } = createPage(async (_, { page, limit }) => {
    if (++requests === 2)
      await new Promise(resolve => finishRefresh = resolve)
    return pageOf(sessions, page, limit)
  })
  await hooks.mount()
  const refresh = actions.refresh()
  const more = actions.loadMore()
  hooks.unmount()
  finishRefresh()
  await Promise.all([refresh, more])
  hooks.show()
  await nextTurn()
  assert.equal(requests, 2)
})
