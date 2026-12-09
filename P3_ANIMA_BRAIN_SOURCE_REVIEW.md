# P3.0 Anima Brain 源码调研

调研日期为 2026-11-25（北京时间）。方法为官方仓库与文档核验、下载 GitHub `main` 源码快照到系统临时目录、静态阅读源码和测试，并独立比对本项目入口。

## 版本与发布

| 项目 | 核验结果 |
| --- | --- |
| 仓库与提交 | `spearsheep/anima-brain`。官方 ZIP 内嵌 Git SHA 为 `1acd8d1b537ed32a9d6181759188edc6e905e305`，同一提交在 GitHub 上可打开。 |
| 快照哈希 | SHA-256 `c3a3f6c809cb2a6c5fa06b3967786c7896c6fb804b8fa7250172a80f1c581562`。 |
| 源码包版本 | `companion-engine 0.6.0`，Alpha，Python ≥3.11。Python import 是 `companion_engine`，CLI 是 `companion`。此快照 CHANGELOG 中多项能力仍以 Unreleased 标记。 |
| 实际发布物 | GitHub 可见 `demo-media-2026-11` 为演示视频媒体发布，指向 `8560d1b`。本次未确认 0.6.0 的正式 GitHub 代码发布、PyPI 分发包及签名，集成评审应以已审查的源码提交为基线。 |
| 语言 | 英文 README 与独立简体中文 README 均存在，SDK 与模块文档主要为英文。 |
| 依赖 | 核心使用 Pydantic ≥2.11,<3、httpx ≥0.28,<1、macOS 条件依赖 keyring ≥25,<26。Hatchling 构建。MCP、Starlette/Uvicorn HTTP 和 asyncio WebSockets 通话均为可选 extras，Web showcase 是单独的 React/Vite 工程。 |
| 许可证 | 原创代码为 MIT，分发其软件或实质部分需随附版权与许可证。MCP 内嵌 JS 有独立 notices，Inter 与 Noto Serif JP 为 SIL OFL。上游列明其火山 RTC Web SDK 为 BSD-3-Clause，发布时核验锁定包并保留通知；Anima 商标、角色肖像与图标另有权利。模型、云 API、声音与形象素材各自核验服务和使用条款。 |

来源见 [官方提交](https://github.com/spearsheep/anima-brain/commit/1acd8d1b537ed32a9d6181759188edc6e905e305)、[演示发布](https://github.com/spearsheep/anima-brain/releases/tag/demo-media-2026-11)、[英文 README](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/README.md)、[简体中文 README](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/README.zh-CN.md)、[依赖清单](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/pyproject.toml)、[许可证](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/LICENSE)、[第三方通知](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/THIRD_PARTY_NOTICES.md)、[素材权利](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/assets/README.md)。

## 仓库入口和职责

| 源码或目录 | 静态确认的职责 |
| --- | --- |
| `src/companion_engine/__init__.py` / `brain.py` / `sdk_models.py` | 导出 `CompanionBrain`、`BrainConfig`、`Settings`、`MemoryConfig`、`Engine`、图像音频输入及 `CallSession` 等。高层有角色、`chat` / `chat_sync`、`approve`、`pending`、`discard_pending`、`remember`、`delete_memory`、`memories`、`history`、`speak`、`transcribe`、`generate_image`、`call`、回执及关闭。 |
| `engine.py` / `memory.py` / `retrieval.py` / `evidence_index.py` | Engine 管角色、单轮准备/提交、事实修订和角色导出/遗忘。SQLite 按 owner 与角色做数据范围，支持 FTS5、有界候选、可选本地保存的向量和余弦/RRF 混合检索，原始话语、笔记、衍生摘要、事实时态和来源依赖分层。无 P2 Chroma 依赖。 |
| `runtime.py` / `generation.py` / `providers.py` | 默认需要自行配置模型或注入 Provider。兼容适配调用 Chat Completions，要求 JSON object 并校验；模型声称的来源引文需与当前用户原话或对应视觉观察文本匹配。读者、摘要、嵌入及视觉可能引入额外调用，各自有配置与回退。 |
| `automation.py` / `knowledge.py` / `emotion.py` | 后台维护、冲突和时态、摘要及个性/关系风格。新 SDK 默认启用 worker 与若干维护开关，且各角色持久化策略可覆盖默认值。情绪计算服务于角色表达的连续性。 |
| `calls.py` / `call_providers.py` / `call_http.py` | 麦克风 PCM、流式 ASR、回合处理、TTS、可选实时 Avatar、状态事件和断线清理。现成 WebSocket 为本地桥，鉴权模型不覆盖本项目家庭关系。 |
| `media.py` / `chat_images.py` | 图片理解及来源标记，与图片生成分离。视觉、图片生成、异步音频转写和合成均依赖相应 provider；模式与输入开关必须显式配置。 |
| `mcp_server.py` / `http_server.py` / `cli.py` / `ui/` | 本地 MCP stdio，可选 loopback HTTP API 和 streamable HTTP MCP 挂载。MCP 暴露 `prepare_turn`、`commit_turn`、`recall_evidence`、`semantic_recall`、审计、修订、导出及遗忘等工具。HTTP 使用本地 bearer 和 Host/Origin 检查，`/api/{action}`、可选 `/api/call` 与本地媒体。静态卡片可供支持 MCP Apps 的宿主使用。 |
| `examples/` / `examples/showcase/` | 离线固定结果、文本、WAV、视觉等示例，以及单信任用户的浏览器体验。Showcase 通过 React 壳和 TypeScript 媒体控制代码连接本地 HTTP；上游公开演示属于上游证据。 |
| `config.example.env` / `docs/` | 配置 SQLite 位置、BYOK、模型与路由。没有在提交内找到可直接使用的 Dockerfile/Compose。可容器化 SDK，实际镜像、路径、卷、运维与 TLS 要由本项目验证；loopback 示例的服务边界需保留。 |
| `tests/` / `.github/workflows/ci.yml` | 有记忆修订、版本、来源、混合召回、导出/遗忘、图片权限、WS Origin、打断、RTC 终止、回执隔离等测试。上游 CI 定义 Python 3.11/3.12、Ruff、pytest、离线 demo 和构建测试；本项目 Docker 默认 3.13，兼容性需在 P3.1 复验。 |

核心证据见 [公开导出](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/__init__.py)、[SDK](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/sdk.md)、[SDK 实现](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/brain.py)、[SQLite 引擎](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/engine.py)、[记忆检索](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/memory.py#L257)、[记忆架构](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/memory-parity.md)、[Provider](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/providers.py)、[媒体](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/media.py)、[部署与连接](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/connections.md)、[示例](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/examples/showcase/README.md)、[测试与验证](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/verification.md)、[CI](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/.github/workflows/ci.yml)。

## 运行证据边界

本次确认了入口、数据流、契约及测试源码。安装兼容性、中文召回、实时听感、真机浏览器、云账户权限、成本、并发与恢复时间留待授权后实测。现有上游测试和演示可用来挑选验收场景，性能数字应在本项目单独测量。

工作区保护校验覆盖 633 个可读的既有文件，报告写入前后 SHA-256 一致。部分历史 Chroma 快照二进制被其他进程占用，未纳入本次哈希比较。未打开数据库连接、启动服务或重跑 P2 索引验收，262 段以既有 P2.7.2 验收记录为准。
