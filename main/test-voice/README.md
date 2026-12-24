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

## 注意事项

- 需配套 **xiaozhi-esp32-server >= 0.9.9**，0.9.9 起才支持 PCM 音频流。
- 麦克风权限：浏览器要求安全上下文，`localhost` 可用；远程部署需用 HTTPS 或配置浏览器白名单。
