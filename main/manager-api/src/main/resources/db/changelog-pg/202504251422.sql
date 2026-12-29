-- 增加server.ota，用于配置ota地址
delete from sys_params where id = 100;

delete from sys_params where id = 101;

delete from sys_params where id = 106;

INSERT INTO sys_params (id, param_code, param_value, value_type, param_type, remark) VALUES (106, 'server.websocket', 'null', 'string', 1, 'websocket地址，多个用;分隔');

delete from sys_params where id = 107;

INSERT INTO sys_params (id, param_code, param_value, value_type, param_type, remark) VALUES (107, 'server.ota', 'null', 'string', 1, 'ota地址');

-- 增加固件信息表
CREATE TABLE IF NOT EXISTS ai_ota (
    id varchar(32) COLLATE ci_ai NOT NULL,
    firmware_name varchar(100) COLLATE ci_ai DEFAULT NULL,
    type varchar(50) COLLATE ci_ai DEFAULT NULL,
    version varchar(50) COLLATE ci_ai DEFAULT NULL,
    size bigint DEFAULT NULL,
    remark varchar(500) COLLATE ci_ai DEFAULT NULL,
    firmware_path varchar(255) COLLATE ci_ai DEFAULT NULL,
    sort integer DEFAULT '0' CHECK (sort >= 0),
    updater bigint DEFAULT NULL,
    update_date timestamp(0) without time zone DEFAULT NULL,
    creator bigint DEFAULT NULL,
    create_date timestamp(0) without time zone DEFAULT NULL,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_ota IS '固件信息表';
COMMENT ON COLUMN ai_ota.id IS 'ID';
COMMENT ON COLUMN ai_ota.firmware_name IS '固件名称';
COMMENT ON COLUMN ai_ota.type IS '固件类型';
COMMENT ON COLUMN ai_ota.version IS '版本号';
COMMENT ON COLUMN ai_ota.size IS '文件大小(字节)';
COMMENT ON COLUMN ai_ota.remark IS '备注/说明';
COMMENT ON COLUMN ai_ota.firmware_path IS '固件路径';
COMMENT ON COLUMN ai_ota.sort IS '排序';
COMMENT ON COLUMN ai_ota.updater IS '更新者';
COMMENT ON COLUMN ai_ota.update_date IS '更新时间';
COMMENT ON COLUMN ai_ota.creator IS '创建者';
COMMENT ON COLUMN ai_ota.create_date IS '创建时间';

update ai_device set auto_update = 1;
