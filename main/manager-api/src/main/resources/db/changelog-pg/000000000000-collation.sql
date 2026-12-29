-- D-02：非确定性 ICU 排序规则（不区分大小写、不区分重音），
-- 由所有文本列通过 COLLATE ci_ai 引用，等价 MySQL 的 *_ci 排序规则。
CREATE COLLATION IF NOT EXISTS ci_ai (provider = icu, locale = 'und-u-ks-level2', deterministic = false);
