# P4.1 LangGraph 多智能体架构

2026-11-26 · 隔离开发环境

P4.1 在现有文字会话接口 `POST /api/v1/elders/{elder_id}/conversations/{conversation_id}/turns` 内运行。后端在调用图之前完成会话认证、频率限制、老人档案访问和会话归属检查。Graph 从后端取得当轮已限定权限的工具。请求正文无法指定工具、改变权限或选择记忆存储路径。

## 协作流程

```mermaid
flowchart TD
  START["FastAPI 认证与会话授权"] --> GATE["安全 Agent · 输入检查"]
  GATE -->|需分流| RESULT["返回本轮状态"]
  GATE -->|可继续| ROUTE["后端意图路由"]
  ROUTE -->|普通交流| ANSWER["陪伴 Agent · 整理输出"]
  ROUTE -->|记忆或联合| MEMORY["认知与记忆 Agent"]
  ROUTE -->|专业照护| CARE["日常照护 Agent"]
  MEMORY -->|保存候选| RESULT
  MEMORY -->|仅记忆| ANSWER
  MEMORY -->|联合| CARE
  CARE -->|获得证据或降级| ANSWER
  CARE -->|需分流| CHECK["安全 Agent · 输出检查"]
  ANSWER --> CHECK
  CHECK --> RESULT
```

| Agent | 调用现有能力 | 输出 |
| --- | --- | --- |
| 陪伴 | 原有统一文字 Provider 与双端输出规则 | 云模型关闭时返回本地状态或来源摘录。配置并授权模型时，普通交流可使用自然语言生成，带证据问题走证据 ID 选择 |
| 认知与记忆 | Anima Brain 检索、关系授权、原有候选确认 | 授权的确认记忆及其版本。找不到记录、索引暂不可用或命中同名冲突时提供相应提示 |
| 日常照护 | P2 六库统一检索及证据选择 | 稳定证据 ID、文档 ID、来源地址和许可、原始文件名、页码或段落定位 |
| 安全 | P2 风险分流、地区政策及注入检查，补充生成内容检查 | 对危险输入先分流。对自由生成文本中命中的明显诊断、处方调整或延误求助指令返回求助提示 |

使用 LangGraph 1.2.24 的 `StateGraph`，依赖安装和图运行均在 Python 3.13.12 实测。运行上下文通过 `context_schema` 注入调用接口。混合问题先查授权记忆，再查专业资料，两个工具各执行一次。按顺序执行便于复用现有事务与权限检查。最长路径 6 个节点，递归上限 12，无回边或自动重试。每轮关闭 checkpoint 和 LangSmith tracing。 [LangGraph 1.2.24 发布说明](https://pypi.org/project/langgraph/1.2.24/) · [StateGraph API](https://docs.langchain.com/oss/python/langgraph/graph-api)

## 数据和运行边界

- 权威记忆记录和访问范围继续由现有数据库管理。Anima Brain 从独立的老人索引查找候选 ID，后端按老人 ID、确认状态、关系和授权过滤返回记录。
- 专业检索接收清理后的专业问句。个人记忆不参与专业知识索引，两类证据单独标记。专业查询沿用 P2 的地区和安全规则。
- 最近一轮的问句用于识别跟进意图，检索时重新查询权限和来源。普通文字问答继续使用现有的不批量落库策略。
- 家属端可收到当轮 Agent、工具、状态、耗时和证据数量。老人端省略调试信息。服务器日志包含随机请求 ID 和这些运行字段。
- 专业检索每进程最多占用 4 个工作位，等待上限 15 秒。已经开始的本地检索可能在超时后完成，结果被丢弃。记忆检索沿用现有同步存储调用，对错误与返回的超时做降级，尚无额外的独立墙钟截止。
