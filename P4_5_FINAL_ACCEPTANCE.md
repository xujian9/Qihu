# P4.5.6 离线工程验收

2026-11-30

P4.5 离线工程验收完成，真实 Qwen-Plus 质量与费用验收待审批。默认关闭云模型，普通陪伴、专业检索、已确认记忆和混合问答共用原安全及权限链路。结构化生成通过服务端逐条绑定引用，证据不足或输出无法核验时走原降级。P5 训练和 P6 语音架构未改动。正式 qihu-p1、真实业务库、正式 P2 索引未操作。

## 实际修改范围

| 范围 | 文件 |
| --- | --- |
| 后端配置与注册 | `.env.example`、`backend/app/core/config.py`、`backend/app/main.py`、`scripts/local-test/serve.py` |
| LangGraph 与对话 | `backend/app/agents/care_graph.py`、`backend/app/agents/contracts.py`、`backend/app/api/companion.py` |
| Provider 与证据核验 | `backend/app/services/companion_text.py`、`backend/app/services/grounded_reply.py` |
| 双端 | `frontend/src/api/personalMemory.ts`、`frontend/src/views/companion/ElderCompanionChat.vue`、`frontend/src/views/memory/FamilyMemoryChat.vue` |
| 自动化 | `backend/tests/test_p311_provider.py`、`backend/tests/test_p45_grounded.py` |

新增对象授权后的模型状态 GET 接口。原文字 POST 路径保留，扩展输出状态、用量和逐条引用字段。家属端继续可查看专业与个人来源，老人端继续使用现有大字号聊天、证据展开和 P6.1 朗读。 [Provider 实现与 API](P4_5_LLM_PROVIDER_IMPLEMENTATION.md)

## 验证与体验

后端 51 项、前端 17 项通过，Ruff、ESLint、TypeScript 和 API 模式生产构建通过。Chrome 158 使用虚构老人和家属账号分别验证关闭状态、真实专业资料回复、两条证据展示及取消后草稿保留。隔离站的六库状态均 ready，共 262 片段。真实浏览器测试时模型保持关闭。 [离线测试报告](P4_5_MOCK_TEST_REPORT.md)

隔离站已启动，可访问 [老人端](http://127.0.0.1:4324/login?role=elder) 或 [家属端](http://127.0.0.1:4324/login?role=family)。本机查看既有虚构账号凭据可运行 `pwsh -NoProfile -File scripts/local-test/show-demo-login.ps1`。

## 当前限制

严格事实核验只放行可对齐的证据原句和少数确定性改写。真实模型能否稳定遵守 JSON 和引用约束、专业内容是否切题，以及生成拒绝率仍待实测。请求取消会关闭应用侧等待，上游已接收的请求仍可能执行或计费。Git 元数据缺失，无法报告分支或未提交状态。

当前实际外部请求 **0 次**，实际新增费用 **0 元**。下一步需单独批准真实模型、预计调用数与费用。 [真实测试审批申请](P4_5_REAL_LLM_TEST_APPROVAL.md)
