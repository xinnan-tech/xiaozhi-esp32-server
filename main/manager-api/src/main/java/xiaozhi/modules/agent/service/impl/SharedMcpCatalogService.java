package xiaozhi.modules.agent.service.impl;

import cn.hutool.crypto.SecureUtil;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import xiaozhi.common.constant.Constant;
import xiaozhi.common.exception.RenException;
import xiaozhi.modules.sys.service.SysParamsService;

/** 只读目录代理。目标由部署配置决定，角色页只能指定服务键。 */
@Service
public class SharedMcpCatalogService {
    private static final ObjectMapper JSON = new ObjectMapper();
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3))
            .followRedirects(HttpClient.Redirect.NEVER).build();
    private final String catalogUrl;
    private final SysParamsService params;

    public SharedMcpCatalogService(@Value("${XIAOZHI_SHARED_MCP_BASE_URL:http://127.0.0.1:8003}") String baseUrl,
            SysParamsService params) {
        this.catalogUrl = baseUrl.replaceFirst("/+$", "") + "/internal/shared-mcp/catalog";
        this.params = params;
    }

    public List<String> list(String server) {
        String secret = params.getValue(Constant.SERVER_SECRET, true);
        if (secret == null || secret.isBlank()) throw new RenException("共享 MCP 目录未配置");
        String target = server == null ? catalogUrl : catalogUrl + "?server=" + URLEncoder.encode(server, StandardCharsets.UTF_8);
        try {
            String token = SecureUtil.hmacSha256(secret).digestHex("shared-mcp-catalog:v1");
            HttpRequest request = HttpRequest.newBuilder(URI.create(target)).timeout(Duration.ofSeconds(15))
                    .header("Authorization", "Bearer " + token).GET().build();
            var response = http.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            if (response.statusCode() != 200) throw new RenException("共享 MCP 目录查询失败");
            JsonNode data = JSON.readTree(response.body());
            if (data == null || !data.isArray()) throw new RenException("共享 MCP 目录格式错误");
            List<String> names = new ArrayList<>();
            for (JsonNode item : data) {
                if (!item.isTextual() || item.textValue().isBlank()) throw new RenException("共享 MCP 目录格式错误");
                names.add(item.textValue());
            }
            return names;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new RenException("共享 MCP 目录查询中断");
        } catch (IOException | IllegalArgumentException e) {
            throw new RenException("共享 MCP 目录不可用");
        }
    }
}
