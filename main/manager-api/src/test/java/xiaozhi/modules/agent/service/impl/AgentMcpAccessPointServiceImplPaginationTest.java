package xiaozhi.modules.agent.service.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.spy;

import java.util.ArrayList;
import java.util.LinkedList;
import java.util.List;
import java.util.Queue;
import java.util.function.Predicate;

import org.junit.jupiter.api.Test;
import org.mockito.MockedStatic;

import xiaozhi.modules.sys.utils.WebSocketClientManager;

class AgentMcpAccessPointServiceImplPaginationTest {

    private static final String AGENT_ID = "agent-id";
    private static final String INIT_RESPONSE =
            "{\"jsonrpc\":\"2.0\",\"id\":1,\"result\":{\"serverInfo\":{\"name\":\"t\",\"version\":\"0\"}}}";
    private static final String PAGE_ONE =
            "{\"jsonrpc\":\"2.0\",\"id\":2,\"result\":{\"tools\":[{\"name\":\"beta\"},{\"name\":\"alpha\"}],\"nextCursor\":\"c1\"}}";
    private static final String PAGE_TWO =
            "{\"jsonrpc\":\"2.0\",\"id\":2,\"result\":{\"tools\":[{\"name\":\"gamma\"}]}}";
    private static final String ENDLESS_PAGE =
            "{\"jsonrpc\":\"2.0\",\"id\":2,\"result\":{\"tools\":[{\"name\":\"alpha\"}],\"nextCursor\":\"same\"}}";

    /** 脚本化假接入点：按发送的 JSON-RPC 请求回放响应，并记录全部发送内容 */
    private static final class ScriptedEndpoint {
        final List<String> sent = new ArrayList<>();
        final Queue<String> pending = new LinkedList<>();
        final String toolsPageForCursor;
        final String toolsPageForFirst;

        ScriptedEndpoint(String firstPage, String cursorPage) {
            this.toolsPageForFirst = firstPage;
            this.toolsPageForCursor = cursorPage;
        }

        void onSend(String message) {
            sent.add(message);
            if (message.contains("\"method\":\"initialize\"")) {
                pending.offer(INIT_RESPONSE);
            } else if (message.contains("\"method\":\"tools/list\"")) {
                pending.offer(message.contains("\"cursor\"") ? toolsPageForCursor : toolsPageForFirst);
            }
        }

        List<String> drainUntil(Predicate<String> predicate) {
            List<String> collected = new ArrayList<>();
            while (!pending.isEmpty()) {
                String message = pending.poll();
                collected.add(message);
                if (predicate.test(message)) {
                    return collected;
                }
            }
            return collected;
        }

        long toolsListCount() {
            return sent.stream().filter(m -> m.contains("\"method\":\"tools/list\"")).count();
        }
    }

    private WebSocketClientManager scriptedManager(ScriptedEndpoint endpoint) throws Exception {
        WebSocketClientManager manager = mock(WebSocketClientManager.class);
        doAnswer(invocation -> {
            endpoint.onSend(invocation.getArgument(0));
            return null;
        }).when(manager).sendText(anyString());
        doAnswer(invocation -> {
            @SuppressWarnings("unchecked")
            Predicate<String> predicate = (Predicate<String>) invocation.getArgument(0);
            return endpoint.drainUntil(predicate);
        }).when(manager).listenerWithoutClose(any(Predicate.class));
        return manager;
    }

    private AgentMcpAccessPointServiceImpl serviceWith(WebSocketClientManager manager) {
        AgentMcpAccessPointServiceImpl service = spy(new AgentMcpAccessPointServiceImpl(null));
        doReturn("ws://127.0.0.1:8000/call/endpoint").when(service).getAgentMcpAccessAddress(AGENT_ID);
        return service;
    }

    @Test
    void collectsToolsAcrossCursorPages() throws Exception {
        ScriptedEndpoint endpoint = new ScriptedEndpoint(PAGE_ONE, PAGE_TWO);
        WebSocketClientManager manager = scriptedManager(endpoint);

        List<String> tools;
        try (MockedStatic<WebSocketClientManager> staticMock = mockStatic(WebSocketClientManager.class)) {
            staticMock.when(() -> WebSocketClientManager.build(any(WebSocketClientManager.Builder.class)))
                    .thenReturn(manager);
            tools = serviceWith(manager).getAgentMcpToolsList(AGENT_ID);
        }

        assertEquals(List.of("alpha", "beta", "gamma"), tools);
        assertEquals(2, endpoint.toolsListCount());
        // 第二次请求必须携带服务端返回的 cursor
        assertEquals(true, endpoint.sent.stream()
                .filter(m -> m.contains("\"method\":\"tools/list\""))
                .allMatch(m -> !m.contains("\"cursor\"") || m.contains("c1")));
    }

    @Test
    void stopsAfterMaxPagesWhenCursorNeverEnds() throws Exception {
        ScriptedEndpoint endpoint = new ScriptedEndpoint(ENDLESS_PAGE, ENDLESS_PAGE);
        WebSocketClientManager manager = scriptedManager(endpoint);

        List<String> tools;
        try (MockedStatic<WebSocketClientManager> staticMock = mockStatic(WebSocketClientManager.class)) {
            staticMock.when(() -> WebSocketClientManager.build(any(WebSocketClientManager.Builder.class)))
                    .thenReturn(manager);
            tools = serviceWith(manager).getAgentMcpToolsList(AGENT_ID);
        }

        assertEquals(List.of("alpha"), tools);
        assertEquals(50, endpoint.toolsListCount());
    }
}
