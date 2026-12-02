// 聊天会话列表项
export interface ChatSession {
  sessionId: string
  createdAtTimestamp: number | string | null // 毫秒时间戳，后端以字符串下发
  /** @deprecated 旧服务端才有，兼容用，新代码读 createdAtTimestamp */
  createdAt?: string | null
  chatCount: number
  title: string
}

// 聊天会话列表响应
export interface ChatSessionsResponse {
  total: number
  list: ChatSession[]
}

// 聊天消息
export interface ChatMessage {
  createdAtTimestamp: number | string | null // 毫秒时间戳，后端以字符串下发
  /** @deprecated 旧服务端才有，兼容用，新代码读 createdAtTimestamp */
  createdAt?: string | null
  chatType: 1 | 2 | 3 // 1是用户，2是AI，3是参数说明
  content: string
  audioId: string | null
  macAddress: string
}

// 用户消息内容（需要解析JSON）
export interface UserMessageContent {
  speaker: string
  content: string
}

// 获取聊天会话列表参数
export interface GetSessionsParams {
  page: number
  limit: number
}

// 音频播放相关
export interface AudioResponse {
  data: string // 音频下载ID
}
