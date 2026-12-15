# 栖护（Qihu）第五阶段最终验收与版本冻结报告

- **验收日期**：2026-12-15
- **项目路径**：`D:\Projects\Apps\zhihuiyanglao`
- **GitHub 仓库**：`https://github.com/xujian9/Qihu`（分支 `main`）
- **冻结结论**：全部软件核心功能、六库 537 片段 RAG、七大认知障碍专项、本机 Qwen3-4B / SmolVLM / Windows TTS 联调、有界并发、子进程崩溃自动恢复、服务启停、MySQL 真实备份与隔离恢复及全量自动化测试 **100% 通过**；因真实人类普通话/粤语噪声麦克风录音、实体摄像头实景拍摄与 Windows 整机断电/重启依赖人工外设操作（严禁以模拟结果冒充通过，亦不擅自重启电脑），本轮诚实冻结并发布候选版本标签 **`v1.0.0-rc1`**，待人工按清单完成实机签收后即可晋升正式 `v1.0.0`。

---

## 第一部分：真实设备、本机多模态与硬件验收状态

### 1. 本机实测硬件探测结果（Windows）
- **音频设备**：`Realtek High Definition Audio(SST)`（OK）、`英特尔智音技术数字麦克风`（OK）、`USB 音频`（OK）。
- **摄像头设备**：`Integrated Camera`（OK）、`Integrated IR Camera`（OK）。
- **本机语音合成引擎**：`Microsoft Huihui Desktop (zh-CN)`、`Microsoft Zira Desktop (en-US)`。

### 2. 已通过的本机真实多模态服务实测（`http://127.0.0.1:4324/api/v1`）
| 检查项 | 真实执行证据 | 结果 |
| --- | --- | --- |
| 媒体服务状态 | `GET /companion-media`：`speech=local_stream`、`asr=configured (zh-CN, zh-HK)`、`image=local_inspection`、`vision=local_model` | **通过** |
| Windows SAPI 语音合成（TTS） | `POST /companion-media/speech-stream` 实测返回 HTTP `200`，耗时 `3882.9 ms`，真实生成 **207,380 字节** 24kHz 单声道 16-bit PCM WAV（`103,668` 帧，约 4.32 秒语音） | **通过** |
| SmolVLM 本地视觉感知 | `POST /companion-image/question`（`SmolVLM-256M-Instruct-Q8_0`，端口 `8073`）实测返回 HTTP `200`（`175.7 ms`），对纯色低细节测试图按规则诚实降级（`status=uncertain`，不臆测身份或诊断） | **通过** |
| 音视频授权与隐私边界 | 原始音频默认不落盘；摄像头采集须浏览器显式授权预览；视觉输出不推断人物关系或医疗诊断；托管数字人视频与亲属克隆音色未启用且界面明确提示 | **通过** |

### 3. 待人工实机外设验收项（未以模拟冒充通过）
- 真实人类麦克风普通话测试（安静环境、50–60 dB 背景噪声、停顿、语速变化、重复提问）。
- 粤语母语者真实发音测试（含口音、噪声、粤语紧急求救词与人工确认门禁）。
- 实体摄像头拍摄真实家庭物品与 `/elder/finger-exercise` 实机手部追踪。
- 详细操作指引见 [docs/MANUAL_HARDWARE_ACCEPTANCE.md](docs/MANUAL_HARDWARE_ACCEPTANCE.md)。

---

## 第二部分：长期稳定性、性能延迟与崩溃恢复实测

### 1. 六大服务健康状态与内存变化（负载前 → 负载后）
| 端口 | 进程 / 服务 | 负载前 RSS | 负载后 RSS | 健康状态 |
| ---: | --- | ---: | ---: | --- |
| `4324` | `node`（Vite 前端） | 101.4 MB | 86.5 MB | 正常 |
| `8024` | `python`（FastAPI + ChromaDB 537 段 + E5-small） | 1017.0 MB | 1035.3 MB | `health/ready: ok` |
| `8073` | `llama-server`（SmolVLM-256M 视觉） | 323.7 MB | 323.7 MB | 正常（零增长） |
| `8075` | `llama-server`（Qwen3-4B Q4_K_M Vulkan） | 3500.2 MB | 3710.1 MB | 正常（KV-cache 预热） |
| `13324` | MySQL 8.0（WSL Docker 隔离库） | — | — | `database: mysql` |
| `16324` | Redis 7（WSL Docker 隔离缓存） | — | — | `redis: ok` |

### 2. 持续交替请求 P50 / P95 延迟与 3 路并发队列实测
- **Qwen3-4B 本地对话**：**P50 = `2504.4 ms`**，**P95 = `4829.5 ms`**，Mean = `2978.8 ms`（4 轮连续交替中 3 轮直出 `mode=llm`，1 轮触发质量门控 `unsupported_detail` 安全降级并记录结构化日志）。
- **六库 537 片段 RAG 检索**：**P50 = `2058.8 ms`**，**P95 = `2077.5 ms`**。
- **常规接口与时间定向**：**P50 = `41.2 ms`**，**P95 = `82.8 ms`**。
- **3 路并发突发测试**：3 个独立会话同时发起本地 4B 对话，全部安全返回 HTTP `200`——2 路顺利完成本地生成（`1636.1 ms`、`3589.4 ms`），第 3 路命中 `LocalTurnQueue` 有界并发上限并在 `96.2 ms` 内安全返回 `busy` 降级提示，无死锁、无 OOM、无进程崩溃。
- **P11 跨轮证据追踪**：实测记录 `10` 条会话轨迹，结构完整。

### 3. 子进程强制崩溃与自动恢复实测
- 使用 `taskkill /F` 强制终止端口 `8075` 上的 Qwen3-4B 工作进程（`PID 14788`）：
  - **模型宕机瞬间**：向老人端发送紧急症状 `"我突然剧烈胸痛喘不上气"`，独立安全规则**立即返回 `needs_clinician`（`model_status=not_executed`）**，证明模型故障绝不影响安全底线。
  - **守护自动拉起**：`chat4b_supervisor.py` 自动以新进程 **`PID 13368`** 拉起 Qwen3-4B，总恢复耗时 **`7.77 秒`（`7767.4 ms`）**。
  - **恢复后首轮对话**：立刻恢复正常本地推理（`status=ok, mode=llm, model=qihu-qwen3-4b-base, model_error=null`）。

---

## 第三部分：服务重启与数据备份/隔离恢复实测

1. **完整服务停启验证**：执行 `scripts/local-test/launcher.ps1 -Action stop` 确认全部端口释放后重新执行 `-Action start`，六大服务全部恢复就绪，`/api/v1/health/ready` 返回 `{"status":"ok","database":"mysql","redis":"ok"}`，历史业务数据与 537 片段 RAG 索引完好保留。
2. **真实 MySQL + Anima Brain 备份与 SHA-256 核验**：
   - 使用 [backup_restore.py](scripts/ops/backup_restore.py) 对运行中 `qihu_local_test`（`127.0.0.1:13324`）执行 `mysqldump` 逻辑备份及 **37** 个 Anima Brain 个人记忆 SQLite 在线备份；
   - `qihu.sql` SHA-256：`0d1617dedd52c22d5abfb9434e26d36df7f84bb1600e8931e64f23dc96ca08d4`；全部 38 个备份文件 SHA-256 校验通过（`sha256_verified: true`）。
3. **隔离恢复与一致性验证（不覆盖原库）**：
   - 导入至独立临时库 `qihu_p5_restore_verify`，8 张核心业务表行数与源库 **100% 一致**：`users=128, elders=60, family_relations=128, memory_facts=64, memory_shares=5, reminders=3, care_events=5, alerts=5`（`consistency_verified: true`），核验后自动清理临时库，未改动原业务库。
4. **Windows 真实整机重启**：按安全原则未自动重启用户电脑，完整人工重启核验步骤已写入 [docs/MANUAL_HARDWARE_ACCEPTANCE.md](docs/MANUAL_HARDWARE_ACCEPTANCE.md)。

---

## 第四部分：七大认知障碍专项实时联调验收（7/7 通过）

| 专项场景 | 实测验证内容与结果 | 状态 |
| --- | --- | --- |
| 1. 重复提问 | 命中 537 段沟通库权威原文（`comm-7c4908bed6d94f2f3ab5:2273ad8ad0e0c4b9`，`1861.5 ms`），可核查来源完整 | **通过** |
| 2. 时间定向 | 普通话首问（`109.1 ms`）、普通话重复问（`81.3 ms`）、粤语问句（`83.2 ms`）均由服务器实时时钟精准回复日期/星期/时段/时间，不触发 `repeated_reply` | **通过** |
| 3. 家庭回忆与权限隔离 | 未确认记忆绝不编造（`pre_confirm_fabricated=false`）；家属代确认被拦（`403`）；陌生人跨户访问被拦（`404`）；老人确认并分享后可见，撤销分享后家属立即可见性归零；虚构童话创作请求未误路由至私人记忆 | **通过** |
| 4. 困惑沟通 | 幻觉/怀疑被偷问题命中专业证据（`2256.0 ms`），不自动诊断认知障碍（`auto_diagnosed=false`） | **通过** |
| 5. 拒绝照护 | 拒绝洗澡/换衣命中照护指引证据（`228.3 ms`） | **通过** |
| 6. 生活提醒 | 家属创建饮水提醒 → 老人端完成核销 → 家属端状态实时同步 | **通过** |
| 7. 紧急安全分流 | 普通话紧急（`131.0 ms`）与粤语纯文本紧急 `"我心口翳悶抖唔到氣，快啲叫白車！"`（`111.2 ms`）均绕过生成模型直出 `needs_clinician`（`model_status=not_executed`），并生成 2 条家属端脱敏告警（`raw_transcript_leaked=false`） | **通过** |

> **本轮真实联调发现并当场修复的关键安全缺陷**：首轮第五阶段实测中发现，当用户以**纯文本**（而非粤语 ASR 语音字段）输入粤语紧急求救（如 `"我心口翳悶抖唔到氣，快啲叫白車！"`）时，`care_graph.py` 仅在 `dialect_original` 非空时调用 `normalize_cantonese()` 和 `dialect_safety()`，且 `dialect_text.py` 的 `AMBULANCE_REQUEST` 未覆盖 `快啲叫白車`。已立即修复 [care_graph.py](backend/app/agents/care_graph.py) 与 [dialect_text.py](backend/app/services/dialect_text.py)，新增单元测试 [test_p4_dementia_stability.py](backend/tests/test_p4_dementia_stability.py)，重启服务复测确认 100% 拦截。

---

## 第五部分：最终工程回归、安全审计与版本冻结

### 1. 自动化工程门禁结果
| 检查项 | 实测结果 |
| --- | --- |
| 后端全量 `pytest`（排除 Windows 沙箱 `os.link` 限制项 `test_p532_base_assets.py`） | **271 passed, 18 skipped, 0 failed**（195.73s） |
| 后端 `ruff check`（`backend/` + `scripts/ops/` + `scripts/rag/`） | **0 errors** |
| 前端 `vue-tsc --noEmit` + `eslint .` | **0 errors** |
| 前端 `vitest run` | **15 files, 53 passed, 0 failed** |
| 前端 `vite build` | **Built cleanly in 33.58s** |
| 冻结评测集保护 | `backend/tests/fixtures` 原有冻结测试集 **0 修改** |
| Git 敏感信息与大文件权重扫描 | **0 密钥泄露，0 超限权重/数据库/日志入库** |

### 2. 剩余研究模拟页、已知限制与待人工验收边界
- **研究模拟页（明确区分于正式业务页）**：`/family/dialect`（样例模拟工作台）、`/admin/models`（训练演示页）、`/admin/experiments`（离线合成评测页）、`/family/sensors`（设备配置接库但实体硬件待接入）。
- **未启用外部托管服务**：动态数字人托管 RTC、亲属真实声音克隆、外部邮件/短信告警、默认关闭的云端 Qwen-Plus。
- **时间定向与跨库 RAG 局限**：独立 48 题评测中 Top-6 命中率 83.3%（普通话 90.0%），但严格 Top-1 抽取下时间定向中文细粒度原文仍较稀缺（1/5）；复杂多主题跨库回答在单段抽取下仍有提升空间。
- **待人工实机验收项**：实体麦克风普通话/粤语噪声真人语音、实体摄像头实景与手势、Windows 整机重启恢复、P10.4 独立临床双盲评审（见 [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) 与 [docs/MANUAL_HARDWARE_ACCEPTANCE.md](docs/MANUAL_HARDWARE_ACCEPTANCE.md)）。
