# 栖护本地优先 4B 聊天部署与隔离验收

2026-12-14，Windows Core Ultra 5 225H、32 GB RAM、Arc 130T，盘外资产独立存放。

## 模型与链路

- 聊天使用 `Qwen/Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c` 的三个官方原始分片，逐片核验固定长度与 SHA-256。从原始基座直接导出 F16，经 llama.cpp b12774 量化 Q4_K_M。没有从合并 LoRA 模型复制张量。F16 与 Q4 张量表共 398 项、名称和形状相同。Q4 文件 2,497,280,448 字节，SHA-256 `25ecbf5fe55554fcd46cd7594445bc1ce7ca7d17f12cbbe02b370ca273c74dec`。 [官方分片核验](D:/Projects/ML/qihu-chat4b-base/official-verification.json) · [文件哈希](D:/Projects/ML/qihu-chat4b-base/sha256.json)
- 已登录、获授权的老人或家属向 FastAPI 提交回合。独立安全规则、LangGraph 正式路由及 P11 追踪先于回复生成。普通文本默认使用本地基座。专业资料继续执行证据绑定，个人记忆继续在检索、发送与交付前检查权限及版本。文字粤语通过真实本地生成测试，未使用麦克风或以文字代替声学验收。
- 本地和云端普通上文分别存入会话短期加密 Redis 键，作用域包含登录会话、发言账号、老人档案及会话 ID，10 分钟过期。只缓存已成功交付的上一条普通文本及单独的虚构故事上下文。安全、记忆、计划及专业证据不进入普通文字上文，模型输出不写入长期记忆。
- 本地单槽、4,096 token 原生上下文，FastAPI 侧单并发、无私密文本排队、输入输出上限及 20 秒总限时；初始需要 6 GiB 可用 RAM。启用本地优先时不预占按天的云端额度。到达本地超时或服务异常时退回栖护提示。百炼必须由部署开关和用户选择同时启用，云端 10 次额度保持。失败不会自动切往云端。
- 4B 正式 LoRA 仍只属于影子路由试验。正式路由、急症规则、RAG 六库、冻结测试集和模型训练归档未改动。

## 可复现部署

原始权重仍使用 P5.3 官方分片核验入口。调用同一固定版本的 `convert_hf_to_gguf.py <原始基座目录> --outtype f16 --use-temp-file --outfile <新F16路径>` 与 `llama-quantize <F16路径> <新Q4路径> Q4_K_M 5`。完整文件通过哈希和张量比对后再构造部署 JSON。保留原始资产及 LoRA 输出。

已将经过本机验证的配置写入 `%LOCALAPPDATA%/Qihu/LocalTest/chat-4b.json`。 [配置副本](D:/Projects/ML/qihu-chat4b-base/chat-4b.json)

```powershell
pwsh -NoProfile -File scripts/local-test/launcher.ps1 -Action start
# 可选云端. 环境需提供 DASHSCOPE_API_KEY，网页仍须主动勾选
pwsh -NoProfile -File scripts/local-test/launcher.ps1 -Action start -AllowCloudChoice
```

启动器加载 Vulkan0、只监听环回 8075，向原生推理进程与 FastAPI 配发随机本机凭据；直接从浏览器进入 4324。模型配置可改用经校验的 Windows CPU 原生程序并留空 device。CPU 聊天耗时与长期运行故障恢复本轮未验收。停止整个隔离站使用同一启动器的 stop，保留已有数据库卷。

## 实测结果

双账号共 21 轮真实 API。11 轮自由生成均由本地基座交付，2 轮专业问答使用模型选取后的已核验证据，2 轮无合格授权记忆返回证据不足，4 轮症状和后续关怀以及 2 轮紧急求助仍由原规则处理。接受语音的后台约束和权限保留，本轮只测了粤语文字，没有实体 ASR 结果。

11 轮真实自由生成的 HTTP P50/P95 为 2.169/3.809 秒；服务端收到首个非空生成片段的 P50/P95 为 1.102/1.458 秒；平均生成速度 21.00 tokens/s。网页仍在整条回复通过校验后展示。原生进程工作集与 Windows GPU Process Memory 共享内存峰值分别为 3.58 和 3.35 GiB，35 个采样点，两指标计量范围可能重叠。P95 样本量有限，使用最近秩。 [逐轮 API](D:/Projects/ML/qihu-chat4b-base/acceptance-api.json) · [Chrome 双端](D:/Projects/ML/qihu-chat4b-base/acceptance-chrome.json) · [资源逐次采样](D:/Projects/ML/qihu-chat4b-base/resource-samples.jsonl)

Chrome 老人端和家属端均在未允许云端时收到本地 4B 回复；两端同一会话均正确回指“折纸”。原生未携凭据请求被 401 拒绝。模型异常回退通过注入失败测试验证，单独停原生进程的实机故障注入命令被执行环境阻止。本轮未宣称通过真实崩溃自动恢复。

## 修改位置

后端 `backend/app/services/companion_text.py`、`backend/app/api/companion.py`、`backend/app/core/config.py`。前端 API 类型、老人陪伴页、家属问答页。启动使用 `scripts/local-test/start-chat4b.ps1`、`launcher.ps1`、`serve.py`。新增本地流式、独立额度与无云端兜底测试。

工程回归：后端全量 247 项通过、18 项跳过。新增本地预算及故障分支后，Provider 与陪伴专项 36 项通过。前端 51 项通过，TypeScript、ESLint、API 生产构建和后端变更范围 Ruff 均通过。最后重启后 4324 就绪，健康检查返回 MySQL 与 Redis 正常。正式云端可选开关的真实付费调用本轮未执行。
