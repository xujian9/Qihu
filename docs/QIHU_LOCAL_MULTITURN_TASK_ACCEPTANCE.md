# 栖护本地 4B 多轮任务执行修复

2026-12-14 复现，2026-12-15 复验。Windows 隔离站及原始 Qwen3-4B Q4_K_M，使用新建测试账号和虚构老人档案。

## 定位

- 老人页的 chat.conversation 和家属弹窗的 conversationId 在每组消息内一致，界面串行提交并等待结果，未发现换会话或乱序。页面还会发送上一句用户文字作为旧路由提示，但本地陪伴当前使用服务端授权会话中的短时上下文。
- 旧服务端仅把上一条用户文字写入 local-chat。客户端发给 llama.cpp 的消息序列一直为 system、user。短回复到达模型时，上一轮的助手正文不存在；旧代码还将 previous_question 和 query 放入一个 user JSON。旧故事续写只允许有限句式，短同意或“随便”没有稳定执行语义。
- 真实基线在同一会话复现。“你随便说一个”只承诺讲星星故事，生成 16 token；“可以”复述“您说可以”，生成 5 token；“继续”反问“您需要我继续什么”，生成 7 token。三轮均被旧质量检查放行，均低于 100 token 上限。 [修复前实测](D:/Projects/ML/qihu-chat4b-base/story-multiturn-before.json)
- 运行时沿用 Qwen3 GGUF 内嵌 Chat Template，已检测角色插槽、assistant 生成前缀与 enable_thinking 开关。模板 SHA-256 为 a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8。llama.cpp 以 Jinja 模式运行，本地请求关闭思考输出，温度仍为 0。问题在应用组装的消息和任务识别。 [Qwen3 官方说明](https://github.com/QwenLM/Qwen3/blob/main/docs/source/getting_started/quickstart.md)

## 修复

- companion_context.py 保存最多两组已交付的 user/assistant 短时对话，仍使用会话加密作用域和 10 分钟过期。健康、安全、RAG、授权记忆及未交付模型输出不进入普通成功历史。故事可保存待交付状态，失败文本不充当虚构情节。
- companion_quality.py 区分新故事、让系统自选和延续已经生成的故事。完成态要求有足够的叙事正文和结尾标点，新故事还要有故事开场或实际推进。继续讲的内容还经过已有复读及安全检查。拒绝后保留有意义的状态，未新增自动重试。
- companion_text.py 使用真实 user、assistant 角色顺序，当前问题仍是末尾独立 user 消息。新故事不带聊天正文；续讲只使用已交付的虚构故事。200 以下的独立生成上限仅供故事使用，本轮实测配置为 192 token，普通聊天仍保留 100 token。历史题材只从当前会话的已表达主题选择。
- companion.py 继续通过现有 LangGraph 安全、权限、证据与回退路径，额外记录请求 ID、角色序列、参与的历史轮数、模型名称、生成 token、截断与校验状态。后端运行日志不打印聊天正文、私人记忆或秘密。验收文件里的完整回复均由虚构账号产生。
- 无模型训练、模型权重修改、冻结集修改或新增演示功能。

## 浏览器验收

[最终逐轮记录](D:/Projects/ML/qihu-chat4b-base/multiturn-accepted/turns.jsonl) · [A 至 E 检查](D:/Projects/ML/qihu-chat4b-base/multiturn-accepted/checks.json) · [同一时段两端并发记录](D:/Projects/ML/qihu-chat4b-base/multiturn-accepted/concurrent.json)

| 场景 | Chrome 双端结果 |
|---|---|
| A 创作和续讲 | “讲个故事”与“随便说一个”直接交付故事。“可以”“继续”“然后呢”推进前文，老人端依次生成 71、68、50、35、47 token。最后三轮带入 1、2、2 组真实角色历史。 |
| B 歌曲追问 | 两端实际推荐《茉莉花》，追问使用含助手推荐的上文，并说明推荐感受。 |
| C 疲惫追问 | 两端接上“没睡好”，结合上一轮疲惫表达继续关怀。 |
| D 历史故事 | 两端理解题材，交付古代驿站题材原创故事，第二轮各生成 39 token。 |
| E 双老人 | 两个 Chrome 会话交替追问均按本人话题正确回应，跨档案请求 HTTP 404。两条重叠请求中一条生成“折纸”，另一条触发单槽 busy 降级，未向模型发送该轮。 |

2026-12-15 最终浏览器共 26 次界面发送成功交付本地生成，无截断、无依据检索。另发 2 次重叠请求验证并发与隔离。首轮历史题材长输出被质量检查拦截，收紧提示后复测通过。首轮并发试验复用了完全相同的问题，模型重复回答被正确拦截，最后改用新的追问措辞检验跨账号隔离并保留并发保护。
工程回归最终为后端 257 项通过、18 项跳过，陪伴专项 77 项通过、1 项跳过，前端 51 项通过。TypeScript、ESLint、API 生产构建、后端变更范围 Ruff 与 Git 差异检查通过。隔离站 MySQL 和 Redis 就绪。
