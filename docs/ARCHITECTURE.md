# 系统架构

## 一轮对话

```mermaid
flowchart TD
    UI[老人端或家属端] --> API[FastAPI 身份与会话校验]
    API --> M[文字、ASR 或视觉输入上下文]
    M --> S[独立安全分流]
    S -->|明确高风险| H[安全提示和人工求助入口]
    S -->|普通请求| G[LangGraph 子任务编排]
    G --> P[专业 RAG 核验]
    G --> R[已确认且获授权的记忆]
    G --> C[陪伴生成与照护计划读取]
    P --> O[交付前证据、权限与安全核验]
    R --> O
    C --> O
    O --> W[实际屏幕正文及可选朗读]
```

Vue 端通过同源 `/api/v1` 接口使用会话 Cookie，实时语音可用 WebSocket。识别原话、人工确认、视觉观察、授权记忆和专业证据来源分别记录。普通陪伴与创作无需强制调用 RAG 或私人记忆。高风险独立规则优先。照护计划单独授权并有确认流程。

## 组件和数据边界

| 组件 | 入口与数据边界 |
| --- | --- |
| API 与持久化 | [backend/app/main.py](../backend/app/main.py) 装配路由。MySQL 持有用户、授权、任务和状态；Alembic 管理迁移。 |
| LangGraph | [care_graph.py](../backend/app/agents/care_graph.py) 调度安全、分类、记忆、专业照护、陪伴和输出门控。照护计划组合接入见 [companion.py](../backend/app/api/companion.py)。 |
| 专业证据 | [backend/app/rag](../backend/app/rag/) 和 [knowledge.py](../backend/app/api/knowledge.py)。Chroma 检索，服务端核对片段与来源；中文解释和原文分开保留。 |
| 个人记忆 | [personal_memory.py](../backend/app/services/personal_memory.py)、[anima_index.py](../backend/app/services/anima_index.py)。Anima Brain 使用每位老人独立索引；返回前由业务数据库重新核实权限和事实版本。 |
| 状态与轨迹 | Redis 保存短期会话、协调和权限失效信号。请求能力及来源见 [multimodal_context.py](../backend/app/services/multimodal_context.py)，跨轮访问见 `backend/app/services/session_trace.py`（本机工作区）。 |
| 媒体 | [media_stream.py](../backend/app/api/media_stream.py)、[local_asr.py](../backend/app/services/local_asr.py)、[dialect_asr.py](../backend/app/services/dialect_asr.py)、[local_speech.py](../backend/app/services/local_speech.py)、[local_vision.py](../backend/app/services/local_vision.py)。视频和授权音色由独立 Provider 处理。 |
| 照护计划 | [care_planning.py](../backend/app/services/care_planning.py)、[care_notifications.py](../backend/app/services/care_notifications.py)。提醒由数据库持久化；待同意、到期和投递收据分开处理。 |

## 模型分工

隔离站真实陪伴使用 Qwen3-4B 未合并基座 Q4_K_M。Windows 原生 llama.cpp 提供推理，Vulkan 可选，CPU 可通过配置启动。Qwen3-0.6B 是早期本机路径。Qwen3-4B 合并 LoRA 用于影子意图候选，正式路由和紧急判定继续由服务端负责。Qwen-Plus 是显式选择的云端通道，应用预算适用于云端；本地失败留在本地回退路径。提供商、模型生成、服务端摘录、规则及失败状态分别记录。
