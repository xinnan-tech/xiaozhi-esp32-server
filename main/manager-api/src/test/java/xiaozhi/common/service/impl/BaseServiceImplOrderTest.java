package xiaozhi.common.service.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.apache.ibatis.builder.MapperBuilderAssistant;
import org.apache.ibatis.logging.nologging.NoLoggingImpl;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import com.baomidou.mybatisplus.core.MybatisConfiguration;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.baomidou.mybatisplus.core.metadata.IPage;
import com.baomidou.mybatisplus.core.metadata.TableInfoHelper;

import xiaozhi.common.constant.Constant;

class BaseServiceImplOrderTest {

    @BeforeAll
    static void initTableInfo() {
        TableInfoHelper.initTableInfo(new MapperBuilderAssistant(new MybatisConfiguration(), ""), OrderTestEntity.class);
    }

    private final OrderTestService service = new OrderTestService();

    @Test
    void keepsSupportedOrderField() {
        Map<String, Object> params = params("create_date", "desc");

        IPage<OrderTestEntity> page = service.getOrderPage(params, "id", true);

        assertEquals(1, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
        assertFalse(page.orders().get(0).isAsc());
    }

    @Test
    void resolvesColumnNameIgnoringCase() {
        IPage<OrderTestEntity> byKey = service.getOrderPage(params("ID", "asc"), "create_date", false);
        assertEquals(1, byKey.orders().size());
        assertEquals("id", byKey.orders().get(0).getColumn());
        assertTrue(byKey.orders().get(0).isAsc());

        IPage<OrderTestEntity> byColumn = service.getOrderPage(params("CREATE_DATE", "desc"), "id", true);
        assertEquals(1, byColumn.orders().size());
        assertEquals("create_date", byColumn.orders().get(0).getColumn());
    }

    @Test
    void ignoresUnsupportedOrderFieldAndFallsBackToDefault() {
        IPage<OrderTestEntity> page = service.getOrderPage(params("(display_name)", "desc"), "create_date", true);

        assertEquals(1, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
        assertTrue(page.orders().get(0).isAsc());
    }

    @Test
    void ignoresExpressionOrderFieldAndFallsBackToDefault() {
        IPage<OrderTestEntity> page = service.getOrderPage(
                params("create_date desc,display_name", "asc"), "create_date", false);

        assertEquals(1, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
        assertFalse(page.orders().get(0).isAsc());
    }

    @Test
    void ignoresUnknownColumnAndFallsBackToDefault() {
        IPage<OrderTestEntity> page = service.getOrderPage(params("nonexistent_col_xyz", "desc"), "create_date", false);

        assertEquals(1, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
    }

    @Test
    void keepsSupportedFieldsFromListAndDropsUnsupported() {
        Map<String, Object> params = new HashMap<>();
        params.put(Constant.ORDER_FIELD, List.of("create_date", "(display_name)", "nonexistent_col"));
        params.put(Constant.ORDER, "asc");

        IPage<OrderTestEntity> page = service.getOrderPage(params, "id", false);

        assertEquals(1, page.orders().size());
        assertEquals("create_date", page.orders().get(0).getColumn());
        assertTrue(page.orders().get(0).isAsc());
    }

    @Test
    void resolvesPropertyNameToColumn() {
        IPage<OrderTestEntity> byProperty = service.getOrderPage(params("createDate", "asc"), "id", false);
        assertEquals(1, byProperty.orders().size());
        assertEquals("create_date", byProperty.orders().get(0).getColumn());
        assertTrue(byProperty.orders().get(0).isAsc());

        IPage<OrderTestEntity> byCamelColumn = service.getOrderPage(params("displayName", "desc"), "id", true);
        assertEquals(1, byCamelColumn.orders().size());
        assertEquals("display_name", byCamelColumn.orders().get(0).getColumn());
        assertFalse(byCamelColumn.orders().get(0).isAsc());
    }

    @Test
    void fallsBackToKeyColumnWhenNoDefault() {
        IPage<OrderTestEntity> page = service.getOrderPage(params("(display_name)", "desc"), null, false);

        assertEquals(1, page.orders().size());
        assertEquals("id", page.orders().get(0).getColumn());
        assertFalse(page.orders().get(0).isAsc());
    }

    @Test
    void fallsBackToKeyColumnWithClientDirection() {
        IPage<OrderTestEntity> page = service.getOrderPage(params("nonexistent_col_xyz", "asc"), null, false);

        assertEquals(1, page.orders().size());
        assertEquals("id", page.orders().get(0).getColumn());
        assertTrue(page.orders().get(0).isAsc());
    }

    @Test
    void fallsBackToKeyColumnWhenDefaultUnsupported() {
        IPage<OrderTestEntity> page = service.getOrderPage(new HashMap<>(), "(display_name)", false);

        assertEquals(1, page.orders().size());
        assertEquals("id", page.orders().get(0).getColumn());
        assertFalse(page.orders().get(0).isAsc());
    }

    private static Map<String, Object> params(String orderField, String order) {
        Map<String, Object> params = new HashMap<>();
        params.put(Constant.ORDER_FIELD, orderField);
        params.put(Constant.ORDER, order);
        return params;
    }

    private interface OrderTestMapper extends BaseMapper<OrderTestEntity> {
    }

    @TableName("test_order_entity")
    private static class OrderTestEntity {
        @TableId(value = "id", type = IdType.ASSIGN_ID)
        private Long id;

        @TableField("create_date")
        private Date createDate;

        @TableField("display_name")
        private String displayName;
    }

    private static class OrderTestService extends BaseServiceImpl<OrderTestMapper, OrderTestEntity> {
        private OrderTestService() {
            log = new NoLoggingImpl(OrderTestService.class.getName());
        }

        private IPage<OrderTestEntity> getOrderPage(Map<String, Object> params, String defaultOrderField, boolean isAsc) {
            return getPage(params, defaultOrderField, isAsc);
        }
    }
}
