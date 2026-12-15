// 服务键来自 JSON，不能用继承属性查找；规范化顺序后可直接比较保存基线。
export function normalizeSharedTools(value) {
  const policy = Object.create(null);
  if (value != null) {
    if (typeof value !== 'object' || Array.isArray(value)) throw new TypeError('Invalid shared MCP policy');
    for (const server of Object.keys(value).sort()) {
      const names = value[server];
      if (!server.trim() || !Array.isArray(names) || !names.every(n => typeof n === 'string' && n.trim())) {
        throw new TypeError('Invalid shared MCP tool list');
      }
      if (names.length) policy[server] = Object.freeze([...new Set(names)].sort());
    }
  }
  return Object.freeze(policy);
}
