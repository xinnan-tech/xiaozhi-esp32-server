package xiaozhi.modules.model.dto;

import java.io.Serial;
import java.io.Serializable;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

@Data
@Schema(description = "模型连通性测试结果")
public class ModelTestResultDTO implements Serializable {

    @Serial
    private static final long serialVersionUID = 1L;

    @Schema(description = "是否通过")
    private boolean success;

    @Schema(description = "结果说明")
    private String message;

    @Schema(description = "总耗时(毫秒，从发出请求到流式响应结束)")
    private Long latencyMs;

    @Schema(description = "首字延迟(毫秒，流式响应首个内容增量到达时间；非流式响应或未取到内容时为空)")
    private Long firstTokenMs;

    @Schema(description = "上游 HTTP 状态码")
    private Integer status;

    @Schema(description = "模型回复内容(成功时返回)")
    private String reply;
}
