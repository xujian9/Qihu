# P4.3 协作可靠性改动

2026-11-27

## 证据与多轮

- `backend/app/rag/citation_rules.py` 使用目前的关系校验及定向候选检索。对题目中的具体预测关系或疾病特异性要求，只有原文支持才作为依据。
- `backend/app/agents/care_graph.py` 转发 P2 每个必要子题的证据 ID。`backend/app/api/companion.py` 在模型选证及最终呈现时重新核对这些绑定。保留老版响应状态 `insufficient`，新增机器可读的 `evidence_status=insufficient_evidence`。部分主题有证据时，结果为 `partial` 并注明缺证。双端继续使用现有来源组件。
- `backend/app/services/companion_context.py` 将授权会话的主题锚点加密缓存 10 分钟。作用域包括会话令牌、登录用户、老人和会话 ID。缓存只用于恢复检索意图，记忆内容和授权每轮重新查询。未保存回答、已检索的记忆列表或对话全文历史。Redis 若开启持久化，加密记录可能进入其存档。

## 权限与取消

- `backend/app/repositories/ownership.py` 为文字只读回合拆开写入权限要求和持锁时间。保留原先可写的关系角色要求。获准的记忆读取在短事务内运行，RAG 不持有这把锁。返回证据前复核 Redis 登录会话、用户状态、老人关系、会话归属和记忆版本。启用模型时，现有调用前后的权限复核继续生效。
- `backend/app/api/companion.py` 监听请求连接。断开时 LangGraph 停止后续节点，FastAPI 抑制断开后的响应发送。候选写入仍在一个事务内。提交前检测断开即回滚，若数据库已完成提交，则保留完整提交的结果。
- `backend/app/rag/query_work.py` 提供请求级期限、断开信号和查询向量。专业工具最多四个工作位，并为排队设置上限。原生 Chroma 与 ONNX 调用若已进入底层，最多等待该调用返回，后续步骤不再执行。外层可停止等待，工作位直到后台工作退出才归还。Anima SQLite 与事务提交仍是同步操作，在节点边界检查取消。
- `backend/app/rag/retrieve.py` 与 `backend/app/rag/unified.py` 在各子题及原生检索边界检查信号。请求内共用相同编码输入的查询向量。只复用当前发布快照校验过的片段计数。

[ASGI 断开协议](https://asgi.readthedocs.io/en/latest/specs/www.html) · [剖析和实测记录](P4_3_CONCURRENCY_PERFORMANCE.md)
