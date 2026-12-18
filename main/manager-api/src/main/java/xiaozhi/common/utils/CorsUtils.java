package xiaozhi.common.utils;

import java.util.ArrayList;
import java.util.List;

import jakarta.servlet.http.HttpServletResponse;

/**
 * 跨域来源白名单工具。
 *
 * <p>背景：原先 manager-api 用 {@code allowedOriginPatterns("*") + allowCredentials(true)} 放行跨域，
 * 浏览器在「允许带凭据」时会把 {@code *} 换成请求方的实际 Origin，等价于对任意来源开放带凭据的跨域访问。
 * 这里改为显式白名单：未配置即不放行任何来源，配置了也只有名单内的来源能被放行。
 *
 * <p>与 Python 端（xiaozhi-server）的 {@code server.cors.allowed_origins} 是同一套思路，
 * 见上游 PR #3457。
 */
public final class CorsUtils {

    private CorsUtils() {
    }

    /**
     * 解析配置的来源白名单。
     *
     * <p>逗号分隔。空白项忽略；{@code *} 会被丢弃——「回显任意来源 + 允许带凭据」不是有效的放行方式，
     * 留着它等于没设白名单。
     *
     * @param raw 配置的原始字符串，可为 null
     * @return 允许的来源列表，永不为 null
     */
    public static List<String> parseAllowedOrigins(String raw) {
        List<String> origins = new ArrayList<>();
        if (raw == null || raw.isBlank()) {
            return origins;
        }
        for (String item : raw.split(",")) {
            String origin = item.trim();
            if (!origin.isEmpty() && !"*".equals(origin)) {
                origins.add(origin);
            }
        }
        return origins;
    }

    /**
     * 判断某个来源是否在白名单内。
     */
    public static boolean isOriginAllowed(String origin, List<String> allowedOrigins) {
        if (origin == null || origin.isBlank() || allowedOrigins == null || allowedOrigins.isEmpty()) {
            return false;
        }
        return allowedOrigins.contains(origin);
    }

    /**
     * 给响应补跨域头，仅当来源在白名单内。
     *
     * <p>Shiro 的 401 响应不经过 Spring 的 CORS 处理器，跨域前端读不到响应体就拿不到错误码，
     * 所以这里手工补头——但必须先过白名单，否则等于把「读任意来源的 401 响应」也放开了。
     */
    public static void applyCorsHeaders(HttpServletResponse response, String origin, List<String> allowedOrigins) {
        if (response == null || !isOriginAllowed(origin, allowedOrigins)) {
            return;
        }
        response.setHeader("Access-Control-Allow-Origin", origin);
        response.setHeader("Access-Control-Allow-Credentials", "true");
        response.addHeader("Vary", "Origin");
    }
}
