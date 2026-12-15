# 栖护 P5.6 长对话与本地模型服务验收

2026-12-15，Windows 隔离站。对话服务使用 Qwen3-4B 基座 Q4_K_M、llama.cpp 和 Intel Arc 130T Vulkan；云端调用关闭。测试数据均为虚构场景。

## 实现

- `backend/app/services/companion_context.py` 使用已有 Redis 短期上下文，按登录会话、用户、老人和对话加密隔离。最多保留最近 32 组，10 分钟过期。普通聊天选最近 3 组；明确追问开头时补入最早仍在窗口内的一组。续讲仅选择最近两段虚构故事，主动换话题时清理上下文。模型输入仍受字节预算约束。
- `backend/app/services/companion_text.py` 保留一个执行槽，只允许再等一轮。排队最多 5 秒，已有等待者时提示稍后再试，实际推理另受自身超时约束。调度前再次核验身份与权限。
- `backend/app/api/companion.py`、`backend/app/schemas/contracts.py`、`frontend/src/api/personalMemory.ts`、`frontend/src/views/companion/ElderCompanionChat.vue` 以当前请求标识取消普通文字轮次。取消只影响相同登录会话、用户、老人和对话内匹配的请求。界面保留草稿，避免为已取消请求追加气泡。
- `backend/app/services/companion_fallback.py` 区分排队超时、已满与模型故障。失败轮次不会覆盖已交付的普通聊天记录。
- `scripts/local-test/start-chat4b.ps1` 启动 `chat4b_supervisor.py`。原生进程退出时自动重启，复用 API 会话凭据；启动前检查可用物理内存。中断请求返回降级信息，后续请求可重新生成。
- P5 影子路由、独立安全规则、RAG、授权记录和撤销流程继续由原有服务负责。短期会话记录没有写入长期记忆，也没有使用模型生成的摘要。

## 真实长对话和资源采样

同期 Chrome 验收包含老人端同一会话 32 轮和家属端 2 轮，34/34 由本地模型生成，0 次截断。第 10、20、30 轮均找回开头的“蓝色纸”；每次只传入 4 组历史。家属端追问返回“练习书法”。语音请求的正文与屏幕回复相同，Chrome 触发了音频 `playing` 事件。长期记忆单独查询，撤销前可引用指定事实，撤销后事实不再出现于证据列表。

| 指标（34 个真实生成样本） | 平均 | P50 | P95 |
| --- | ---: | ---: | ---: |
| Chrome 点击到结果展示 | 2.286 s | 2.275 s | 2.558 s |
| FastAPI 请求处理 | 2.015 s | 2.020 s | 2.302 s |
| 首个非空模型输出 | 1.275 s | 1.284 s | 1.520 s |
| 解码速度（token/s） | 19.13 | 19.21 | 21.13 |

Windows `WorkingSet64` 与 GPU 进程共享内存计数器同期实测。采样工作集峰值约 3.75 GiB，共享显存约 3.42 GiB，两者计量可能重叠，不能相加当作总占用。

逐轮原始数据位于项目外 `D:/Projects/ML/qihu-chat4b-base/p56-verified/turns.jsonl`，资源样本位于同目录上一级的 `p56-resource.jsonl`。逐轮数据保存了模型来源、角色序列、历史轮数、生成 token、是否截断、回复、证据数及耗时。量化指标基于表中真实生成样本；规则回复和单元测试不进入统计。

## 双端排队和取消

在 Chrome 同时打开老人端和家属端，家属请求占用推理槽时，老人请求实测等待 3.894 秒后进入模型并交付本地生成。下一轮在等待中点击“停止等待”，后端记录取消位置为 `model_queue`，界面保留草稿，无额外消息气泡；紧接着的追问成功使用上次已交付的“折纸”上下文。原始证据保存在项目外 `p56-queue-api`。队列已满、等待超时、取消后释放和取消令牌作用域另有自动化覆盖。

## 真实进程故障恢复

脚本终止隔离站 llama.cpp 子进程，故障期间请求返回 `upstream` 降级且 `generated=false`。监督进程启动新 PID，7.45 秒内完成故障检测、重启与首次恢复生成。使用同一 Chrome 登录会话的追问收到“您一开始说选的是蓝色纸”，确认仍使用 4 组有效历史。原始结果见项目外 `p56-closeout/checks.json`。此前一次故障尝试使用了单独登录的测试客户端，只验证了模型重启；会话隔离阻止该客户端读取原浏览器登录会话的上下文。

## 验收方法与限制

- `python -X utf8 scripts/local-test/qihu_p56_acceptance.py <未存在的输出目录>` 执行长对话、双端、朗读和撤销检查。独占隔离站时追加 `--fault`，脚本校验监听进程确实归属隔离站后，仅终止该原生推理子进程。
- `python -X utf8 scripts/local-test/qihu_p56_queue_acceptance.py <未存在的输出目录>` 验证双端竞争、等待、取消和草稿。
- 没有验证超过 32 轮后任意早期事实都可召回，也没有采用生成式摘要。验收覆盖 Chrome 实际播放事件，扬声器听感、连续多小时运行、整机重启恢复及多个 FastAPI worker 共享单槽仍待验证。显式取消与单槽调度的验证范围是当前单 worker Windows 本机架构。
- 最终后端 pytest 为 262 通过、18 跳过。前端 Vitest 为 51 通过，ESLint、TypeScript 和 API 生产构建通过。P5.6 文件通过 Ruff；整库 Ruff 尚有既有 P5.2 测试导入排序错误。构建仍提示部分 RTC 和渲染分包超过 500 kB。
