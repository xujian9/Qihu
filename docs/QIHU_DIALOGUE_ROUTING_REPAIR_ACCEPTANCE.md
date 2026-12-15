# 栖护对话误路由修复与隔离验收

2026-12-14。Windows 本机隔离环境，Chrome 老人端和家属端。双端专项使用新建虚构账号及单独老人档案。

## 事故复现

用户原请求 ID 为 2e2c3881f665495592405a97e4a7d600。重新发出相同请求获得 ID a49fde64877a46fc9d77169f31dff65c，仍返回了相同类型的家庭故事。前端提交的是普通文字回合，FastAPI 收到后通过独立安全预检，规则把“故事”解释成记忆类别，又把问号或语气词当作回忆请求。LangGraph 随后调用 Anima Brain，在授权范围内取到一条家庭故事。此时没有专业 RAG 工具调用。本地 Qwen3-4B 原始基座在此轮只选证，最终正文由服务端的已确认记忆摘录构建，API 返回 personal_llm 和 generated=false。 [修复前复现](D:/Projects/ML/qihu-chat4b-base/story-incident-before.json)

证据条目来自旧 P7.5 照片撤销验收脚本。核对了当前隔离档案、精确 ID、类别、完整测试标题和正文后，通过受权 API 撤销这条已确认的测试事实，没有删除记录或操作真实用户数据。P7.5 脚本改成每次新建自己的虚构账号及档案。 [单条撤销回执](D:/Projects/ML/qihu-chat4b-base/story-fixture-isolation.json)

## 修改和边界

- 个人记忆意图需要回忆动作、指向当前授权对象的明确个人线索或已确认记忆指代，问号本身不触发回忆。显式创作和泛讲故事进入普通陪伴。混合问答仍逐项处理，创作＋证据各自交付，创作分支不接收记忆或 RAG 证据。
- 普通闲聊、故事、续写和情感回应走本地 4B 原始基座。明确个人查询由 Anima Brain 和授权检查处理，专业问题由已有 RAG 负责。正式 LoRA 仍只有影子职责。保留同会话的短期上文和虚构故事续写，普通上文仍为短窗口。
- 所有紧急请求沿原安全链在模型前分流。RAG 实测六库 262 段，源文件和索引未修改。当前云端未开启，百炼应用预算仍为 10 次，实测本地回合继续生成时 Redis 的云端当日计数仍为 10。
- 老人端收起调试追踪与内部证据编号，保留可以展开的来源标题、链接、原文和确认日期。P11 服务端审计与家属端必要来源能力保留。
- 主要修改位于 companion_routing.py、personal_memory.py、companion_quality.py、care_graph.py、companion.py、老人端陪伴页与来源组件。复现与自动化测试位于 scripts/local-test/qihu_dialogue_acceptance.py。

## 验收证据

[Chrome 逐轮原始结果](D:/Projects/ML/qihu-chat4b-base/story-dual-82/browser.jsonl) · [六库运行时统计](D:/Projects/ML/qihu-chat4b-base/story-rag-baseline.json)

| 实测分类 | 老人端 | 家属端 |
|---|---:|---:|
| Chrome 总轮数 | 41 | 41 |
| 本地纯对话或创作自由生成并交付 | 30 | 30 |
| 混合创作另有真实生成 | 1 | 1 |
| 普通陪伴进入证据检索 | 0 | 0 |
| 健康澄清及紧急规则处理 | 3 | 3 |
| 模型生成后被普通陪伴校验拦截 | 4 | 4 |

首个故事故障句，老人端请求 1f08f4113ed34ff7907b091418e5cb6d，家属端请求 71dfcfc60f5749788133f1d788bc347b；两轮均实际由本地 4B 生成原创故事，未调用记忆或 RAG。普通自由生成 HTTP P50/P95 为 2.77/4.54 秒。老人端混合记忆与专业题遇到一次选证校验拒绝，保留核实资料降级。未获共享的家属没有获得家庭事实；混合问答仍交付专业部分。专业例题仍有中文说明待审核提示。八条普通或创作用例因质量校验未交付自由生成，未计入通过数。

跨老人请求返回 404，撤销后已确认的事实无法再次检索。Chrome 与 Edge 专项验证了在新建虚构档案上的照片更正、授权撤销和重连后不恢复旧内容，朗读取消属于模拟播放器检查。 [完整逐轮报告](D:/Projects/ML/qihu-chat4b-base/story-dual-82/verified.json) · [隔离与撤销](D:/Projects/ML/qihu-chat4b-base/story-dual-82/boundaries.json) · [照片测试隔离复验](D:/Projects/ML/qihu-chat4b-base/story-p75-isolation-test.json)

后端全量 249 项通过、18 项跳过。补充路由用例之后的专项 45 项通过、1 项跳过。前端 51 项通过，ESLint、TypeScript 和 API 生产构建通过。Ruff 和 Git 差异检查通过。隔离网站已重启且健康检查通过。
