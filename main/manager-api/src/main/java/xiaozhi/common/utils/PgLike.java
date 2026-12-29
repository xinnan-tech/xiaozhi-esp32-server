package xiaozhi.common.utils;

/**
 * PostgreSQL 模糊搜索辅助（排序规则见迁移文档 D-02）。
 *
 * <p>迁移后所有文本列使用非确定性 ICU 排序规则 {@code ci_ai}（不区分大小写/重音，
 * 等价 MySQL 的 {@code *_ci} 排序规则）。PostgreSQL 的 {@code LIKE}/{@code ILIKE}
 * 不支持非确定性排序规则，必须显式切到确定性 ICU 排序规则后再匹配，
 * 即 {@code col COLLATE "und-x-icu" ILIKE ?}，等价 MySQL 不区分大小写的 {@code LIKE}。
 *
 * <p>用法（MyBatis-Plus QueryWrapper）：
 * <pre>
 * wrapper.apply(PgLike.ilike("agent_name"), PgLike.contains(keyword));
 * wrapper.apply(condition, PgLike.ilike("model_name"), PgLike.contains(modelName));
 * </pre>
 */
public final class PgLike {

    /** LIKE/ILIKE 可用的确定性 ICU 排序规则 */
    public static final String DET_COLLATION = "\"und-x-icu\"";

    private PgLike() {
    }

    /**
     * 生成 QueryWrapper#apply 使用的模糊匹配表达式（单参数占位 {0}）。
     */
    public static String ilike(String column) {
        return column + " COLLATE " + DET_COLLATION + " ILIKE {0}";
    }

    /**
     * 生成包含匹配的参数值：%value%。
     */
    public static String contains(String value) {
        return "%" + value + "%";
    }
}
