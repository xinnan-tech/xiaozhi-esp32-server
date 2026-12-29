-- 给智能体标签关联表添加排序字段
ALTER TABLE ai_agent_tag_relation ADD COLUMN IF NOT EXISTS sort integer DEFAULT 0 CHECK (sort >= 0);
COMMENT ON COLUMN ai_agent_tag_relation.sort IS '排序';

-- 修复现有数据（仅当存在 sort 为默认值 0 的记录时重新编号，避免覆盖用户已设置的顺序）
UPDATE ai_agent_tag_relation r
SET sort = t.row_num
FROM (
    SELECT id, ROW_NUMBER() OVER (PARTITION BY agent_id ORDER BY created_at) AS row_num
    FROM ai_agent_tag_relation
) t
WHERE r.id = t.id
  AND EXISTS (SELECT 1 FROM ai_agent_tag_relation WHERE sort = 0);
