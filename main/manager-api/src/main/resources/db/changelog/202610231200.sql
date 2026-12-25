-- 设备 MAC 归一：12 位十六进制改成小写冒号分隔，与 OTA 上报的写法对齐。
--
-- 只改 mac_address，不动 id。只刷归一后全表只剩一行的行；重复组整组不动
-- （ai_device.mac_address 不是唯一键，撞了不报错；通讯录主键是两列，各自判重）。
--
-- 不用 WITH ... UPDATE 读改同一张表（多表 UPDATE 配 CTE 在部分版本会静默 0 行更新）：
-- 临时表算归一值并判重 -> 单表 UPDATE 按主键改写（同一临时表不能在一条语句出现两次，
-- 待更新主键另落 keys 表）-> 末尾回读校验，有漏刷则撞主键报错回滚。
--
-- 需要 MySQL 8.0+。

--
-- ── ① ai_device.mac_address ────────────────────────────────────────────

DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm` (
    `id` VARCHAR(32) NOT NULL,
    `mac_address` VARCHAR(50) NULL,
    `nmac` VARCHAR(50) NOT NULL,
    KEY `idx_tmp_ai_device_norm_nmac` (`nmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_ai_device_norm` (`id`, `mac_address`, `nmac`)
SELECT `id`, `mac_address`,
       LOWER(CONCAT(SUBSTRING(`hex`, 1, 2), ':', SUBSTRING(`hex`, 3, 2), ':', SUBSTRING(`hex`, 5, 2), ':',
                    SUBSTRING(`hex`, 7, 2), ':', SUBSTRING(`hex`, 9, 2), ':', SUBSTRING(`hex`, 11, 2)))
FROM (
    SELECT `id`, `mac_address`,
           REPLACE(REPLACE(REPLACE(`mac_address`, ':', ''), '-', ''), '_', '') AS `hex`
    FROM `ai_device`
    WHERE `mac_address` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$'
) s;

DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_cnt`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm_cnt` (
    `nmac` VARCHAR(50) NOT NULL,
    `n` INT NOT NULL,
    PRIMARY KEY (`nmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_ai_device_norm_cnt` (`nmac`, `n`)
SELECT `nmac`, COUNT(*) FROM `tmp_ai_device_norm` GROUP BY `nmac`;

DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_update`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm_update` (
    `id` VARCHAR(32) NOT NULL,
    `nmac` VARCHAR(50) NOT NULL,
    PRIMARY KEY (`id`)
) ENGINE=InnoDB;

-- 只收归一后全表唯一、且与原文逐字节不同的行（默认排序规则不区分大小写，需 BINARY）
INSERT INTO `tmp_ai_device_norm_update` (`id`, `nmac`)
SELECT s.`id`, s.`nmac`
FROM `tmp_ai_device_norm` s
JOIN `tmp_ai_device_norm_cnt` c ON c.`nmac` = s.`nmac`
WHERE c.`n` = 1
  AND BINARY s.`mac_address` <> BINARY s.`nmac`;

DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_keys`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm_keys` (
    `id` VARCHAR(32) NOT NULL,
    PRIMARY KEY (`id`)
) ENGINE=InnoDB;

INSERT INTO `tmp_ai_device_norm_keys` (`id`)
SELECT `id` FROM `tmp_ai_device_norm_update`;

-- 单表更新，子查询只读临时表
UPDATE `ai_device` d
SET d.`mac_address` = (
    SELECT u.`nmac` FROM `tmp_ai_device_norm_update` u WHERE u.`id` = d.`id`
)
WHERE d.`id` IN (SELECT k.`id` FROM `tmp_ai_device_norm_keys` k);

-- 回读校验：除判重跳过的组外，不该再有原写法的行
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_check`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm_check` (
    `mac_address` VARCHAR(50) NULL,
    `nmac` VARCHAR(50) NOT NULL,
    KEY `idx_tmp_ai_device_norm_check_nmac` (`nmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_ai_device_norm_check` (`mac_address`, `nmac`)
SELECT `mac_address`,
       LOWER(CONCAT(SUBSTRING(`hex`, 1, 2), ':', SUBSTRING(`hex`, 3, 2), ':', SUBSTRING(`hex`, 5, 2), ':',
                    SUBSTRING(`hex`, 7, 2), ':', SUBSTRING(`hex`, 9, 2), ':', SUBSTRING(`hex`, 11, 2)))
FROM (
    SELECT `mac_address`,
           REPLACE(REPLACE(REPLACE(`mac_address`, ':', ''), '-', ''), '_', '') AS `hex`
    FROM `ai_device`
    WHERE `mac_address` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$'
) s;

DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_check_cnt`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm_check_cnt` (
    `nmac` VARCHAR(50) NOT NULL,
    `n` INT NOT NULL,
    PRIMARY KEY (`nmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_ai_device_norm_check_cnt` (`nmac`, `n`)
SELECT `nmac`, COUNT(*) FROM `tmp_ai_device_norm_check` GROUP BY `nmac`;

SET @ai_device_leftover = (
    SELECT COUNT(*)
    FROM `tmp_ai_device_norm_check` s
    JOIN `tmp_ai_device_norm_check_cnt` g ON g.`nmac` = s.`nmac`
    WHERE g.`n` = 1
      AND BINARY s.`mac_address` <> BINARY s.`nmac`
);

-- 有漏刷则第二条插入撞主键，整个 changeset 回滚
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_assert`;
CREATE TEMPORARY TABLE `tmp_ai_device_norm_assert` (
    `k` INT NOT NULL,
    PRIMARY KEY (`k`)
) ENGINE=InnoDB;
INSERT INTO `tmp_ai_device_norm_assert` (`k`) SELECT 1 FROM DUAL WHERE @ai_device_leftover > 0;
INSERT INTO `tmp_ai_device_norm_assert` (`k`) SELECT 1 FROM DUAL WHERE @ai_device_leftover > 0;

DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_assert`;
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_check_cnt`;
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_check`;
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_keys`;
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_update`;
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm_cnt`;
DROP TEMPORARY TABLE IF EXISTS `tmp_ai_device_norm`;

--
-- ── ② ai_device_address_book 的两列 ────────────────────────────────────
-- 主键 (mac_address, target_mac)，两列各自判重、各刷各的；一次只改一列，
-- 是否撞车只由该列决定。非 12 位（如 32 位伪 MAC）不匹配正则，归一值为 NULL，
-- 原样不动，与 Java 侧 normalizeDeviceId 一致。

DROP TEMPORARY TABLE IF EXISTS `tmp_book_norm`;
CREATE TEMPORARY TABLE `tmp_book_norm` (
    `mac_address` VARCHAR(64) NOT NULL,
    `target_mac` VARCHAR(64) NOT NULL,
    `nmac` VARCHAR(64) NULL,
    `ntmac` VARCHAR(64) NULL,
    PRIMARY KEY (`mac_address`, `target_mac`),
    KEY `idx_tmp_book_norm_nmac` (`nmac`),
    KEY `idx_tmp_book_norm_ntmac` (`ntmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_norm` (`mac_address`, `target_mac`, `nmac`, `ntmac`)
SELECT `mac_address`, `target_mac`,
       IF(`mac_address` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$',
          LOWER(CONCAT(SUBSTRING(`mhex`, 1, 2), ':', SUBSTRING(`mhex`, 3, 2), ':', SUBSTRING(`mhex`, 5, 2), ':',
                       SUBSTRING(`mhex`, 7, 2), ':', SUBSTRING(`mhex`, 9, 2), ':', SUBSTRING(`mhex`, 11, 2))),
          NULL),
       IF(`target_mac` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$',
          LOWER(CONCAT(SUBSTRING(`thex`, 1, 2), ':', SUBSTRING(`thex`, 3, 2), ':', SUBSTRING(`thex`, 5, 2), ':',
                       SUBSTRING(`thex`, 7, 2), ':', SUBSTRING(`thex`, 9, 2), ':', SUBSTRING(`thex`, 11, 2))),
          NULL)
FROM (
    SELECT `mac_address`, `target_mac`,
           REPLACE(REPLACE(REPLACE(`mac_address`, ':', ''), '-', ''), '_', '') AS `mhex`,
           REPLACE(REPLACE(REPLACE(`target_mac`, ':', ''), '-', ''), '_', '') AS `thex`
    FROM `ai_device_address_book`
) s;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_mac_cnt`;
CREATE TEMPORARY TABLE `tmp_book_mac_cnt` (
    `nmac` VARCHAR(64) NOT NULL,
    `n` INT NOT NULL,
    PRIMARY KEY (`nmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_mac_cnt` (`nmac`, `n`)
SELECT `nmac`, COUNT(*) FROM `tmp_book_norm` WHERE `nmac` IS NOT NULL GROUP BY `nmac`;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_target_cnt`;
CREATE TEMPORARY TABLE `tmp_book_target_cnt` (
    `ntmac` VARCHAR(64) NOT NULL,
    `n` INT NOT NULL,
    PRIMARY KEY (`ntmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_target_cnt` (`ntmac`, `n`)
SELECT `ntmac`, COUNT(*) FROM `tmp_book_norm` WHERE `ntmac` IS NOT NULL GROUP BY `ntmac`;

-- 先刷 owner 列
DROP TEMPORARY TABLE IF EXISTS `tmp_book_mac_update`;
CREATE TEMPORARY TABLE `tmp_book_mac_update` (
    `mac_address` VARCHAR(64) NOT NULL,
    `target_mac` VARCHAR(64) NOT NULL,
    `nmac` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`mac_address`, `target_mac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_mac_update` (`mac_address`, `target_mac`, `nmac`)
SELECT s.`mac_address`, s.`target_mac`, s.`nmac`
FROM `tmp_book_norm` s
JOIN `tmp_book_mac_cnt` c ON c.`nmac` = s.`nmac`
WHERE c.`n` = 1
  AND BINARY s.`mac_address` <> BINARY s.`nmac`;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_mac_update_keys`;
CREATE TEMPORARY TABLE `tmp_book_mac_update_keys` (
    `mac_address` VARCHAR(64) NOT NULL,
    `target_mac` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`mac_address`, `target_mac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_mac_update_keys` (`mac_address`, `target_mac`)
SELECT `mac_address`, `target_mac` FROM `tmp_book_mac_update`;

-- 单表更新，只改一列，子查询只读临时表
UPDATE `ai_device_address_book` b
SET b.`mac_address` = (
    SELECT u.`nmac` FROM `tmp_book_mac_update` u
    WHERE u.`mac_address` = b.`mac_address` AND u.`target_mac` = b.`target_mac`
)
WHERE EXISTS (
    SELECT 1 FROM `tmp_book_mac_update_keys` k
    WHERE k.`mac_address` = b.`mac_address` AND k.`target_mac` = b.`target_mac`
);

-- 同步临时表里的 mac_address，下一步刷 target 时按当前值匹配
UPDATE `tmp_book_norm` s
SET s.`mac_address` = (
    SELECT u.`nmac` FROM `tmp_book_mac_update` u
    WHERE u.`mac_address` = s.`mac_address` AND u.`target_mac` = s.`target_mac`
)
WHERE EXISTS (
    SELECT 1 FROM `tmp_book_mac_update_keys` k
    WHERE k.`mac_address` = s.`mac_address` AND k.`target_mac` = s.`target_mac`
);

-- 再刷 target 列
DROP TEMPORARY TABLE IF EXISTS `tmp_book_target_update`;
CREATE TEMPORARY TABLE `tmp_book_target_update` (
    `mac_address` VARCHAR(64) NOT NULL,
    `target_mac` VARCHAR(64) NOT NULL,
    `ntmac` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`mac_address`, `target_mac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_target_update` (`mac_address`, `target_mac`, `ntmac`)
SELECT s.`mac_address`, s.`target_mac`, s.`ntmac`
FROM `tmp_book_norm` s
JOIN `tmp_book_target_cnt` c ON c.`ntmac` = s.`ntmac`
WHERE c.`n` = 1
  AND BINARY s.`target_mac` <> BINARY s.`ntmac`;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_target_update_keys`;
CREATE TEMPORARY TABLE `tmp_book_target_update_keys` (
    `mac_address` VARCHAR(64) NOT NULL,
    `target_mac` VARCHAR(64) NOT NULL,
    PRIMARY KEY (`mac_address`, `target_mac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_target_update_keys` (`mac_address`, `target_mac`)
SELECT `mac_address`, `target_mac` FROM `tmp_book_target_update`;

UPDATE `ai_device_address_book` b
SET b.`target_mac` = (
    SELECT u.`ntmac` FROM `tmp_book_target_update` u
    WHERE u.`mac_address` = b.`mac_address` AND u.`target_mac` = b.`target_mac`
)
WHERE EXISTS (
    SELECT 1 FROM `tmp_book_target_update_keys` k
    WHERE k.`mac_address` = b.`mac_address` AND k.`target_mac` = b.`target_mac`
);

-- 回读校验：通讯录不该再有该刷未刷的行
DROP TEMPORARY TABLE IF EXISTS `tmp_book_norm_check`;
CREATE TEMPORARY TABLE `tmp_book_norm_check` (
    `mac_address` VARCHAR(64) NOT NULL,
    `target_mac` VARCHAR(64) NOT NULL,
    `nmac` VARCHAR(64) NULL,
    `ntmac` VARCHAR(64) NULL,
    KEY `idx_tmp_book_check_nmac` (`nmac`),
    KEY `idx_tmp_book_check_ntmac` (`ntmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_norm_check` (`mac_address`, `target_mac`, `nmac`, `ntmac`)
SELECT `mac_address`, `target_mac`,
       IF(`mac_address` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$',
          LOWER(CONCAT(SUBSTRING(`mhex`, 1, 2), ':', SUBSTRING(`mhex`, 3, 2), ':', SUBSTRING(`mhex`, 5, 2), ':',
                       SUBSTRING(`mhex`, 7, 2), ':', SUBSTRING(`mhex`, 9, 2), ':', SUBSTRING(`mhex`, 11, 2))),
          NULL),
       IF(`target_mac` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$',
          LOWER(CONCAT(SUBSTRING(`thex`, 1, 2), ':', SUBSTRING(`thex`, 3, 2), ':', SUBSTRING(`thex`, 5, 2), ':',
                       SUBSTRING(`thex`, 7, 2), ':', SUBSTRING(`thex`, 9, 2), ':', SUBSTRING(`thex`, 11, 2))),
          NULL)
FROM (
    SELECT `mac_address`, `target_mac`,
           REPLACE(REPLACE(REPLACE(`mac_address`, ':', ''), '-', ''), '_', '') AS `mhex`,
           REPLACE(REPLACE(REPLACE(`target_mac`, ':', ''), '-', ''), '_', '') AS `thex`
    FROM `ai_device_address_book`
) s;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_check_mac_cnt`;
CREATE TEMPORARY TABLE `tmp_book_check_mac_cnt` (
    `nmac` VARCHAR(64) NOT NULL,
    `n` INT NOT NULL,
    PRIMARY KEY (`nmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_check_mac_cnt` (`nmac`, `n`)
SELECT `nmac`, COUNT(*) FROM `tmp_book_norm_check` WHERE `nmac` IS NOT NULL GROUP BY `nmac`;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_check_target_cnt`;
CREATE TEMPORARY TABLE `tmp_book_check_target_cnt` (
    `ntmac` VARCHAR(64) NOT NULL,
    `n` INT NOT NULL,
    PRIMARY KEY (`ntmac`)
) ENGINE=InnoDB;

INSERT INTO `tmp_book_check_target_cnt` (`ntmac`, `n`)
SELECT `ntmac`, COUNT(*) FROM `tmp_book_norm_check` WHERE `ntmac` IS NOT NULL GROUP BY `ntmac`;

SET @book_leftover = (
    SELECT COUNT(*)
    FROM `tmp_book_norm_check` s
    LEFT JOIN `tmp_book_check_mac_cnt` mc ON mc.`nmac` = s.`nmac`
    LEFT JOIN `tmp_book_check_target_cnt` tc ON tc.`ntmac` = s.`ntmac`
    WHERE (mc.`n` = 1 AND BINARY s.`mac_address` <> BINARY s.`nmac`)
       OR (tc.`n` = 1 AND BINARY s.`target_mac` <> BINARY s.`ntmac`)
);

-- 有漏刷则第二条插入撞主键，整个 changeset 回滚
DROP TEMPORARY TABLE IF EXISTS `tmp_book_norm_assert`;
CREATE TEMPORARY TABLE `tmp_book_norm_assert` (
    `k` INT NOT NULL,
    PRIMARY KEY (`k`)
) ENGINE=InnoDB;
INSERT INTO `tmp_book_norm_assert` (`k`) SELECT 1 FROM DUAL WHERE @book_leftover > 0;
INSERT INTO `tmp_book_norm_assert` (`k`) SELECT 1 FROM DUAL WHERE @book_leftover > 0;

DROP TEMPORARY TABLE IF EXISTS `tmp_book_norm_assert`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_check_target_cnt`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_check_mac_cnt`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_norm_check`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_target_update_keys`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_target_update`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_mac_update_keys`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_mac_update`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_target_cnt`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_mac_cnt`;
DROP TEMPORARY TABLE IF EXISTS `tmp_book_norm`;

--
-- ── ③ 刷完之后跑这个，看有没有被跳过的重复 ─────────────────────────────
-- 有结果说明同一台设备被填过多种写法，仍按原样分开存；只报不动，人工确认。
--
--   SELECT LOWER(CONCAT(SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 1, 2), ':',
--          SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 3, 2), ':',
--          SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 5, 2), ':',
--          SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 7, 2), ':',
--          SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 9, 2), ':',
--          SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 11, 2))) AS `nmac`,
--          COUNT(*) AS `c`
--   FROM `ai_device`
--   WHERE `mac_address` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$'
--   GROUP BY `nmac` HAVING `c` > 1;
--
-- ── 漏刷检查：刷完之后还有哪些行是原写法 ──────────────────────────────────
-- 留给运维手工复核（迁移末尾已有回读校验）。
--
--   SELECT `id`, `mac_address` AS `still_original`,
--          LOWER(CONCAT(SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 1, 2), ':',
--                 SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 3, 2), ':',
--                 SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 5, 2), ':',
--                 SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 7, 2), ':',
--                 SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 9, 2), ':',
--                 SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 11, 2))) AS `should_be`
--   FROM `ai_device`
--   WHERE `mac_address` REGEXP '^([0-9A-Fa-f]{2}[-:_]?){5}[0-9A-Fa-f]{2}$'
--     AND BINARY `mac_address` <> BINARY LOWER(CONCAT(SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 1, 2), ':',
--                                                   SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 3, 2), ':',
--                                                   SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 5, 2), ':',
--                                                   SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 7, 2), ':',
--                                                   SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 9, 2), ':',
--                                                   SUBSTRING(REPLACE(REPLACE(REPLACE(`mac_address`,'-',''),':',''),'_',''), 11, 2)))
--   ORDER BY `id`;
--
-- 三段同在一个 changeset / 事务内，任一段报错整体回滚；值已正确时重跑为空操作。
