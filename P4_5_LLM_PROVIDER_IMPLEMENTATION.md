# P4.5 文字模型 Provider 实现

2026-11-30 · 默认离线

模型名称、百炼兼容地址及 `SecretStr` 密钥由服务端配置。真实出站同时要求 `LLM_ENABLED=true`、`LLM_ISOLATED_TEST=true`、HTTPS 百炼兼容端点、有密钥、认证账号 ID 和老人 ID 都在白名单内、当前会话合法、用户对本轮明确同意。专业与记忆生成另需 `LLM_GROUNDED_ENABLED=true`。常规隔离启动器显式关闭三个开关并清空模型配置。前端只查询可用状态。 [配置](backend/app/core/config.py) · [关闭云模型的启动器](scripts/local-test/serve.py) · [百炼兼容协议](https://docs.modelstudio.console.alibabacloud.com/zh/model-studio/qwen-api-via-openai-chat-completions)

| 控制 | 实现 |
| --- | --- |
| 超时和取消 | HTTP 连接超时 2 秒，整个模型阶段默认 10 秒。断开事件取消 HTTPX 协程并抑制结果返回。上游已经接收的请求仍可能计费。 |
| 重试 | 仅连接失败或连接超时时重试一次。读取超时、限流、鉴权失败、非预期响应不重试。每次重试重新扣额度和复查会话及记忆授权。 |
| 并发与预算 | 每进程最多两次并发。Redis WATCH/MULTI 按 UTC 日原子预留，默认每天最多 10 次尝试、30,000 估算预算单位。输入以 UTF-8 字节数加 128 作保守包络，默认最多 4,800 单位。输出请求上限默认 320 token，思考模式关闭。Redis 异常拒绝云调用。 |
| 观测和日志 | 记录状态、脱敏失败原因、模型返回的输入/输出/总 token（如有）、尝试次数及耗时。请求正文、记忆、密钥和上游错误正文不写日志。预算用预留计数，实际用量以后端返回和云账单为准。 |
| 关闭 | 停止专用测试后端，或将 `LLM_ENABLED=false` 后重新启动。独立关闭 `LLM_GROUNDED_ENABLED` 时，证据问答走本地摘录。 |

新增 `GET /api/v1/elders/{elder_id}/conversations/model-status`，经过老人对象权限检查后返回 `enabled` 和 `grounded_enabled`。既有 `POST /api/v1/elders/{elder_id}/conversations/{id}/turns` 兼容原输入，输出可附 `generated`、`model_status`、`model_error`、`model_attempts`、`model_usage`，以及通过核验时的引用字段。后端使用 HTTPX MockTransport 验证协议。 [Provider](backend/app/services/companion_text.py) · [API](backend/app/api/companion.py) · [配置样例](.env.example)
