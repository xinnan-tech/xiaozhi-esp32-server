-- 新增powermem记忆模型供应器
INSERT INTO ai_model_provider (id, model_type, provider_code, name, fields, sort, creator, create_date, updater, update_date)
VALUES ('SYSTEM_Memory_powermem', 'Memory', 'powermem', 'PowerMem记忆', E'[\n  {"key":"enable_user_profile","label":"启用用户画像","type":"boolean"},\n  {"key":"llm_provider","label":"LLM提供商","type":"string"},\n  {"key":"llm_api_key","label":"LLM API密钥","type":"string"},\n  {"key":"llm_model","label":"LLM模型","type":"string"},\n  {"key":"openai_base_url","label":"OpenAI基础URL","type":"string"},\n  {"key":"embedding_provider","label":"Embedding提供商","type":"string"},\n  {"key":"embedding_api_key","label":"Embedding API密钥","type":"string"},\n  {"key":"embedding_model","label":"Embedding模型","type":"string"},\n  {"key":"embedding_openai_base_url","label":"Embedding OpenAI基础URL","type":"string"},\n  {"key":"embedding_dims","label":"Embedding维度","type":"integer"},\n  {"key":"vector_store","label":"向量存储配置(JSON)","type":"dict"}\n]', 4, 1, CURRENT_TIMESTAMP, 1, CURRENT_TIMESTAMP);

-- 新增PowerMem记忆模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES (
  'Memory_powermem',
  'Memory',
  'powermem',
  'PowerMem记忆',
  0,
  1,
  '{"type": "powermem", "enable_user_profile": true, "llm_provider": "openai", "llm_api_key": "你的LLM API密钥", "llm_model": "qwen-plus", "openai_base_url": "", "embedding_provider": "openai", "embedding_api_key": "你的嵌入模型API密钥", "embedding_model": "text-embedding-v4", "embedding_openai_base_url": "https://api.openai.com/v1", "embedding_dims": "", "vector_store": {"provider": "sqlite", "config": {}}}',
  NULL,
  NULL,
  4,
  NULL,
  NULL,
  NULL,
  NULL
);

-- PowerMem记忆配置说明
UPDATE ai_model_config SET
doc_link = 'https://github.com/oceanbase/powermem',
remark = E'PowerMem是OceanBase开源的agent记忆组件，通过本地LLM进行记忆总结\nGitHub: https://github.com/oceanbase/powermem\n官网: https://www.powermem.ai/\n使用示例: https://github.com/oceanbase/powermem/tree/main/examples\n\n【费用说明】\nPowerMem本身免费，实际费用取决于所选LLM和数据库：\n- 使用sqlite + 免费LLM(如glm-4-flash) = 完全免费\n- 使用云端LLM或云端数据库 = 按对应服务收费\n\n【enable_user_profile】用户画像功能\n- false: 使用普通记忆模式(AsyncMemory)\n- true: 使用用户画像模式(UserMemory)，自动提取用户信息\n- 用户画像功能支持: oceanbase、seekdb、sqlite (powermem 0.3.0+)\n\n【llm】LLM配置 - 用于记忆总结和用户画像提取\n  provider: LLM提供商，可选值：\n    - qwen: 通义千问 (https://bailian.console.aliyun.com/?apiKey=1#/api-key)\n    - openai: OpenAI兼容接口\n    - zhipu: 智谱AI (https://bigmodel.cn/usercenter/proj-mgmt/apikeys) - 推荐使用免费的glm-4-flash\n  config: LLM配置参数\n    - api_key: API密钥 (必填)\n    - model: 模型名称，如 qwen-plus、glm-4-flash 等\n    - openai_base_url: 自定义服务地址 (可选)，如 https://api.openai.com/v1\n  示例：\n    {"provider": "zhipu", "config": {"api_key": "your_key", "model": "glm-4-flash"}}\n    {"provider": "qwen", "config": {"api_key": "your_key", "model": "qwen-plus"}}\n\n【embedder】Embedding配置 - 用于向量化记忆内容\n  provider: 嵌入模型提供商，可选值：\n    - qwen: 通义千问\n    - openai: OpenAI兼容接口\n  config: Embedding配置参数\n    - api_key: API密钥 (必填)\n    - model: 模型名称，如 text-embedding-v4、text-embedding-3-small 等\n    - openai_base_url: 自定义服务地址 (可选)\n    - embedding_dims: 向量维度 (可选)，非1536时需配置\n  示例：\n    {"provider": "openai", "config": {"api_key": "your_key", "model": "text-embedding-v4", "openai_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1"}}\n\n【vector_store】数据库存储配置 - 用于存储向量化的记忆\n  provider: 数据库类型，可选值：\n    - sqlite: 轻量级本地数据库 (推荐入门使用，无需额外配置)\n    - oceanbase: OceanBase数据库 (推荐生产使用，最佳性能)\n    - seekdb: SeekDB (推荐，AI应用存储一体)\n    - postgres: PostgreSQL数据库\n\n  SQLite配置 (无需额外配置):\n    {"provider": "sqlite", "config": {}}\n\n  OceanBase配置示例:\n    {"provider": "oceanbase", "config": {\n      "host": "127.0.0.1",\n      "port": 2881,\n      "user": "root@test",\n      "password": "your_password",\n      "db_name": "powermem",\n      "collection_name": "memories",\n      "embedding_model_dims": 1024\n    }}\n  注意：\n    - collection_name: 默认表名，如创建维度错误请删除此表或更改名称\n    - embedding_model_dims: 嵌入向量维度，需与embedder的模型维度匹配\n      例如智谱：embedding-2维度是1024，embedding-3维度是2048\n\n【推荐配置组合】\n1. 完全免费方案：\n   - LLM: zhipu + glm-4-flash (免费)\n   - Embedder: 通义千问 text-embedding-v4\n   - Database: sqlite\n\n2. 生产环境方案：\n   - LLM: qwen-plus 或其他商业模型\n   - Embedder: text-embedding-v4\n   - Database: oceanbase 或 seekdb\n'
WHERE id = 'Memory_powermem';
