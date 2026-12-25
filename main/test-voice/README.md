# test-voice 语音测试页面

用于测试 xiaozhi-server 的网页调试工具。支持文本对话、语音对话、音频可视化波形和 MCP 工具测试。

- 音频：纯 PCM，上下行均为 16bit 小端裸流
- 连接：填写 OTA 地址，自动获取 WebSocket 地址和认证信息

## 启动

页面使用了 ES module 和 AudioWorklet，必须通过 HTTP 访问，不能直接双击用 `file://` 打开。

```bash
cd main/test-voice
python -m http.server 8006
```

浏览器打开 <http://localhost:8006/test_page.html>。

在页面「OTA服务器地址」填入服务端 OTA 接口（默认 `http://127.0.0.1:8002/xiaozhi/ota/`），点「连接」。WebSocket 地址和 token 由 OTA 接口自动返回，无需手填。

## 开启认证后的用法

服务端 `config.yaml` 里 `server.auth.enabled` 设为 `true` 时，本页面需要额外的凭证才能连上：

1. **激活码**：向服务端运维要一个码，填进页面的「激活码」输入框。页面请求 OTA 时带上它，服务端换发一次 websocket token，用掉即失效。
2. **设备MAC**：填无分隔符或带冒号的 12 位 MAC 都行，页面会统一去掉分隔符转小写后再发给服务端。OTA 请求头和 websocket 子协议用的是同一个值，签名才对得上。

激活码只能用一次，页面拿到 token 后会自己存着，之后每次 OTA 都用 token 续签，不用再填码。

websocket 的凭证走子协议头而不是 URL：`Sec-WebSocket-Protocol: xiaozhi, t-<token>, d-<deviceId>, c-<clientId>`。浏览器不能自定义 websocket 请求头，服务端握手时只回显 `xiaozhi`。放进 URL 查询串的凭证不再被采信，理由是查询串会原样落进反代访问日志。

## 跨域

服务端默认不下发跨域响应头，页面从别的来源打开时会被浏览器拦掉。跨域失败在浏览器里读不到状态码，只会在控制台报一句不透明的错，所以要让服务端把页面的来源加进白名单：

`http://127.0.0.1:8006` 和 `http://localhost:8006` 是两个不同来源，按上面哪个地址打开就得填哪个，两个都填最省事：

```yaml
server:
  cors:
    allowed_origins:
      - http://127.0.0.1:8006
      - http://localhost:8006
```

`main/test-voice` 里的页面是用 `python -m http.server 8006` 起 HTTP 服务打开的，不是双击文件；用 `file://` 打开时页面会自己弹窗挡住整页，来源是 `null` 也不必往名单里填。

不开启认证时以上都不用填，行为与之前一致。

## 注意事项

- 需配套 **xiaozhi-esp32-server >= 0.9.9**，0.9.9 起才支持 PCM 音频流。
- 麦克风权限：浏览器要求安全上下文，`localhost` 可用；远程部署需用 HTTPS 或配置浏览器白名单。
