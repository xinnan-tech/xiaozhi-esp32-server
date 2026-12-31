package xiaozhi.common.utils;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletResponse;

class CorsUtilsTest {

    @Test
    void blankConfigMeansNoAllowedOrigin() {
        assertTrue(CorsUtils.parseAllowedOrigins(null).isEmpty());
        assertTrue(CorsUtils.parseAllowedOrigins("").isEmpty());
        assertTrue(CorsUtils.parseAllowedOrigins("   ").isEmpty());
    }

    @Test
    void wildcardIsRejected() {
        // 「回显任意来源 + 允许带凭据」不是有效的放行方式，等于没设白名单
        assertTrue(CorsUtils.parseAllowedOrigins("*").isEmpty());

        List<String> origins = CorsUtils.parseAllowedOrigins("https://a.example, *");
        assertFalse(origins.contains("*"));
        assertEquals(List.of("https://a.example"), origins);
    }

    @Test
    void parsesCommaSeparatedOrigins() {
        assertEquals(List.of("https://a.example", "http://b.example:8080"),
                CorsUtils.parseAllowedOrigins("https://a.example, http://b.example:8080"));
    }

    @Test
    void unknownOriginIsNotAllowed() {
        List<String> allowed = List.of("https://a.example");

        assertTrue(CorsUtils.isOriginAllowed("https://a.example", allowed));
        assertFalse(CorsUtils.isOriginAllowed("https://evil.example", allowed));
        assertFalse(CorsUtils.isOriginAllowed(null, allowed));
        assertFalse(CorsUtils.isOriginAllowed("", allowed));
        assertFalse(CorsUtils.isOriginAllowed("https://a.example", List.of()));
        assertFalse(CorsUtils.isOriginAllowed("https://a.example", null));
    }

    @Test
    void corsHeadersAreOnlyWrittenForAllowedOrigin() {
        MockHttpServletResponse blocked = new MockHttpServletResponse();
        CorsUtils.applyCorsHeaders(blocked, "https://evil.example", List.of("https://a.example"));
        assertNull(blocked.getHeader("Access-Control-Allow-Origin"));
        assertNull(blocked.getHeader("Access-Control-Allow-Credentials"));

        MockHttpServletResponse allowed = new MockHttpServletResponse();
        CorsUtils.applyCorsHeaders(allowed, "https://a.example", List.of("https://a.example"));
        assertEquals("https://a.example", allowed.getHeader("Access-Control-Allow-Origin"));
        assertEquals("true", allowed.getHeader("Access-Control-Allow-Credentials"));
        assertTrue(allowed.getHeaders("Vary").contains("Origin"));
    }

    @Test
    void noCorsHeadersWithoutAllowlist() {
        MockHttpServletResponse response = new MockHttpServletResponse();
        CorsUtils.applyCorsHeaders(response, "https://a.example", List.of());
        assertNull(response.getHeader("Access-Control-Allow-Origin"));
    }
}
