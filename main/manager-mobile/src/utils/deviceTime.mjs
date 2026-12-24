/**
 * 时间戳由后端以字符串下发，这里同时接受字符串和数字；缺失时回退旧接口的墙钟串。
 *
 * @param {unknown} timestamp 毫秒时间戳
 * @param {unknown} [legacyText] 旧接口的 `yyyy-MM-dd HH:mm:ss`
 * @returns {Date | null}
 */
export function parseDateTime(timestamp, legacyText) {
  const milliseconds = toMilliseconds(timestamp) ?? parseWallClock(legacyText)
  if (milliseconds === null)
    return null

  const date = new Date(milliseconds)
  return Number.isNaN(date.getTime()) ? null : date
}

function toMilliseconds(value) {
  if (typeof value === 'number')
    return Number.isFinite(value) ? value : null

  if (typeof value === 'string' && value.trim()) {
    const milliseconds = Number(value)
    return Number.isFinite(milliseconds) ? milliseconds : null
  }

  return null
}

function parseWallClock(text) {
  if (typeof text !== 'string' || !text.trim())
    return null

  const milliseconds = new Date(text.trim().replace(' ', 'T')).getTime()
  return Number.isNaN(milliseconds) ? null : milliseconds
}
