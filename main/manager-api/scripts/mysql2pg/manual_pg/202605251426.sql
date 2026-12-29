-- 新增呼叫设备工具配置
INSERT INTO ai_model_provider (id, model_type, provider_code, name, fields, sort, creator, create_date, updater, update_date)
SELECT 'SYSTEM_PLUGIN_CALL_DEVICE', 'Plugin', 'call_device', '设备呼叫设备', '[]'::jsonb,
       85, 1988490863118454785, '2026-05-18 12:00:00', 1988490863118454785, '2026-05-18 12:00:00'
WHERE NOT EXISTS (SELECT 1 FROM ai_model_provider WHERE id = 'SYSTEM_PLUGIN_CALL_DEVICE');

-- 更新系统菜单配置，增加联系人管理菜单
UPDATE sys_params
SET param_value = jsonb_set(
        param_value::jsonb,
        '{addressBook}',
        jsonb_build_object(
            'name', 'feature.addressBook.name',
            'enabled', FALSE,
            'description', 'feature.addressBook.description'
        )
    )::text
WHERE param_code = 'system-web.menu'
  AND NOT jsonb_exists(param_value::jsonb, 'addressBook');

-- 创建设备通讯录表
CREATE TABLE IF NOT EXISTS ai_device_address_book (
    mac_address varchar(64) COLLATE ci_ai NOT NULL,
    target_mac varchar(64) COLLATE ci_ai NOT NULL,
    alias varchar(64) COLLATE ci_ai DEFAULT NULL,
    has_permission boolean DEFAULT TRUE,
    creator bigint DEFAULT NULL,
    create_date timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    updater bigint DEFAULT NULL,
    update_date timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (mac_address, target_mac)
);
COMMENT ON TABLE ai_device_address_book IS '设备通讯录表';
COMMENT ON COLUMN ai_device_address_book.mac_address IS '本设备MAC地址';
COMMENT ON COLUMN ai_device_address_book.target_mac IS '对方设备MAC地址';
COMMENT ON COLUMN ai_device_address_book.alias IS '别名';
COMMENT ON COLUMN ai_device_address_book.has_permission IS '是否有权限呼叫';
COMMENT ON COLUMN ai_device_address_book.creator IS '创建人';
COMMENT ON COLUMN ai_device_address_book.create_date IS '创建时间';
COMMENT ON COLUMN ai_device_address_book.updater IS '更新人';
COMMENT ON COLUMN ai_device_address_book.update_date IS '更新时间';

-- 原 ON UPDATE CURRENT_TIMESTAMP 由触发器实现（D-06）
CREATE OR REPLACE FUNCTION set_update_date() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.update_date := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_ai_device_address_book_update_date
    BEFORE UPDATE ON ai_device_address_book
    FOR EACH ROW EXECUTE FUNCTION set_update_date();
