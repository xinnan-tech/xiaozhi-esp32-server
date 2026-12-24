<script lang="ts" setup>
import type { ChatSession, ChatSessionsResponse } from '@/api/chat-history/types'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { getChatSessions } from '@/api/chat-history/chat-history'
import { t } from '@/i18n'
import { parseDateTime } from '@/utils/deviceTime.mjs'

defineOptions({
  name: 'ChatHistory',
})

const props = withDefaults(defineProps<Props>(), {
  agentId: 'default',
})

// 接收props
interface Props {
  agentId?: string
}

// 获取屏幕边界到安全区域距离
let safeAreaInsets: any
let systemInfo: any

// #ifdef MP-WEIXIN
systemInfo = uni.getWindowInfo()
safeAreaInsets = systemInfo.safeArea
  ? {
      top: systemInfo.safeArea.top,
      right: systemInfo.windowWidth - systemInfo.safeArea.right,
      bottom: systemInfo.windowHeight - systemInfo.safeArea.bottom,
      left: systemInfo.safeArea.left,
    }
  : null
// #endif

// #ifndef MP-WEIXIN
systemInfo = uni.getSystemInfoSync()
safeAreaInsets = systemInfo.safeAreaInsets
// #endif

// 聊天会话数据
const sessionList = ref<ChatSession[]>([])
const loadingPage = ref(0)
const loading = computed(() => loadingPage.value === 1)
const loadingMore = computed(() => loadingPage.value > 1)
const total = ref<number | null>(null)
const hasMore = computed(() => total.value !== null && sessionList.value.length < total.value)
const pageSize = 10
let latestRequest = 0
let pendingLoadMore = false

// 使用传入的智能体ID
const currentAgentId = computed(() => {
  return props.agentId
})

function refreshedSessions(first: ChatSessionsResponse) {
  const previous = sessionList.value
  const last = first.list[pageSize - 1]
  if (!last || previous.length <= pageSize || total.value === null || first.total < total.value)
    return first.list

  // 首页最后一条仍在原首页且没有新消息，才能接上它后面的旧记录。
  const old = previous.slice(0, pageSize).find(row => row.sessionId === last.sessionId)
  if (!old || old.chatCount !== last.chatCount || old.createdAtTimestamp !== last.createdAtTimestamp)
    return first.list

  const ids = new Set(first.list.map(row => row.sessionId))
  const merged = first.list.concat(previous.filter(row => !ids.has(row.sessionId)))
  // 保留已展开的页数。最后一页未满时，不能用不完整的中间页继续翻页。
  const count = Math.min(first.total, Math.ceil(previous.length / pageSize) * pageSize)
  return merged.length < count ? first.list : merged.slice(0, count)
}

function canAppend(previous: ChatSession[], expectedTotal: number | null, next: ChatSessionsResponse) {
  if (next.total !== expectedTotal)
    return false
  const ids = new Set(next.list.map(row => row.sessionId))
  return !previous.some(row => ids.has(row.sessionId))
}

async function loadChatSessions(page: number) {
  const request = ++latestRequest
  loadingPage.value = page
  try {
    // 检查是否有当前选中的智能体
    if (!currentAgentId.value) {
      console.warn(t('chatHistory.noSelectedAgent'))
      sessionList.value = []
      total.value = null
      return
    }

    const fetchPage = (page: number) => getChatSessions(currentAgentId.value, { page, limit: pageSize })
    const response = await fetchPage(page)
    if (request !== latestRequest)
      return

    if (page === 1) {
      sessionList.value = refreshedSessions(response)
      total.value = response.total
    }
    else if (canAppend(sessionList.value, total.value, response)) {
      sessionList.value.push(...response.list)
    }
    else {
      // 翻页时顺序发生变化。先更新首页，再重读一次目标页，避免把旧页拼到新首页后漏掉会话。
      const first = await fetchPage(1)
      if (request !== latestRequest)
        return

      const updated = refreshedSessions(first)
      const next = updated.length === (page - 1) * pageSize && updated.length < first.total
        ? await fetchPage(page)
        : null
      if (request !== latestRequest)
        return

      sessionList.value = next && canAppend(updated, first.total, next)
        ? updated.concat(next.list)
        : first.list
      total.value = first.total
    }
  }
  catch (error) {
    if (request === latestRequest)
      console.error(t('chatHistory.getChatSessionsFailed'), error)
  }
  finally {
    if (request === latestRequest) {
      loadingPage.value = 0
      if (pendingLoadMore) {
        pendingLoadMore = false
        await loadMore()
      }
    }
  }
}

function refresh() {
  return loadChatSessions(1)
}

// 暴露给父组件的加载更多方法
async function loadMore() {
  if (loading.value) {
    pendingLoadMore = true
    return
  }
  if (hasMore.value && !loadingMore.value)
    await loadChatSessions(Math.floor(sessionList.value.length / pageSize) + 1)
}

// 格式化时间
function formatTime(timestamp: number | string, legacyText?: string) {
  const date = parseDateTime(timestamp, legacyText)
  if (!date) {
    return t('chatHistory.unknownTime')
  }

  const now = new Date()
  const diff = now.getTime() - date.getTime()

  // 小于1分钟
  if (diff < 60000)
    return t('chatHistory.justNow')

  // 小于1小时
  if (diff < 3600000)
    return t('chatHistory.minutesAgo', { minutes: Math.floor(diff / 60000) })

  // 小于1天（24小时）
  if (diff < 86400000)
    return t('chatHistory.hoursAgo', { hours: Math.floor(diff / 3600000) })

  // 小于7天
  if (diff < 604800000) {
    const days = Math.floor(diff / 86400000)
    return t('chatHistory.daysAgo', { days })
  }

  // 超过7天，显示具体日期
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  const currentYear = now.getFullYear()

  // 如果是当前年份，不显示年份
  if (year === currentYear) {
    return `${month}-${day}`
  }

  return `${year}-${month}-${day}`
}

// 进入聊天详情
function goToChatDetail(session: ChatSession) {
  uni.navigateTo({
    url: `/pages/chat-history/detail?sessionId=${session.sessionId}&agentId=${currentAgentId.value}`,
  })
}

onMounted(refresh)

// 切换标签会销毁列表，但 uni-app 仍可能在页面返回时调用旧的 onShow。
onUnmounted(() => {
  latestRequest++
  pendingLoadMore = false
  total.value = null
  sessionList.value = []
})

onShow(() => {
  if (total.value !== null) {
    refresh()
  }
})

// 暴露方法给父组件
defineExpose({
  refresh,
  loadMore,
})
</script>

<template>
  <view class="chat-history-container" style="background: #f5f7fb; min-height: 100%;">
    <!-- 加载状态 -->
    <view v-if="loading && sessionList.length === 0" class="loading-container">
      <wd-loading color="#336cff" />
      <text class="loading-text">
        {{ t('chatHistory.loading') }}
      </text>
    </view>

    <!-- 会话列表 -->
    <view v-else-if="sessionList.length > 0" class="session-container">
      <!-- 聊天会话列表 -->
      <view class="session-list">
        <view
          v-for="session in sessionList"
          :key="session.sessionId"
          class="session-item"
          @click="goToChatDetail(session)"
        >
          <view class="session-card">
            <view class="session-info">
              <view class="session-header">
                <text class="session-title">
                  {{ session.title || `${t('chatHistory.conversationRecord')} ${session.sessionId.substring(0, 8)}...` }}
                </text>
                <text class="session-time">
                  {{ formatTime(session.createdAtTimestamp, session.createdAt) }}
                </text>
              </view>
              <view class="session-meta">
                <text class="chat-count">
                  {{ t('chatHistory.totalChats', { count: session.chatCount }) }}
                </text>
              </view>
            </view>
            <wd-icon name="arrow-right" custom-class="arrow-icon" />
          </view>
        </view>
      </view>

      <!-- 加载更多状态 -->
      <view v-if="loadingMore" class="loading-more">
        <wd-loading color="#336cff" size="24" />
        <text class="loading-more-text">
          {{ t('chatHistory.loading') }}
        </text>
      </view>

      <!-- 没有更多数据 -->
      <view v-else-if="!hasMore && sessionList.length > 0" class="no-more">
        <text class="no-more-text">
          {{ t('chatHistory.noMoreData') }}
        </text>
      </view>
    </view>

    <!-- 空状态 -->
    <view v-else-if="!loading" class="empty-state">
      <wd-icon name="chat" custom-class="empty-icon" />
      <text class="empty-text">
        {{ t('chatHistory.noChatRecords') }}
      </text>
      <text class="empty-desc">
        {{ t('chatHistory.chatRecordsDescription') }}
      </text>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.chat-history-container {
  position: relative;
}

.loading-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 100rpx 40rpx;
}

.loading-text {
  margin-top: 20rpx;
  font-size: 28rpx;
  color: #666666;
}

.loading-more {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 30rpx;
  gap: 16rpx;

  .loading-more-text {
    font-size: 26rpx;
    color: #666666;
  }
}

.no-more {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 30rpx;

  .no-more-text {
    font-size: 26rpx;
    color: #999999;
  }
}

.navbar-section {
  background: #ffffff;
}

.status-bar {
  background: #ffffff;
  width: 100%;
}

.session-list {
  display: flex;
  flex-direction: column;
  gap: 24rpx;
  padding: 20rpx;
  box-sizing: border-box;
}

.session-item {
  background: #fbfbfb;
  border-radius: 20rpx;
  box-shadow: 0 2rpx 12rpx rgba(0, 0, 0, 0.04);
  border: 1rpx solid #eeeeee;
  overflow: hidden;
  cursor: pointer;
  transition: all 0.2s ease;

  &:active {
    background: #f8f9fa;
  }
}

.session-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 32rpx;

  .session-info {
    width: 94%;

    .session-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12rpx;

      .session-title {
        font-size: 32rpx;
        font-weight: 600;
        color: #232338;
        width: 70%;
        word-break: break-all;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }

      .session-time {
        font-size: 24rpx;
        color: #9d9ea3;
      }
    }

    .session-meta {
      .chat-count {
        font-size: 28rpx;
        color: #65686f;
      }
    }
  }

  :deep(.arrow-icon) {
    font-size: 24rpx;
    color: #c7c7cc;
    margin-left: 16rpx;
  }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 100rpx 40rpx;
  text-align: center;

  :deep(.empty-icon) {
    font-size: 120rpx;
    color: #d9d9d9;
    margin-bottom: 32rpx;
  }

  .empty-text {
    font-size: 32rpx;
    color: #666666;
    margin-bottom: 16rpx;
    font-weight: 500;
  }

  .empty-desc {
    font-size: 26rpx;
    color: #999999;
    line-height: 1.5;
  }
}
</style>
