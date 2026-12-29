-- 为智能体聊天历史记录添加音频ID索引
CREATE INDEX idx_ai_agent_chat_history_audio_id ON ai_agent_chat_history (audio_id);
