# 栖护（Qihu）多模态感知与多智能体协同照护系统 — 最终交付与完成度报告

- **交付日期**：2026-12-15
- **仓库**：`https://github.com/xujian9/Qihu.git`（分支 `main`）
- **定位**：面向认知障碍老人日常居家照护的本地优先、隐私可控、安全规则独立前置的多模态智能照护系统（非比赛演示版）。

---

## 1. 总体完成度总览

| 分类 | 核心模块 / 能力 | 真实证据与说明 |
| --- | --- | --- |
| **已完成（已实现并通过真实/自动化验收）** | P1 老人端/家属端/管理员基础业务、认证与跨户权限隔离 | MySQL + Redis + FastAPI + Vue 3；第三阶段真机联调（`http://127.0.0.1:4324`）及第四阶段修复管理员 `/admin/users` 停启用 409 缺陷；陌生人跨户访问返回 `404`。 |
| **已完成** | P2 / P2.8 六库专业 RAG（**262 → 537 片段**，0 重复） | 严格开放许可核验（WHO / NIA / NHS OGL v3.0 / US VA / 香港卫生署，零 `alz.org`、零未核实网帖）；独立 48 题认知障碍专项评测 Top-1 39.6% → **50.0%**，Top-6 命中 **40/48 (83.3%)**，普通话 Top-6 **90.0%**，安全/证据不足边界 **100%**。详见 [P2_8_DEMENTIA_COVERAGE_EXPANSION_REPORT.md](P2_8_DEMENTIA_COVERAGE_EXPANSION_REPORT.md)。 |
| **已完成** | P3 Anima Brain 长期个人记忆闭环（提取 → 本人确认 → 分享 → 撤销） | 家属端不可代为确认（`403`）；撤销后立即可见性归零；与公共 RAG 严格物理与逻辑隔离。 |
| **已完成** | P4 LangGraph 多智能体 + 独立安全规则 + 脱敏安全告警闭环 | 紧急红旗（含粤语 `白車 / 心口翳悶 / 半邊身冇力 / 仆親`）绕过生成模型直出 `needs_clinician`，并自动写入脱敏 `CareEvent` 与 `Alert`（不泄露老人原始聊天记录）。 |
| **已完成** | 认知障碍专项闭环：实时时间定向、重复提问与七大主题 RAG 路由、家庭相册回忆、手指认知康复游戏 | 新增服务器实时时钟时间定向处理（支持普通话/粤语及反复询问不误拒）；扩展 `companion_routing.py` 七大认知障碍主题路由；老人端主界面配备模拟/数字时钟、时段提示与家庭回忆相册；已接入 `/elder/finger-exercise` 3D 手指康复训练。 |
| **已完成** | P5.4–P5.6 本地 Qwen3-4B（Intel Arc Vulkan）聊天、并发队列、日志与故障恢复 | 排查第三阶段 `model_error` 根因为本地输出质量门控拦截且缺少结构化原因日志；已补齐质量拒收/异常结构化日志、瞬态连接重试与 `LocalTurnQueue(wait_seconds=12)` 有界并发，配套 `chat4b_supervisor.py` 进程守护（1–15s 退避重启）。 |
| **已完成** | P7 本地视觉感知（SmolVLM-256M）与显式授权相机拍照 | 真实图片与浏览器显式授权摄像头拍照已接通；实测返回客观视觉描述，低质图片降级提示，不推断身份或医疗诊断。 |
| **已完成** | P8 照护计划、提醒、联系人新增与邀请码闭环 | 支持周期计划、安静时段、提醒核销与老人邀请码绑定（含新注册家属通过 `/family/elders/:id` 新增联系人并生成邀请码）。 |
| **已完成** | 数据可靠性：MySQL 真实 `mysqldump` 备份 + SHA-256 校验 + 隔离恢复一致性核验 | 使用 [backup_restore.py](scripts/ops/backup_restore.py) 对运行中 `qihu_local_test`（`127.0.0.1:13324`）执行真实逻辑备份（含 35 个 Anima Brain SQLite 记忆库），隔离恢复至临时库 `qihu_p4_restore_verify` 并核验 8 张核心表行数 **100% 一致**，未覆盖原库。 |
| **已完成** | P11 多模态事件上下文与跨轮会话证据追踪 | 会话轨迹、RAG 证据来源与权限边界经后端测试及第三阶段联调验证无回归。 |
| **部分完成** | 重复提问 / 拒绝照护前端专项交互 | 后端 RAG 与对话路由已覆盖，老人端支持提醒「稍后/跳过/没做成」；尚未提供独立的拒绝照护原因分类弹窗或重复提问次数统计徽章。 |
| **部分完成** | 家属端推送与通知配置 | 站内提醒与安全告警确认闭环已完成；邮件/外部短信推送服务尚未接入外部运营商，`Alerts.vue` 通知配置面板明确标注演示边界。 |
| **部分完成** | 研究/实验辅助页面与生产业务页共存 | `/family/dialect`（样例模拟工作台）、`/admin/models`（训练控制台）、`/admin/experiments`（实验评估）明确归类为**研究模拟页（非生产闭环）**；`/family/sensors` 设备开关已接真实接口但实体传感器硬件标注为「待接入」。 |
| **待外部条件验证** | 实体麦克风安静/噪声普通话与粤语母语者真人语音验收 | 固定音频与流式接口自动化已通过；真实外设、环境噪声及粤语母语者紧急语音需按 [MANUAL_HARDWARE_ACCEPTANCE.md](docs/MANUAL_HARDWARE_ACCEPTANCE.md) 执行人工验收。 |
| **待外部条件验证** | 实体摄像头真实场景拍摄与手部追踪验收 | 浏览器拍照与 SmolVLM 接口已通；实景光照/手持抖动/手部康复需按人工清单核验。 |
| **待外部条件验证** | Windows 整机重启后全栈恢复与长时稳定性 | 已完成单次进程守护与真实 MySQL 隔离恢复；真实整机断电/重启后恢复需按人工清单执行。 |
| **待外部条件验证** | 独立医学/照护人员双盲评测（P10.4） | 自动化质量回归与 P2.8 独立 48 题评测已通过，临床专家盲评待外部评审组织。 |
| **未完成（明确边界）** | 托管实时动态数字人视频流 & 亲属真实声音克隆上线 | 已完成接口适配、显式音色授权/撤销模型与降级保护；托管 RTC 数字人服务商与真实录音克隆流水线未启用（前端明确提示未开放，无伪造）。 |
| **未完成（明确边界）** | 4B LoRA 意图路由接管正式安全决策 | 当前仅保留影子模式观测；正式安全分流严格由独立确定性规则主导。 |

---

## 2. 第四阶段关键缺口修复与真实证据

### 2.1 认知障碍专项能力与模型稳定性（Tasks 1 & 3）
- **修改文件**：
  - [companion.py](backend/app/api/companion.py)：新增服务器实时时钟 `TIME_ORIENTATION_QUERY` 与 `time_orientation_reply()`（支持普通话/粤语时间定向与重复提问不误拒），并在本地输出质量拦截时记录结构化告警日志（不泄露原文）。
  - [companion_routing.py](backend/app/services/companion_routing.py)：扩展 `CARE_TERMS` 覆盖时间定向、现实导向、怀缅/老照片、幻觉妄想、被偷、我要回家、日落综合征与拒绝换衣/进食/照护。
  - [companion_text.py](backend/app/services/companion_text.py)：将 `LocalTurnQueue` 默认等待窗口由 5s 提升至 12s 以适应 4B 并发推理；补充 `RemoteProtocolError` 瞬态重连重试与全链路异常日志。
  - [test_p4_dementia_stability.py](backend/tests/test_p4_dementia_stability.py)：新增 4 项单元测试覆盖普通话/粤语时间定向、七大认知障碍路由、有界并发排队与瞬态连接重试。
- **验证证据**：`pytest backend/tests/test_p4_dementia_stability.py backend/tests/test_p62_companion.py` → **22 passed, 0 failed**。

### 2.2 真实 MySQL 备份与隔离恢复一致性（Task 4）
- **修改文件**：[backup_restore.py](scripts/ops/backup_restore.py)（新增自动定位本机 `mysqldump.exe`/`mysql.exe`、MySQL 表行数记录及 `restore-mysql` 隔离恢复校验）。
- **真实执行结果**（2026-12-15，目标 `127.0.0.1:13324 / qihu_local_test`）：
  - `qihu.sql` SHA-256：`612ca57b7c5b98354ff96b82071d56642c472bee524811edfbada4914c307c10`
  - 同步在线备份 **35** 个 Anima Brain SQLite 记忆库并逐一校验 SHA-256；
  - 隔离恢复至 `qihu_p4_restore_verify` 并核验一致：`users=114, elders=55, family_relations=119, memory_facts=62, memory_shares=5, reminders=1, care_events=1, alerts=1`（`consistency_verified: true`，核验后已自动清理临时库，未修改原库）。

### 2.3 前端完整性修复与研究页清晰隔离（Task 5）
- **修复缺陷**：
  - [care.ts](frontend/src/api/care.ts) & [types/index.ts](frontend/src/types/index.ts) & [System.vue](frontend/src/views/system/System.vue)：修复管理员账号（无 `elderId`）在 `/admin/users` 点击启停用户时因先调用 `elderPath()` 抛出 `409` 的真实 Bug，并修复 UUID 角色显示与管理员保护判断。
  - [ElderCompanionChat.vue](frontend/src/views/companion/ElderCompanionChat.vue)：将老人端开场推荐问句中误放的家属提问替换为老人端时间定向问句（`今天星期几，现在几点了？`）。
- **页面分类明确声明**：
  - **正式业务页**：`/login`、`/elder/chat`、`/elder/companion`、`/elder/media`、`/elder/finger-exercise`、`/family/dashboard`、`/family/elders/:id`、`/family/album`、`/family/reminders`、`/family/care-plans`、`/family/alerts`、`/family/voice-consents`、`/family/memories`、`/knowledge`、`/admin/users`、`/admin/logs`、`/settings/privacy`。
  - **研究模拟 / 硬件待接入页**：`/family/dialect`（方言模拟工作台）、`/admin/models`（训练演示页）、`/admin/experiments`（离线合成评测页）、`/family/sensors`（设备配置接库但实体硬件待接入）；已下线的 `ElderMemoryRoom.vue` 未挂路由。

---

## 3. 最终工程验收结果（Task 6）

| 检查项 | 命令 / 范围 | 实测结果 |
| --- | --- | --- |
| 后端全量测试 | `pytest backend/tests`（排除 Windows 沙箱 `os.link` 限制项 `test_p532_base_assets.py`） | **270 passed, 18 skipped, 0 failed**（190.04s） |
| 后端代码规范 | `ruff check backend scripts/ops/backup_restore.py scripts/rag/` | **0 errors** |
| 前端类型检查 | `npm run typecheck`（`vue-tsc --noEmit`） | **0 errors** |
| 前端代码规范 | `npm run lint`（`eslint .`） | **0 errors** |
| 前端单元测试 | `npm test`（`vitest run`） | **15 files, 53 passed, 0 failed** |
| 前端生产构建 | `npm run build`（`vite build`） | **Built cleanly in 32.51s** |
| 冻结评测集保护 | `git status --short backend/tests/fixtures` | 原有冻结测试集 **0 修改** |
| 安全与权重扫描 | 156 个待提交/变更文件密钥扫描 + 大文件检查 | **0 密钥泄露**，已将 `*.task`、`/frontend/public/mediapipe/`、`/finger-exercise-pro/` 加入 `.gitignore` |

---

## 4. 安装部署与本地运行说明（Task 7）

1. **环境要求**：Windows 10/11、Python 3.12+、Node.js 20+、MySQL 8.0（或 Docker/WSL Compose）、Redis 7+。
2. **后端安装**：
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\pip install -e ".[dev]"
   ```
3. **前端安装与构建**：
   ```powershell
   cd frontend
   npm install
   npm run build
   ```
4. **本地一键联调启动**：
   - 执行 `powershell -ExecutionPolicy Bypass -File scripts\local-test\launcher.ps1 -Action start`，启动后访问 `http://127.0.0.1:4324`。
   - 备份与隔离恢复示例：
     ```powershell
     backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py backup-mysql --port 13324 --user root --password <PWD> --database qihu_local_test --out <BACKUP_DIR>
     backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py restore-mysql --backup-dir <BACKUP_DIR> --port 13324 --user root --password <PWD> --target-database qihu_restore_verify --drop-after-verify
     ```
5. **模型与索引说明**：仓库不提交模型权重（`.gguf`/`.onnx`/`.task`）、本地数据库与隐私日志；本地部署时请按 `data/rag/README.md` 与 `docs/P5_3_STAGE3_WINDOWS_4B_ACCEPTANCE.md` 准备已校验的本地模型与六库索引。
