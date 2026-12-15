# 栖护（Qihu）版本冻结与发布核对清单（Release Checklist）

- **当前候选版本标签**：`v1.0.0-rc1`（软件工程与本机全栈实测通过；待外部真人语音/实体摄像头/整机重启人工签收后晋升 `v1.0.0`）
- **目标仓库与分支**：`https://github.com/xujian9/Qihu.git` · `main`
- **核对日期**：2026-12-15

---

## 一、已完成并核验通过的软件与本机实测项

- [x] **六库专业 RAG（537 片段，0 重复）**：来源与开放许可核验完整（WHO / NIA / NHS OGL v3.0 / US VA / 香港卫生署），本机运行区 `%LOCALAPPDATA%\Qihu\LocalTest\rag\indexes` 已同步并实测命中（48 题独立认知障碍评测 Top-6 命中 **40/48 = 83.3%**，安全/证据不足边界 **100%**）。
- [x] **七大认知障碍专项场景本机实测通过（7/7）**：重复提问、时间定向（普通话/粤语及反复询问）、家庭回忆与权限撤销隔离（含防编造与创作防误路由）、困惑沟通（无自动诊断）、拒绝照护、生活提醒闭环、普通话与粤语纯文本/语音紧急安全分流（脱敏告警不泄露原文）。
- [x] **真实本机多模态服务核验**：Windows SAPI TTS（`Microsoft Huihui Desktop`，真实合成 207,380 字节 24kHz PCM WAV）与 SmolVLM-256M 本地视觉感知（低细节图片安全降级，无幻觉）实测通过。
- [x] **长期稳定性、延迟与崩溃恢复**：Qwen3-4B Vulkan 实测 P50 = `2504.4 ms`、P95 = `4829.5 ms`；3 路并发有界队列安全通过；强杀 `llama-server.exe` 子进程后 `chat4b_supervisor.py` 在 **7.77 秒**内自动拉起新进程恢复对话，且宕机期间独立安全规则照常触发 `needs_clinician`。
- [x] **服务启停与真实 MySQL 隔离恢复**：完成 `launcher.ps1` 完整 `stop -> start` 验证；完成 `qihu_local_test` 真实 `mysqldump` + **37** 个 Anima Brain SQLite 在线备份、全部文件 SHA-256 核验、以及临时库 `qihu_p5_restore_verify` 隔离恢复 8 张核心表行数 **100% 一致**（未覆盖原库）。
- [x] **工程质量门禁**：后端 `pytest` 全部通过（0 failed）、`ruff check` 0 errors；前端 `vue-tsc` 0 errors、`eslint` 0 errors、`vitest` 15 files / 53 passed、`vite build` 生产构建通过。
- [x] **冻结评测集与隔离规则零回归**：`backend/tests/fixtures` 下原有冻结评测集 0 修改；Anima Brain 个人记忆与公共 RAG 隔离规则未削弱；独立安全规则始终优先于生成模型。
- [x] **仓库安全与权重扫描**：待提交代码 **0 密钥泄露**，模型权重（`.gguf`/`.onnx`/`.task`）、数据库文件（`.sql`/`.sqlite*`）、运行日志与隐私媒体均已被 `.gitignore` 隔离；仅推送 `main` 与发布标签，不推送 `refs/codex/*`，严禁强制推送。

---

## 二、待外部人工实机签收项（晋升正式 `v1.0.0` 前必检）

> 以下项目依赖真实人类发音、实体环境拍摄、操作系统真实整机重启或外部临床评审，**严禁以模拟数据替代**。详细操作步骤见 [docs/MANUAL_HARDWARE_ACCEPTANCE.md](docs/MANUAL_HARDWARE_ACCEPTANCE.md)。

- [ ] **实体麦克风真人普通话测试**（安静环境 + 50–60 dB 背景噪声 + 不同语速/停顿/重复提问）
- [ ] **粤语母语者真人语音测试**（日常照护表达 + 粤语紧急求救词 + 人工确认门禁核验）
- [ ] **实体摄像头实景拍摄与手部康复追踪**（`/elder/media` 真实物品拍摄 + `/elder/finger-exercise` 实机手势追踪）
- [ ] **Windows 真实整机重启恢复**（重启操作系统后运行 `launcher.ps1 -Action start`，核对 `/api/v1/health/ready` 与数据库/记忆行数一致）
- [ ] **独立临床/照护人员双盲评测**（P10.4 协议，外部组织评审）

---

## 三、明确未启用/研究模拟边界（非缺陷，发布时如实声明）

- **研究模拟页（非生产闭环）**：`/family/dialect`（方言样例模拟台）、`/admin/models`（训练演示页）、`/admin/experiments`（离线合成评测页）、`/family/sensors`（设备开关接库但实体传感器硬件待接入）。
- **未启用外部托管服务**：动态数字人托管 RTC 视频流、亲属真实声音克隆流水线、外部邮件/短信告警通道、百炼云端 Qwen-Plus（默认关闭，需显式配置）。
- **影子模型边界**：Qwen3-4B LoRA 仅作影子意图观测，不接管正式安全路由。

---

## 四、人工签收完成后晋升 `v1.0.0` 的命令

待上述「二、待外部人工实机签收项」全部人工执行并留档后，可执行以下命令创建并推送正式 `v1.0.0` 标签（禁止使用 `--force`）：

```powershell
git tag -a v1.0.0 -m "Release v1.0.0: Qihu Multimodal Dementia Care System (hardware & reboot sign-off complete)"
git push origin v1.0.0
```
