package xiaozhi.modules.agent.dto;

import java.time.LocalDateTime;

import lombok.Data;

/**
 * 智能体会话列表DTO
 */
@Data
public class AgentChatSessionDTO {
    /**
     * 会话ID
     */
    private String sessionId;

    /**
     * 会话时间
     */
    private LocalDateTime createdAt;

    /**
     * 会话时间（UTC毫秒时间戳，供前端按本地时区显示）
     */
    private Long createdAtTimestamp;

    /**
     * 聊天条数
     */
    private Integer chatCount;

    /**
     * 会话标题
     */
    private String title;
}