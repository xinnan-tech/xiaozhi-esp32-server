package xiaozhi.modules.agent.typehandler;

import java.sql.CallableStatement;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;

import org.apache.ibatis.type.BaseTypeHandler;
import org.apache.ibatis.type.JdbcType;

/**
 * DATETIME/TIMESTAMP 列与毫秒时间戳互转：读取走 {@link ResultSet#getTimestamp}，由驱动按连接时区
 * 还原绝对时刻，与写入时的 {@link PreparedStatement#setTimestamp} 互逆；
 * 换一个连接时区（pgjdbc 的 {@code options=-c TimeZone=...}）读同一份数据会整体平移。
 */
public class TimestampToLongTypeHandler extends BaseTypeHandler<Long> {

    @Override
    public void setNonNullParameter(PreparedStatement ps, int i, Long parameter, JdbcType jdbcType)
            throws SQLException {
        ps.setTimestamp(i, new Timestamp(parameter));
    }

    @Override
    public Long getNullableResult(ResultSet rs, String columnName) throws SQLException {
        return toEpochMilli(rs.getTimestamp(columnName));
    }

    @Override
    public Long getNullableResult(ResultSet rs, int columnIndex) throws SQLException {
        return toEpochMilli(rs.getTimestamp(columnIndex));
    }

    @Override
    public Long getNullableResult(CallableStatement cs, int columnIndex) throws SQLException {
        return toEpochMilli(cs.getTimestamp(columnIndex));
    }

    private Long toEpochMilli(Timestamp timestamp) {
        return timestamp == null ? null : timestamp.getTime();
    }
}
