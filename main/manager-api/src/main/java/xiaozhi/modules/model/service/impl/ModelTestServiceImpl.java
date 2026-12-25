package xiaozhi.modules.model.service.impl;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.apache.commons.lang3.StringUtils;
import org.springframework.stereotype.Service;

import cn.hutool.http.HttpRequest;
import cn.hutool.http.HttpResponse;
import cn.hutool.json.JSONArray;
import cn.hutool.json.JSONObject;
import cn.hutool.json.JSONUtil;
import lombok.AllArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import xiaozhi.modules.model.dto.ModelTestResultDTO;
import xiaozhi.modules.model.entity.ModelConfigEntity;
import xiaozhi.modules.model.service.ModelConfigService;
import xiaozhi.modules.model.service.ModelTestService;

/**
 * 模型连通性测试实现：对 OpenAI 兼容的 LLM 配置发送一次最小 chat/completions 请求。
 * 使用 stream=true 流式请求，记录首个内容增量到达时间（TTFT）与整次请求总耗时。
 */
@Slf4j
@Service
@AllArgsConstructor
public class ModelTestServiceImpl implements ModelTestService {

    private static final int CONNECT_TIMEOUT_MS = 5000;
    private static final int READ_TIMEOUT_MS = 15000;
    private static final int STREAM_TOTAL_TIMEOUT_MS = 30000;
    private static final int MAX_ERROR_LENGTH = 300;
    private static final int MAX_STREAM_CHARS = 256 * 1024;

    // 需要禁用思考模式的平台域名及其对应参数（与 OpenAIStyleLLMServiceImpl 保持一致）
    private static final Map<String, Map<String, Object>> THINKING_DISABLED_DOMAINS = new LinkedHashMap<>();
    static {
        THINKING_DISABLED_DOMAINS.put("aliyuncs.com", Map.of("enable_thinking", false));
        Map<String, Object> thinkingDisabled = Map.of("thinking", Map.of("type", "disabled"));
        THINKING_DISABLED_DOMAINS.put("deepseek.com", thinkingDisabled);
        THINKING_DISABLED_DOMAINS.put("bigmodel.cn", thinkingDisabled);
        THINKING_DISABLED_DOMAINS.put("moonshot.cn", thinkingDisabled);
        THINKING_DISABLED_DOMAINS.put("volces.com", thinkingDisabled);
    }

    private final ModelConfigService modelConfigService;

    @Override
    public ModelTestResultDTO testModel(String id) {
        ModelTestResultDTO result = new ModelTestResultDTO();
        if (StringUtils.isBlank(id)) {
            result.setSuccess(false);
            result.setMessage("模型ID不能为空");
            return result;
        }

        // 注意：ModelConfigService.selectById 返回的是脱敏后的配置（api_key 中间为 *），
        // 这里必须取原始配置做真实连通测试；getModelByIdFromCache 内部走原始 DAO 且编辑时会清缓存。
        ModelConfigEntity entity = modelConfigService.getModelByIdFromCache(id);
        if (entity == null) {
            result.setSuccess(false);
            result.setMessage("模型配置不存在");
            return result;
        }
        if (StringUtils.isNotBlank(entity.getModelType()) && !"llm".equalsIgnoreCase(entity.getModelType())) {
            result.setSuccess(false);
            result.setMessage("当前仅支持测试 LLM 模型配置");
            return result;
        }
        JSONObject config = entity.getConfigJson();
        if (config == null) {
            result.setSuccess(false);
            result.setMessage("模型配置为空");
            return result;
        }
        return doTest(config);
    }

    private ModelTestResultDTO doTest(JSONObject config) {
        ModelTestResultDTO result = new ModelTestResultDTO();
        String configType = config.getStr("type");
        boolean ollama = "ollama".equalsIgnoreCase(configType);
        if (!ollama && !"openai".equalsIgnoreCase(configType)) {
            result.setSuccess(false);
            result.setMessage("当前仅支持测试 OpenAI 兼容（openai / ollama）模型配置");
            return result;
        }

        String baseUrl = config.getStr("base_url");
        if (StringUtils.isBlank(baseUrl)) {
            baseUrl = config.getStr("url");
        }
        String modelName = config.getStr("model_name");
        String apiKey = config.getStr("api_key");
        if (ollama) {
            baseUrl = normalizeOllamaBaseUrl(baseUrl);
            if (StringUtils.isBlank(apiKey)) {
                apiKey = "ollama";
            }
        }
        if (StringUtils.isBlank(baseUrl) || StringUtils.isBlank(modelName)) {
            result.setSuccess(false);
            result.setMessage("配置不完整：缺少 base_url 或 model_name");
            return result;
        }
        if (StringUtils.isBlank(apiKey)) {
            result.setSuccess(false);
            result.setMessage("配置不完整：缺少 api_key");
            return result;
        }

        String apiUrl = buildChatCompletionsUrl(baseUrl);

        Map<String, Object> requestBody = new HashMap<>();
        requestBody.put("model", modelName);
        requestBody.put("messages", List.of(Map.of("role", "user", "content", "ping")));
        requestBody.put("max_tokens", 16);
        requestBody.put("stream", true);
        applyThinkingDisabled(baseUrl, requestBody);

        log.debug("模型连通性测试请求: url={}, model={}, apiKeyLength={}", apiUrl, modelName, apiKey.length());

        long start = System.currentTimeMillis();
        try (HttpResponse response = HttpRequest.post(apiUrl)
                .header("Content-Type", "application/json")
                .header("Authorization", "Bearer " + apiKey)
                .header("Accept-Encoding", "identity")
                .body(JSONUtil.toJsonStr(requestBody))
                .setConnectionTimeout(CONNECT_TIMEOUT_MS)
                .setReadTimeout(READ_TIMEOUT_MS)
                // 异步模式：拿到响应头即返回，body 留待流式读取，用于测量首字延迟（TTFT）
                .executeAsync()) {
            int status = response.getStatus();
            result.setStatus(status);
            if (status < 200 || status >= 300) {
                String errorBody = safeReadBody(response);
                result.setLatencyMs(System.currentTimeMillis() - start);
                result.setSuccess(false);
                result.setMessage("接口返回状态码 " + status + ": " + extractError(errorBody));
                log.warn("模型连通性测试失败，状态码：{}，响应：{}", status, errorBody);
                return result;
            }
            return parseStreamResponse(response, start, result);
        } catch (Exception e) {
            result.setLatencyMs(System.currentTimeMillis() - start);
            result.setSuccess(false);
            result.setMessage("连接失败或超时: " + truncate(e.getMessage(), MAX_ERROR_LENGTH));
            log.warn("模型连通性测试连接失败: {}", e.getMessage());
            return result;
        }
    }

    /**
     * 解析流式（SSE）响应；若上游忽略 stream=true 返回普通 JSON，则回退为非流式解析。
     */
    private ModelTestResultDTO parseStreamResponse(HttpResponse response, long start, ModelTestResultDTO result)
            throws Exception {
        Long firstTokenMs = null;
        boolean sawChoice = false;
        boolean sawSseData = false;
        StringBuilder reply = new StringBuilder();
        StringBuilder raw = new StringBuilder();

        try (BufferedReader reader = new BufferedReader(
                new InputStreamReader(response.bodyStream(), StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) {
                long now = System.currentTimeMillis();
                if (now - start > STREAM_TOTAL_TIMEOUT_MS) {
                    result.setLatencyMs(now - start);
                    result.setSuccess(false);
                    result.setMessage("读取响应超时（超过 " + (STREAM_TOTAL_TIMEOUT_MS / 1000) + " 秒）");
                    return result;
                }
                if (raw.length() < MAX_STREAM_CHARS) {
                    raw.append(line).append('\n');
                }
                String trimmed = line.trim();
                if (trimmed.isEmpty() || trimmed.startsWith(":")) {
                    continue;
                }
                if (!trimmed.startsWith("data:")) {
                    continue;
                }
                sawSseData = true;
                String payload = trimmed.substring("data:".length()).trim();
                if ("[DONE]".equals(payload)) {
                    break;
                }
                JSONObject chunk;
                try {
                    chunk = JSONUtil.parseObj(payload);
                } catch (Exception ignored) {
                    // 忽略无法解析的保活/注释类数据
                    continue;
                }
                Object chunkError = chunk.get("error");
                if (chunkError != null && !"null".equalsIgnoreCase(String.valueOf(chunkError))) {
                    result.setLatencyMs(System.currentTimeMillis() - start);
                    result.setSuccess(false);
                    result.setMessage("接口返回错误: " + extractError(payload));
                    return result;
                }
                JSONArray choices = chunk.getJSONArray("choices");
                if (choices == null || choices.isEmpty()) {
                    continue;
                }
                sawChoice = true;
                JSONObject choice = choices.getJSONObject(0);
                JSONObject delta = choice == null ? null : choice.getJSONObject("delta");
                if (delta == null) {
                    continue;
                }
                String content = delta.getStr("content");
                String reasoning = delta.getStr("reasoning_content");
                if (StringUtils.isEmpty(reasoning)) {
                    // 部分 OpenAI 兼容网关（如 OmniRoute）将思考增量放在 delta.reasoning
                    reasoning = delta.getStr("reasoning");
                }
                if (firstTokenMs == null && (StringUtils.isNotEmpty(content) || StringUtils.isNotEmpty(reasoning))) {
                    firstTokenMs = System.currentTimeMillis() - start;
                }
                if (StringUtils.isNotEmpty(content)) {
                    reply.append(content);
                }
            }
        }

        long elapsed = System.currentTimeMillis() - start;
        result.setLatencyMs(elapsed);

        // 上游未按 SSE 返回（没有 data: 行）：按普通 JSON 响应解析
        if (!sawSseData) {
            return parseNonStreamBody(raw.toString(), result, elapsed);
        }
        if (!sawChoice) {
            result.setSuccess(false);
            result.setMessage("接口返回成功但未包含 choices，无法确认模型可用");
            return result;
        }
        result.setSuccess(true);
        result.setFirstTokenMs(firstTokenMs);
        result.setReply(reply.length() > 0 ? reply.toString() : null);
        result.setMessage("模型连通测试成功");
        return result;
    }

    private ModelTestResultDTO parseNonStreamBody(String body, ModelTestResultDTO result, long elapsed) {
        result.setLatencyMs(elapsed);
        try {
            JSONObject json = JSONUtil.parseObj(body);
            Object jsonError = json.get("error");
            if (jsonError != null && !"null".equalsIgnoreCase(String.valueOf(jsonError))) {
                result.setSuccess(false);
                result.setMessage("接口返回错误: " + extractError(body));
                return result;
            }
            JSONArray choices = json.getJSONArray("choices");
            if (choices != null && !choices.isEmpty()) {
                JSONObject choice = choices.getJSONObject(0);
                JSONObject message = choice == null ? null : choice.getJSONObject("message");
                result.setSuccess(true);
                result.setReply(message == null ? null : message.getStr("content"));
                result.setMessage("模型连通测试成功");
            } else {
                result.setSuccess(false);
                result.setMessage("接口返回成功但未包含 choices，无法确认模型可用");
            }
        } catch (Exception e) {
            result.setSuccess(false);
            result.setMessage("响应解析失败: " + truncate(e.getMessage(), MAX_ERROR_LENGTH));
        }
        return result;
    }

    private String safeReadBody(HttpResponse response) {
        try {
            return response.body();
        } catch (Exception e) {
            return "";
        }
    }

    private String buildChatCompletionsUrl(String baseUrl) {
        String url = baseUrl.trim();
        while (url.endsWith("/")) {
            url = url.substring(0, url.length() - 1);
        }
        if (!url.endsWith("/chat/completions")) {
            url = url + "/chat/completions";
        }
        return url;
    }

    /**
     * Ollama 的 OpenAI 兼容端点位于 {base_url}/v1 下（与 xiaozhi-server 侧 ollama provider 逻辑一致）：
     * 先去尾斜杠、再剥离用户误填的完整端点后缀，仅对不含路径的纯主机地址补 /v1。
     */
    private String normalizeOllamaBaseUrl(String baseUrl) {
        if (baseUrl == null) {
            return null;
        }
        String url = baseUrl.trim();
        if (url.isEmpty()) {
            return null;
        }
        while (url.endsWith("/")) {
            url = url.substring(0, url.length() - 1);
        }
        if (url.endsWith("/chat/completions")) {
            url = url.substring(0, url.length() - "/chat/completions".length());
            while (url.endsWith("/")) {
                url = url.substring(0, url.length() - 1);
            }
        }
        if (url.isEmpty()) {
            return null;
        }
        if (url.replaceFirst("^https?://[^/]+", "").isEmpty()) {
            url = url + "/v1";
        }
        return url;
    }

    private void applyThinkingDisabled(String baseUrl, Map<String, Object> requestBody) {
        for (Map.Entry<String, Map<String, Object>> entry : THINKING_DISABLED_DOMAINS.entrySet()) {
            if (baseUrl.contains(entry.getKey())) {
                requestBody.putAll(entry.getValue());
                break;
            }
        }
    }

    private String extractError(String body) {
        if (StringUtils.isBlank(body)) {
            return "无响应体";
        }
        try {
            JSONObject json = JSONUtil.parseObj(body);
            Object error = json.get("error");
            if (error instanceof JSONObject) {
                String message = ((JSONObject) error).getStr("message");
                if (StringUtils.isNotBlank(message)) {
                    return truncate(message, MAX_ERROR_LENGTH);
                }
            }
            for (String key : new String[]{"error_msg", "message", "msg"}) {
                String value = json.getStr(key);
                if (StringUtils.isNotBlank(value)) {
                    return truncate(value, MAX_ERROR_LENGTH);
                }
            }
        } catch (Exception ignored) {
            // 非 JSON 响应体，直接截断返回原文
        }
        return truncate(body, MAX_ERROR_LENGTH);
    }

    private String truncate(String text, int maxLength) {
        if (text == null) {
            return "";
        }
        String trimmed = text.trim();
        return trimmed.length() <= maxLength ? trimmed : trimmed.substring(0, maxLength) + "...";
    }
}
