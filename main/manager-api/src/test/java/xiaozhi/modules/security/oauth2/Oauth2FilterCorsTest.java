package xiaozhi.modules.security.oauth2;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.util.List;
import java.util.Locale;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.context.ApplicationContext;
import org.springframework.context.MessageSource;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import xiaozhi.common.utils.SpringContextUtils;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * Oauth2Filter 的 401 响应只能对来源白名单内的跨域请求回显 Origin。
 *
 * <p>放在同包是为了能直接调用 protected 的 onAccessDenied。
 */
class Oauth2FilterCorsTest {

    /**
     * 401 响应体走 Result.error(ErrorCode)，会经 MessageUtils 取国际化消息，
     * 需要一个 messageSource bean；这里用 mock 顶上，不起 Spring 上下文。
     */
    @BeforeEach
    void setUp() {
        MessageSource messageSource = mock(MessageSource.class);
        when(messageSource.getMessage(anyString(), any(), any(Locale.class))).thenReturn("未授权");
        ApplicationContext context = mock(ApplicationContext.class);
        when(context.getBean("messageSource")).thenReturn(messageSource);
        SpringContextUtils.applicationContext = context;
    }

    private MockHttpServletResponse unauthorizedFor(List<String> allowedOrigins, String origin) throws Exception {
        Oauth2Filter filter = new Oauth2Filter(allowedOrigins);
        MockHttpServletRequest request = new MockHttpServletRequest();
        if (origin != null) {
            request.addHeader("Origin", origin);
        }
        MockHttpServletResponse response = new MockHttpServletResponse();

        filter.onAccessDenied(request, response);

        assertNotNull(response.getContentAsString());
        return response;
    }

    @Test
    void unauthorizedResponseEchoesAllowedOrigin() throws Exception {
        MockHttpServletResponse response = unauthorizedFor(List.of("https://console.example"),
                "https://console.example");

        assertEquals("https://console.example", response.getHeader("Access-Control-Allow-Origin"));
        assertEquals("true", response.getHeader("Access-Control-Allow-Credentials"));
    }

    @Test
    void unauthorizedResponseDoesNotEchoUnknownOrigin() throws Exception {
        MockHttpServletResponse response = unauthorizedFor(List.of("https://console.example"),
                "https://evil.example");

        assertNull(response.getHeader("Access-Control-Allow-Origin"));
        assertNull(response.getHeader("Access-Control-Allow-Credentials"));
    }

    @Test
    void unauthorizedResponseHasNoCorsHeadersWithoutAllowlist() throws Exception {
        MockHttpServletResponse response = unauthorizedFor(List.of(), "https://console.example");

        assertNull(response.getHeader("Access-Control-Allow-Origin"));
    }

    @Test
    void sameOriginRequestIsUnaffected() throws Exception {
        MockHttpServletResponse response = unauthorizedFor(List.of("https://console.example"), null);

        assertNull(response.getHeader("Access-Control-Allow-Origin"));
    }
}
