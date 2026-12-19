package xiaozhi.modules.model.service;

import cn.hutool.crypto.SecureUtil;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import xiaozhi.common.constant.Constant;
import xiaozhi.common.exception.RenException;
import xiaozhi.modules.model.entity.ModelConfigEntity;
import xiaozhi.modules.sys.service.SysParamsService;

@Service
public class ModelTestService {
    private static final ObjectMapper JSON = new ObjectMapper();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3))
            .followRedirects(HttpClient.Redirect.NEVER).build();
    private final ModelConfigService modelConfigService;
    private final SysParamsService params;
    private final String testUrl;

    public ModelTestService(ModelConfigService modelConfigService, SysParamsService params,
            @Value("${XIAOZHI_MODEL_TEST_BASE_URL:http://127.0.0.1:8003}") String baseUrl) {
        this.modelConfigService = modelConfigService;
        this.params = params;
        this.testUrl = baseUrl.replaceFirst("/+$", "") + "/internal/models/test";
    }

    public JsonNode test(String id, String requestedType, JsonNode input) {
        ModelConfigEntity model = modelConfigService.getModelByIdFromCache(id);
        if (model == null || !requestedType.equalsIgnoreCase(model.getModelType())) {
            throw new RenException("模型配置不存在或类别不匹配");
        }
        if (!"vad".equals(requestedType) && !"asr".equals(requestedType)
                && !"llm".equals(requestedType) && !"tts".equals(requestedType) && !"intent".equals(requestedType)) {
            throw new RenException("该模型类别暂不支持测试");
        }
        String secret = params.getValue(Constant.SERVER_SECRET, true);
        if (secret == null || secret.isBlank()) throw new RenException("语音服务鉴权未配置");
        try {
            ObjectNode payload = JSON.createObjectNode();
            payload.put("modelType", requestedType);
            if (model.getConfigJson() == null || model.getConfigJson().getStr("type") == null) {
                throw new RenException("模型供应器配置缺少 type");
            }
            String providerType = model.getConfigJson().getStr("type");
            payload.put("providerType", providerType);
            if ("intent".equals(requestedType)) {
                payload.putObject("config");
                if (!"nointent".equals(providerType)) {
                    String llmId = "intent_llm".equals(providerType) ? model.getConfigJson().getStr("llm") : null;
                    if ((llmId == null || llmId.isBlank()) && input != null && input.path("llmId").isTextual()) {
                        llmId = input.path("llmId").asText();
                    }
                    ModelConfigEntity llm = modelConfigService.getModelByIdFromCache(llmId);
                    if (llm == null || !"LLM".equalsIgnoreCase(llm.getModelType()) || llm.getConfigJson() == null) {
                        throw new RenException("请选择有效的测试大语言模型，或检查意图识别绑定的模型");
                    }
                    payload.set("llmConfig", JSON.readTree(llm.getConfigJson().toString()));
                }
            } else {
                payload.set("config", JSON.readTree(model.getConfigJson().toString()));
            }
            if (input != null) {
                if (input.has("text")) payload.set("text", input.get("text"));
                if (input.has("audio")) payload.set("audio", input.get("audio"));
            }
            String token = SecureUtil.hmacSha256(secret).digestHex("model-test:v1");
            HttpRequest request = HttpRequest.newBuilder(URI.create(testUrl)).timeout(Duration.ofSeconds(75))
                    .header("Authorization", "Bearer " + token).header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(JSON.writeValueAsString(payload), StandardCharsets.UTF_8))
                    .build();
            HttpResponse<String> response = http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            JsonNode body = JSON.readTree(response.body());
            if (response.statusCode() != 200) {
                String message = body != null && body.has("message") ? body.get("message").asText() : "模型测试失败";
                throw new RenException(message);
            }
            return body;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new RenException("模型测试已中断");
        } catch (IOException | IllegalArgumentException e) {
            throw new RenException("语音服务暂不可用，请检查语音服务状态");
        }
    }
}
