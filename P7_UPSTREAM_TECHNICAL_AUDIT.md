# P7 上游源码审计与栖护适配

审计以项目依赖锁定的 `companion-engine 0.6.0` 为准。项目安装记录指向 P3 保存的本地源码副本。本轮比对了该副本与已安装包的 `emotion`、`engine`、`calls`、`call_providers`、`media`、`retrieval` 和 `continuity`，七个 Python 文件 SHA-256 一致。参考提交为 `1acd8d1b537ed32a9d6181759188edc6e905e305`。

| 能力 | 源码入口与实际机制 | 能力等级与采用决定 |
| --- | --- | --- |
| 情感与人格 | `emotion.py` 维护 PAD 和信任、温度、熟悉度、紧张等角色变量。衰减函数由调用方传时间，PAD 按 12 小时半衰期回归基线，紧张按 72 小时衰减。推进函数另有重复交互抑制、每日限幅和阈值迟滞。`continuity.py` 存表达条目、纠错和最新版本。 | A，属于角色表达控制。栖护独立采用本人明示词与会话期短时衰减，未移植依恋、角色关系或推断模型。[情感源码](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/emotion.py) |
| 记忆与摘要 | `engine.py` 包含 SQLite、FTS5、BM25、每角色待处理记录和事务化写入。`retrieval.py` 的分层检索对可选嵌入余弦作候选召回，以 `1/(60+rank)` 累加不同检索通路，再结合时间及重要性。`evidence_index.py` 的原始证据通道使用独立融合常数 40。`memory.py` 与 `automation.py` 将摘要与源记录关联，修改会使派生摘要失效。上下文预算由 `context_policy.py` 管理。 | A/B。栖护继续复用现有 FTS5 投影和 SQL 授权，采用确认事实的当前版本直接生成时间线。未开上游自动保存、向量通路或后台生成摘要。[检索源码](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/retrieval.py) |
| 流式音频与视频 | `calls.py` 的 `CallSession` 消费 PCM，提供带序号的事件、打断、静音、挂断与回执。`call_providers.py` 有豆包流式 ASR/TTS 和 Vidu 动态形象适配，托管 RTC 返回音视频。对应测试涵盖中断、授权与资源清理。 | A/C。可参考接口和生命周期。真正的流式服务、形象生成和 RTC 需要外部凭证及授权。栖护沿用浏览器半双工语音，并验证独立视频交付契约。[通话文档](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/live-calls.md) |
| 图像 | `media.py`、`chat_images.py` 构造图像请求、大小限制、来源和可选生成。视觉或生成输出依赖独立配置的 Provider。 | B/C。栖护本轮实现图片真实解码和一次性预览。图像语义、生成和编辑待接 Provider。[媒体源码](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/media.py) |
| 养老业务安全 | 上游样例是本地单所有者环境，SDK 所有者命名空间和状态事务不能代替栖护的认证、家属关系或医学分流。 | D。栖护复用自己的 FastAPI 鉴权、逐条授权、LangGraph 安全优先级和 P2 证据约束。[上游架构](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/architecture.md) |

核对了 `examples/offline_demo.py`、`examples/multimodal.py`、`examples/call_from_wav.py`、`tests/test_emotion.py` 和 `tests/test_calls.py`。参考提交的 `docs/sdk-capabilities.md` 不在本地源码树中，SDK 能力以 `docs/sdk.md`、公开 Python 导出和对应源码为准。

## 栖护数据流与状态

```mermaid
flowchart LR
    Vue[老人端 Vue] --> API[FastAPI 会话认证]
    API --> Safety[LangGraph 安全分流]
    Safety --> Route[任务路由]
    Route --> Care[P2 专业证据]
    Route --> Memory[P3 授权记忆]
    Route --> Companion[陪伴回复]
    SQL[MySQL 偏好及授权] --> Companion
    Redis[会话期加密心情] --> Companion
    Care --> Output[权限复核及回复]
    Memory --> Output
    Companion --> Output
    Output --> Browser[屏幕及浏览器 TTS]
    Output --> Video[测试视频交付契约]
```

语音沿用既有状态机。浏览器识别结束才提交一次文字，发送时关闭麦克风，朗读结束或主动打断后由用户开启下一轮。情绪状态为关闭、空、本人明示或本人更正。线索过期或被清除回到空。子会话由服务端验证，情绪仅跟随普通本地陪伴，不随专业资料或个人事实发送给 Provider。
