package xiaozhi.modules.agent.service.impl;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import xiaozhi.common.constant.Constant;
import xiaozhi.common.exception.RenException;
import xiaozhi.modules.agent.controller.AgentMcpAccessPointController;
import xiaozhi.modules.agent.service.AgentService;
import xiaozhi.modules.sys.service.SysParamsService;

class SharedMcpCatalogServiceTest {
    @Test
    void proxiesOnlyNamesWithAScopedCredentialAndAnEncodedServiceKey() throws Exception {
        var http = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var header = new AtomicReference<String>();
        var query = new AtomicReference<String>();
        var body = new AtomicReference<>("[\"Health.Check\"]");
        http.createContext("/internal/shared-mcp/catalog", exchange -> {
            header.set(exchange.getRequestHeaders().getFirst("Authorization"));
            query.set(exchange.getRequestURI().getRawQuery());
            byte[] bytes = body.get().getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, bytes.length);
            try (var out = exchange.getResponseBody()) { out.write(bytes); }
        });
        http.start();
        try {
            var params = mock(SysParamsService.class);
            when(params.getValue(Constant.SERVER_SECRET, true)).thenReturn("fixture");
            var catalog = new SharedMcpCatalogService("http://127.0.0.1:" + http.getAddress().getPort(), params);
            assertEquals(List.of("Health.Check"), catalog.list("H&Y"));
            assertEquals("server=H%26Y", query.get());
            assertEquals("Bearer 6c9f5a1c265213c2d9cd56c239311a572de71b55708d1bea48139e76296331da", header.get());
            body.set("{\"headers\":{}}");
            assertThrows(RenException.class, () -> catalog.list(null));
        } finally { http.stop(0); }
    }

    @Test
    void unauthorizedRoleCannotProbeAConfiguredService() {
        var catalog = mock(SharedMcpCatalogService.class);
        var controller = new AgentMcpAccessPointController(null, mock(AgentService.class), catalog);
        assertNotEquals(0, controller.getSharedMcpCatalog("not-my-agent", "huiyu").getCode());
        verifyNoInteractions(catalog);
    }
}
