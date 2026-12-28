package xiaozhi.common.interceptor;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

import org.apache.ibatis.executor.Executor;
import org.apache.ibatis.mapping.BoundSql;
import org.apache.ibatis.mapping.MappedStatement;
import org.apache.ibatis.session.ResultHandler;
import org.apache.ibatis.session.RowBounds;

import com.baomidou.mybatisplus.core.metadata.IPage;
import com.baomidou.mybatisplus.core.metadata.OrderItem;
import com.baomidou.mybatisplus.core.toolkit.ParameterUtils;
import com.baomidou.mybatisplus.extension.plugins.inner.InnerInterceptor;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;

/**
 * 分页排序字段校验
 */
public class PaginationOrderInterceptor implements InnerInterceptor {

    private static final Pattern ORDER_COLUMN_PATTERN = Pattern.compile("[A-Za-z_][A-Za-z0-9_]*");

    @Override
    public void beforeQuery(Executor executor, MappedStatement ms, Object parameter, RowBounds rowBounds,
            ResultHandler resultHandler, BoundSql boundSql) {
        ParameterUtils.findPage(parameter).ifPresent(this::removeInvalidOrders);
    }

    private void removeInvalidOrders(IPage<?> page) {
        List<OrderItem> orders = page.orders();
        if (orders == null || orders.stream().noneMatch(this::isInvalidOrder)) {
            return;
        }
        // Page.setOrders 可接收不可变列表，IPage 接口本身没有 setter。
        if (page instanceof Page<?> mpPage) {
            List<OrderItem> filtered = new ArrayList<>(orders);
            filtered.removeIf(this::isInvalidOrder);
            mpPage.setOrders(filtered);
        } else {
            orders.removeIf(this::isInvalidOrder);
        }
    }

    private boolean isInvalidOrder(OrderItem item) {
        return item == null || item.getColumn() == null
                || !ORDER_COLUMN_PATTERN.matcher(item.getColumn()).matches();
    }

}
