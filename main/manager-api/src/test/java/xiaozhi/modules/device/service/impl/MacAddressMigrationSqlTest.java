package xiaozhi.modules.device.service.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * 迁移脚本 202610231200.sql 的真库行为测试：验证归一结果与判重（不撞车）。
 *
 * <p>
 * 需要可连的 MySQL，连不上则跳过；通过 XIAOZHI_TEST_MYSQL_URL、
 * XIAOZHI_TEST_MYSQL_USER、XIAOZHI_TEST_MYSQL_PASSWORD 配置。
 */
@DisplayName("MAC 归一迁移脚本")
class MacAddressMigrationSqlTest {

    private static final String SCHEMA = "mac_migration_sql_test";

    private static Connection connection;

    @BeforeAll
    static void openConnection() {
        String url = System.getenv("XIAOZHI_TEST_MYSQL_URL");
        Assumptions.assumeTrue(url != null && !url.isBlank(),
                "没给 XIAOZHI_TEST_MYSQL_URL，跳过真库迁移测试");
        try {
            connection = DriverManager.getConnection(url,
                    System.getenv().getOrDefault("XIAOZHI_TEST_MYSQL_USER", "root"),
                    System.getenv().getOrDefault("XIAOZHI_TEST_MYSQL_PASSWORD", ""));
        } catch (SQLException e) {
            Assumptions.abort("连不上 " + url + "：" + e.getMessage());
        }
    }

    @AfterAll
    static void closeConnection() throws SQLException {
        if (connection == null) {
            return;
        }
        for (String statement : splitStatements("DROP SCHEMA IF EXISTS `" + SCHEMA + "`")) {
            connection.createStatement().execute(statement);
        }
        connection.close();
    }

    @BeforeEach
    void recreateTables() throws SQLException {
        execute("DROP SCHEMA IF EXISTS `" + SCHEMA + "`");
        execute("CREATE SCHEMA `" + SCHEMA + "`");
        // 迁移脚本里的表名不带库名，默认库得先切过去
        connection.setCatalog(SCHEMA);
        // 与真实脚本一致（见 202503141346.sql:110、202605251426.sql:27），schema 变更时同步更新
        execute("""
                CREATE TABLE `%s`.`ai_device` (
                  `id` VARCHAR(32) NOT NULL COMMENT '设备唯一标识',
                  `user_id` BIGINT COMMENT '关联用户 ID',
                  `mac_address` VARCHAR(50) COMMENT 'MAC 地址',
                  `alias` VARCHAR(64) DEFAULT NULL COMMENT '设备别名',
                  `create_date` DATETIME COMMENT '创建时间',
                  `update_date` DATETIME COMMENT '更新时间',
                  PRIMARY KEY (`id`),
                  INDEX `idx_ai_device_created_at` (`mac_address`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='设备信息表'
                """.formatted(SCHEMA));
        execute("""
                CREATE TABLE `%s`.`ai_device_address_book` (
                  `mac_address` VARCHAR(64) NOT NULL COMMENT '本设备MAC地址',
                  `target_mac` VARCHAR(64) NOT NULL COMMENT '对方设备MAC地址',
                  `alias` VARCHAR(64) DEFAULT NULL COMMENT '别名',
                  `has_permission` TINYINT(1) DEFAULT TRUE COMMENT '是否有权限呼叫',
                  PRIMARY KEY (`mac_address`, `target_mac`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='设备通讯录表'
                """.formatted(SCHEMA));
    }

    @Test
    @DisplayName("有重复组时，只刷归一后不撞车的那些行")
    void collidingGroupIsSkippedButUniqueRowsStillNormalize() throws SQLException {
        // 同一台设备两种写法，归一后撞车，整组不动
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        // 独立设备，不受重复组影响
        insertDevice("x1", "11-22-33-44-55-66");
        // 冒号大写写法，与归一值逐字节不同，需刷
        insertDevice("u1", "AA:BB:CC:DD:EE:99");
        // 32 位伪 MAC 不匹配正则，原样不动
        insertDevice("p1", "aabbccddeeff00112233445566778899");

        runMigration();

        assertEquals("AA-BB-CC-DD-EE-01", deviceMac("d1"), "重复组该整组不动");
        assertEquals("aabbccddee01", deviceMac("d2"), "重复组该整组不动");
        assertEquals("11:22:33:44:55:66", deviceMac("x1"));
        assertEquals("aa:bb:cc:dd:ee:99", deviceMac("u1"));
        assertEquals("aabbccddeeff00112233445566778899", deviceMac("p1"));
    }

    @Test
    @DisplayName("没有重复时全部刷成归一值")
    void everyUniqueRowNormalizes() throws SQLException {
        insertDevice("u1", "AA:BB:CC:DD:EE:99");
        insertDevice("u2", "aa-bb-cc-dd-ee-98");
        insertDevice("u3", "AABBCCDDEE97");
        insertDevice("u4", "aa_bb_cc_dd_ee_96");
        insertDevice("u5", "AA-BB-CC-DD-EE-95");

        runMigration();

        assertEquals("aa:bb:cc:dd:ee:99", deviceMac("u1"));
        assertEquals("aa:bb:cc:dd:ee:98", deviceMac("u2"));
        assertEquals("aa:bb:cc:dd:ee:97", deviceMac("u3"));
        assertEquals("aa:bb:cc:dd:ee:96", deviceMac("u4"));
        assertEquals("aa:bb:cc:dd:ee:95", deviceMac("u5"));
    }

    @Test
    @DisplayName("整库都是重复组时一行都不动")
    void allCollidingRowsStayUntouched() throws SQLException {
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        insertDevice("d3", "AA:BB:CC:DD:EE:01");

        runMigration();

        assertEquals("AA-BB-CC-DD-EE-01", deviceMac("d1"));
        assertEquals("aabbccddee01", deviceMac("d2"));
        assertEquals("AA:BB:CC:DD:EE:01", deviceMac("d3"));
    }

    @Test
    @DisplayName("值已经是对的时空跑，重跑安全")
    void rerunningTheMigrationChangesNothing() throws SQLException {
        insertDevice("u1", "AA:BB:CC:DD:EE:99");
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        runMigration();

        runMigration();

        assertEquals("aa:bb:cc:dd:ee:99", deviceMac("u1"));
        assertEquals("AA-BB-CC-DD-EE-01", deviceMac("d1"));
        assertEquals("aabbccddee01", deviceMac("d2"));
    }

    @Test
    @DisplayName("通讯录两列各自判重：owner 撞车不动 owner，target 照刷")
    void addressBookColumnsAreGuardedIndependently() throws SQLException {
        // owner 撞车，整组不动
        insertBook("row1", "AA-BB-CC-DD-EE-01", "11-22-33-44-55-66");
        insertBook("row2", "aabbccddee01", "11:22:33:44:55:77");
        // owner 唯一、target 撞车：owner 刷，target 不动
        insertBook("row3", "22-22-33-44-55-88", "AA-BB-CC-DD-EE-02");
        insertBook("row4", "33-33-44-55-88-99", "aabbccddee02");

        runMigration();

        assertEquals("AA-BB-CC-DD-EE-01", bookMac("row1"), "owner 撞车的整组不动");
        assertEquals("aabbccddee01", bookMac("row2"), "owner 撞车的整组不动");
        assertEquals("11:22:33:44:55:66", bookTarget("row1"), "target 唯一就该刷");
        assertEquals("11:22:33:44:55:77", bookTarget("row2"), "target 唯一就该刷");

        assertEquals("22:22:33:44:55:88", bookMac("row3"), "owner 唯一就该刷");
        assertEquals("AA-BB-CC-DD-EE-02", bookTarget("row3"), "target 撞车的整组不动");
        assertEquals("33:33:44:55:88:99", bookMac("row4"));
        assertEquals("aabbccddee02", bookTarget("row4"));
    }

    @Test
    @DisplayName("判重条件没了，通讯录会撞主键把整段迁移卡住")
    void withoutTheDuplicateGuardTheAddressBookWouldCollideOnItsPrimaryKey() throws SQLException {
        // 两行 owner 和 target 都归一成同一个值，撞主键
        insertBook("row1", "AA-BB-CC-DD-EE-01", "11-22-33-44-55-66");
        insertBook("row2", "aabbccddee01", "112233445566");

        // 从真脚本摘掉判重再跑，验证没有判重时会撞主键
        String unguarded = readChangelog("202610231200.sql")
                .replace("WHERE c.`n` = 1\n  AND BINARY s.`mac_address` <> BINARY s.`nmac`;",
                        "WHERE BINARY s.`mac_address` <> BINARY s.`nmac`;")
                .replace("WHERE c.`n` = 1\n  AND BINARY s.`target_mac` <> BINARY s.`ntmac`;",
                        "WHERE BINARY s.`target_mac` <> BINARY s.`ntmac`;");

        SQLException failure = assertThrows(SQLException.class, () -> run(unguarded));

        assertEquals("23000", failure.getSQLState(),
                "撞的是主键唯一性，没撞上说明这组数据造得不对：" + failure.getMessage());
    }

    @Test
    @DisplayName("排查重复的那条 SQL 报出被跳过的组")
    void duplicateDiagnosticListsTheSkippedGroup() throws SQLException {
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        insertDevice("x1", "11-22-33-44-55-66");
        runMigration();

        assertEquals(List.of("aa:bb:cc:dd:ee:01"),
                queryColumn(diagnostic("③ 刷完之后跑这个"), 0),
                "只该报出被判重跳过的那个组，刷完了的行不该出现在名单里");
    }

    @Test
    @DisplayName("漏刷检查报出还留在原写法的行")
    void leftoverCheckFindsRowsStillInOriginalSpelling() throws SQLException {
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        insertDevice("x1", "11-22-33-44-55-66");
        insertDevice("u1", "AA:BB:CC:DD:EE:99");
        runMigration();

        assertEquals(List.of("AA-BB-CC-DD-EE-01", "aabbccddee01"),
                queryColumn(diagnostic("漏刷检查"), 1),
                "刷完只剩判重跳过的那两行是原写法，x1、u1 都该刷掉");
    }

    @Test
    @DisplayName("漏刷检查能报出该刷没刷出来的行")
    void leftoverCheckFindsRowsTheMigrationNeverTouched() throws SQLException {
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        insertDevice("x1", "11-22-33-44-55-66");

        assertEquals(List.of("d1", "d2", "x1"),
                queryColumn(diagnostic("漏刷检查"), 0),
                "整段迁移一行没动时漏刷检查要全报出来，不然迁移只做了一半没人知道");
    }

    @Test
    @DisplayName("UPDATE 被静默跳过时，脚本自带的回读校验会报错让迁移回滚")
    void skippedUpdateIsCaughtByTheBuiltInCheck() throws SQLException {
        insertDevice("d1", "AA-BB-CC-DD-EE-01");
        insertDevice("d2", "aabbccddee01");
        insertDevice("x1", "11-22-33-44-55-66");

        // 把单表 UPDATE 换成空操作，模拟静默漏刷
        String skipped = readChangelog("202610231200.sql")
                .replace("""
                        UPDATE `ai_device` d
                        SET d.`mac_address` = (
                            SELECT u.`nmac` FROM `tmp_ai_device_norm_update` u WHERE u.`id` = d.`id`
                        )
                        WHERE d.`id` IN (SELECT k.`id` FROM `tmp_ai_device_norm_keys` k);""",
                        "SELECT 1;");
        assertFalse(skipped.contains("UPDATE `ai_device` d"), "替换没生效，测的还是原脚本");

        SQLException failure = assertThrows(SQLException.class, () -> run(skipped));

        assertEquals("23000", failure.getSQLState(), "漏刷该由末尾的校验撞主键报错：" + failure.getMessage());
    }

    /** 按 Liquibase sqlFile 方式执行：去注释、按分号切、同一事务内逐句跑 */
    private void runMigration() throws SQLException {
        run(readChangelog("202610231200.sql"));
    }

    private void run(String script) throws SQLException {
        connection.setAutoCommit(false);
        try {
            for (String statement : splitStatements(script)) {
                execute(statement);
            }
            connection.commit();
        } catch (SQLException e) {
            connection.rollback();
            throw e;
        } finally {
            connection.setAutoCommit(true);
        }
    }

    private void insertDevice(String id, String mac) throws SQLException {
        execute("INSERT INTO `%s`.`ai_device` (`id`, `mac_address`) VALUES ('%s', '%s')"
                .formatted(SCHEMA, id, mac));
    }

    /** alias 作为行标识，mac_address 刷完后靠它定位 */
    private void insertBook(String rowTag, String mac, String target) throws SQLException {
        execute(("INSERT INTO `%s`.`ai_device_address_book` (`mac_address`, `target_mac`, `alias`)"
                + " VALUES ('%s', '%s', '%s')").formatted(SCHEMA, mac, target, rowTag));
    }

    private String deviceMac(String id) throws SQLException {
        return queryOne("SELECT `mac_address` FROM `%s`.`ai_device` WHERE `id` = '%s'".formatted(SCHEMA, id));
    }

    private String bookMac(String rowTag) throws SQLException {
        return queryOne("SELECT `mac_address` FROM `%s`.`ai_device_address_book` WHERE `alias` = '%s'"
                .formatted(SCHEMA, rowTag));
    }

    private String bookTarget(String rowTag) throws SQLException {
        return queryOne("SELECT `target_mac` FROM `%s`.`ai_device_address_book` WHERE `alias` = '%s'"
                .formatted(SCHEMA, rowTag));
    }

    private String queryOne(String sql) throws SQLException {
        try (Statement statement = connection.createStatement();
                ResultSet rows = statement.executeQuery(sql)) {
            assertTrue(rows.next(), "查不到行：" + sql);
            return rows.getString(1);
        }
    }

    private void execute(String sql) throws SQLException {
        for (String statement : splitStatements(sql)) {
            try (Statement s = connection.createStatement()) {
                s.execute(statement);
            }
        }
    }

    /** 去注释后按分号切。脚本里除了分号没有别的分句符 */
    private static List<String> splitStatements(String sql) {
        StringBuilder body = new StringBuilder();
        for (String line : sql.split("\n")) {
            if (!line.stripLeading().startsWith("--")) {
                body.append(line).append('\n');
            }
        }
        List<String> statements = new ArrayList<>();
        for (String piece : body.toString().split(";")) {
            if (!piece.isBlank()) {
                statements.add(piece.strip());
            }
        }
        return statements;
    }

    private static String readChangelog(String fileName) {
        try {
            return Files.readString(
                    Path.of("src", "main", "resources", "db", "changelog", fileName),
                    StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new IllegalStateException("读不到 " + fileName, e);
        }
    }

    /** 取出脚本里注释掉的排查 SQL，在真库上执行以验证可用 */
    private static String diagnostic(String marker) {
        List<String> collected = new ArrayList<>();
        boolean inBlock = false;
        for (String line : readChangelog("202610231200.sql").split("\n")) {
            if (!line.stripLeading().startsWith("--")) {
                if (!collected.isEmpty()) {
                    break;
                }
                continue;
            }
            if (!inBlock) {
                inBlock = line.contains(marker);
                if (!inBlock) {
                    continue;
                }
            }
            String body = line.stripLeading().substring(2).strip();
            if (collected.isEmpty() && !body.startsWith("SELECT")) {
                // 跳过说明文字，只取 SELECT 语句
                continue;
            }
            collected.add(body);
            if (body.endsWith(";")) {
                break;
            }
        }
        assertFalse(collected.isEmpty(), "脚本里找不到 " + marker + " 那段排查 SQL");
        return String.join("\n", collected);
    }

    private List<String> queryColumn(String sql, int column) throws SQLException {
        List<String> values = new ArrayList<>();
        try (Statement statement = connection.createStatement();
                ResultSet rows = statement.executeQuery(sql)) {
            while (rows.next()) {
                values.add(rows.getString(column + 1));
            }
        }
        return values;
    }
}
