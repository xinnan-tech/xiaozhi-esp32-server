package xiaozhi.modules.security.config;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.lang.reflect.Method;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;

/**
 * WebMvcConfig 的跨域配置必须是显式来源白名单，不能是通配符。
 */
class CorsAllowlistTest {

    /**
     * CorsRegistry.getCorsConfigurations() 是 protected，用反射取出来断言。
     */
    @SuppressWarnings("unchecked")
    private Map<String, CorsConfiguration> corsConfigurations(CorsRegistry registry) throws Exception {
        Method method = CorsRegistry.class.getDeclaredMethod("getCorsConfigurations");
        method.setAccessible(true);
        return (Map<String, CorsConfiguration>) method.invoke(registry);
    }

    private CorsRegistry registryFor(String allowedOrigins) {
        WebMvcConfig config = new WebMvcConfig();
        ReflectionTestUtils.setField(config, "corsAllowedOrigins", allowedOrigins);
        CorsRegistry registry = new CorsRegistry();
        config.addCorsMappings(registry);
        return registry;
    }

    @Test
    void noAllowlistRegistersNoCorsMapping() throws Exception {
        assertTrue(corsConfigurations(registryFor("")).isEmpty());
        assertTrue(corsConfigurations(registryFor("   ")).isEmpty());
        assertTrue(corsConfigurations(registryFor("*")).isEmpty());
    }

    @Test
    void allowlistRegistersExplicitOrigins() throws Exception {
        Map<String, CorsConfiguration> configurations = corsConfigurations(
                registryFor("https://a.example, http://b.example:8080"));

        assertEquals(1, configurations.size());
        CorsConfiguration corsConfiguration = configurations.get("/**");
        assertEquals(List.of("https://a.example", "http://b.example:8080"),
                corsConfiguration.getAllowedOrigins());
        // 不能再有通配符的来源模式
        assertNull(corsConfiguration.getAllowedOriginPatterns());
        assertTrue(corsConfiguration.getAllowCredentials());
    }
}
