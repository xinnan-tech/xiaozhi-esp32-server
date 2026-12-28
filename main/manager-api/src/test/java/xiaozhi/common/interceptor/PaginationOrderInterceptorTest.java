package xiaozhi.common.interceptor;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.baomidou.mybatisplus.core.metadata.OrderItem;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;

class PaginationOrderInterceptorTest {

    private final PaginationOrderInterceptor interceptor = new PaginationOrderInterceptor();

    @Test
    void removesUnsupportedOrderItemsFromPageParameterMap() {
        Page<Object> page = new Page<>(1, 10);
        page.addOrder(OrderItem.desc("create_date"), OrderItem.asc("(display_name)"));
        Map<String, Object> params = new HashMap<>();
        params.put("page", page);

        interceptor.beforeQuery(null, null, params, null, null, null);

        assertEquals(1, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
    }

    @Test
    void removesUnsupportedOrderItemsFromDirectPageParameter() {
        Page<Object> page = new Page<>(1, 10);
        page.addOrder(OrderItem.asc("created_at"), OrderItem.desc("created_at desc,display_name"));

        interceptor.beforeQuery(null, null, page, null, null, null);

        assertEquals(1, page.orders().size());
        assertEquals("created_at", page.orders().get(0).getColumn());
    }

    @Test
    void acceptsEmptyImmutableOrders() {
        Page<Object> page = new Page<>(1, 10);
        page.setOrders(List.of());

        interceptor.beforeQuery(null, null, page, null, null, null);

        assertTrue(page.orders().isEmpty());
    }

    @Test
    void keepsValidImmutableOrders() {
        Page<Object> page = new Page<>(1, 10);
        page.setOrders(List.of(OrderItem.asc("id")));

        interceptor.beforeQuery(null, null, page, null, null, null);

        assertEquals(1, page.orders().size());
        assertEquals("id", page.orders().get(0).getColumn());
        assertTrue(page.orders().get(0).isAsc());
    }

    @Test
    void clearsImmutableOrdersWhenNoneAreValid() {
        Page<Object> page = new Page<>(1, 10);
        page.setOrders(List.of(OrderItem.asc("(display_name)")));

        interceptor.beforeQuery(null, null, page, null, null, null);

        assertTrue(page.orders().isEmpty());
    }

    @Test
    void filtersImmutableOrdersPreservingPriorityAndDirection() {
        Page<Object> page = new Page<>(1, 10);
        page.setOrders(List.of(OrderItem.desc("create_date"), OrderItem.asc("(display_name)"), OrderItem.asc("id")));

        interceptor.beforeQuery(null, null, Map.of("page", page), null, null, null);

        assertEquals(2, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
        assertFalse(page.orders().get(0).isAsc());
        assertEquals("id", page.orders().get(1).getColumn());
        assertTrue(page.orders().get(1).isAsc());
    }

    @Test
    void keepsSupportedOrderItems() {
        Page<Object> page = new Page<>(1, 10);
        page.addOrder(OrderItem.desc("update_date"), OrderItem.asc("id"));

        interceptor.beforeQuery(null, null, page, null, null, null);

        assertEquals(2, page.orders().size());
        assertEquals("update_date", page.orders().get(0).getColumn());
        assertEquals("id", page.orders().get(1).getColumn());
    }
}
