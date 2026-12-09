# P2.7 专业 RAG Agent 接口

版本 `p2.7.2`。覆盖医学、日常照护、沟通、安全、营养睡眠和家属照护支持。Agent 可通过同一 HTTP 契约查询，专业知识的读取不访问个人记忆、家庭相册、对话或老人档案。

## 调用

`POST /api/v1/knowledge/agent-query` 使用现有登录凭据，服务端仅允许家属或管理员角色。原有 `/knowledge/retrieve`、`/knowledge/answer` 与资料详情仍可调用。查看完整 JSON Schema 可访问 `/openapi.json`。

```json
{
  "query": "怎么分担照护任务；夜间怎样照亮去浴室的通道？",
  "corpus": "all",
  "top_k": 5,
  "intents": [
    {"query": "家属如何分担照护任务", "corpus": "caregiver_support"},
    {"query": "夜里怎样照亮去浴室的通道", "corpus": "safety_guides"}
  ]
}
```

| 请求字段 | 规则 |
| --- | --- |
| `query` | 2–360 字符，原问题全文。医疗与急险检查会检查全文及每个子问题。 |
| `corpus` | 一个库或 `all`。库名使用 `medical_knowledge`、`caregiving_guides`、`communication`、`safety_guides`、`nutrition_sleep`、`caregiver_support`。 |
| `category` | 可选主题。有效取值从 `GET /api/v1/knowledge/status` 的库分类获取。 |
| `top_k` | 1–20，控制 `items` 最多返回多少条。 |
| `intents` | 可选，最多 4 项。每项包含 `query`、`corpus`、可选 `category`。子问题不得超出外层范围。留空时有明确分隔和主题线索的联合问题尝试拆分。 |
| `jurisdiction` | 正式地区政策必须显式提供。当前支持引用中国大陆国家层面 `CN`、北京市 `CN-BJ` 正文。地区冲突、缺少适用证据或者仅能判断个人申请时返回证据不足。 |

## 结果

- `status` 为 `answered`、`partial`、`insufficient` 或 `needs_clinician`。收到 `partial` 时只允许使用已支持的方面。收到 `needs_clinician` 时保留原分流信息，停止其他自动推断。
- `intents[]` 含子问题、范围、状态与 `evidence_ids`。 `claims[]` 含 `intent_id`、`evidence_id` 和逐字摘录的 `text`。这三者可与 `evidence[]` 一一核对。
- `evidence[]` 含稳定片段 ID、原始文件和所在库、发布机构、原始来源链接、PDF 物理页或网页段落 `locator`、许可链接、`review_status` 及 `score`。有地区约束时还含 `jurisdiction`、`effective_date`、`expires_on`。分数只表示向量相似度，未进行概率校准。
- `items[]` 是去重后的候选池输出，未被选中引用的内容不能直接用作结论。如果 `top_k` 小于子问题数，部分子问题的最终证据可能只出现在 `evidence[]`。
- `version` 标识检索配置。 `releases` 保存各库已发布索引版本。`latency_ms` 为请求在后端的时间，`notice` 保存适用范围或分流提示。
- HTTP 401/403 表示身份或范围不足，422 表示输入校验失败，503 表示索引未建立或服务不可用。调用者应以实际响应状态为准，避免用其他未受同等审查的来源静默替代。

本阶段已完成 HTTP 调用与角色隔离验证。未来 Agent 应当原样回传可追溯的引用，并把无法获得的证据明确留空。接口可开始联调，跨主题引用质量仍待达到 P2 最终验收要求。
