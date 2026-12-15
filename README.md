# 栖护（Qihu）

**面向认知障碍老人的本地优先多模态感知与多智能体协同照护系统**

[![Vue 3](https://img.shields.io/badge/Frontend-Vue%203%20%2B%20TypeScript-42b883)](#技术栈与目录结构)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20LangGraph-009688)](#系统架构)
[![Local AI](https://img.shields.io/badge/Local%20AI-Qwen3--4B%20%2B%20SmolVLM%20%2B%20Breeze--TTS-c76b39)](#本地多模态与模型体系)
[![RAG](https://img.shields.io/badge/RAG-6%20Corpora%20%C2%B7%20537%20Chunks-2563eb)](#六库专业-rag-与个人长期记忆隔离)

> **栖护（Qihu）** 是一款专为认知障碍（阿尔茨海默病 / 失智症）老人及其家庭照护者设计的居家智能照护软件系统。系统坚持 **本地优先（Local-First）、隐私可控（Consent-First）、安全前置（Safety-First）** 三大工程原则：老人可通过文字、普通话/粤语语音、家庭老照片与实时时钟获得温和、不评判的日常陪伴与认知康复训练；家属可在老人显式授权的范围内协作管理照护计划、提醒与脱敏安全告警。
>
> *声明：本系统用于居家日常陪伴、非药物照护科普与家庭协作，不提供临床诊断、处方建议或替代 120/999 紧急救援。*

---

## 核心痛点与七大认知障碍专项能力闭环

围绕认知障碍老人居家照护中最常见、最消耗家属精力的七类高频场景，栖护构建了端到端可运行的业务闭环：

| 照护场景 | 栖护的真实业务实现 |
| --- | --- |
| **1. 重复提问** | 结合六库专业沟通指引给出温和安抚与注意力转移策略；时间定向与日常陪伴对重复询问保持耐心，不触发机械式重复拒答。 |
| **2. 时间定向（现实导向）** | 老人端首页内置模拟/数字双时钟、时段提示（凌晨/上午/中午/下午/傍晚/夜间）与「接下来」单步行动卡；对话中内置**服务器实时时钟定向引擎**，支持普通话/粤语随时询问星期、日期、时间，零幻觉。 |
| **3. 家庭回忆陪伴** | 家属端维护家庭相册（标注人物、时间与故事）并推送至老人端首页；配合**按户物理隔离的独立 SQLite 长期记忆索引库与版本化授权机制**，仅使用**经老人本人确认**的真实偏好与往事，绝不编造家庭经历，普通故事创作也不会误路由至私人记忆。 |
| **4. 情绪困惑与沟通** | 覆盖幻觉、妄想、怀疑被偷、「我要回家」等困惑场景的非药物安抚指引，严格禁止模型对老人进行自动疾病诊断；支持老人端一键纠偏当前情绪状态。 |
| **5. 拒绝照护应对** | 老人端对每日提醒支持「稍后提醒 / 跳过 / 这次没做成」自主反馈并可撤回分享；家属端可检索洗澡、穿衣、进食等拒绝照护的权威非药物应对步骤。 |
| **6. 生活提醒与家属协作** | 家属端支持周期照护计划、安静时段、提醒模板、联系人与邀请码绑定、异常事件记录与告警确认闭环；老人端完成状态实时同步。 |
| **7. 紧急安全分流** | **独立确定性安全规则永远优先于大模型**：覆盖普通话与粤语（如「胸痛喘不上气」「心口翳悶抖唔到氣」「叫白車」「跌倒撞头」等），无论模型是否在线均直出 `needs_clinician` 急救指引，并在家属端生成**脱敏安全告警**（严禁泄露老人原始完整聊天内容）。 |

---

## 系统架构

```mermaid
flowchart TD
    subgraph UI["双端 Web 界面（Vue 3 + TypeScript + Three.js + MediaPipe）"]
        Elder["老人端：陪伴对话 / 语音朗读 / 时钟定向 / 家庭相册 / 相机问答 / 3D 手指操"]
        Family["家属端：照护总览 / 照护计划 / 提醒 / 脱敏告警 / 相册 / 记忆审核 / 专业知识库"]
    end

    subgraph API["FastAPI 后端与安全编排（Python 3.12+）"]
        Auth["会话 Cookie / CSRF / 跨户权限隔离 / 审计日志"]
        Safety["独立安全规则预检（普通话 + 粤语，模型故障时仍 100% 生效）"]
        Graph["LangGraph 多智能体编排（安全 / 专业 RAG / 授权记忆 / 时间定向 / 陪伴）"]
        Verify["交付前证据核验、引用绑定与 P11 跨轮会话追踪"]
    end

    subgraph Data["知识库与隐私隔离存储"]
        RAG["六库专业 RAG（ChromaDB · 537 权威片段 · E5-small）"]
        Anima["每户独立 SQLite 长期记忆索引（按老人分库隔离 · 版本核验 · 撤销失效）"]
        DB["MySQL 8.0（业务持久化）+ Redis 7（会话与权限即时失效）"]
    end

    subgraph LocalAI["本机多模态推理引擎（Windows Intel Arc Vulkan + CPU）"]
        LLM["Qwen3-4B Q4_K_M（Vulkan + Supervisor 守护 + 有界并发队列）"]
        Shadow["Qwen3-4B LoRA 影子意图路由（仅观测，不接管安全）"]
        Speech["Vosk 普通话 + SenseVoice 粤语 ASR / Breeze-TTS 2 流式亲情音色 + Windows SAPI 回退"]
        Vision["SmolVLM-256M 本地视觉问答（低质降级，不臆测身份与诊断）"]
    end

    Elder & Family --> Auth --> Safety
    Safety -->|高风险紧急| Family
    Safety -->|正常请求| Graph
    Graph --> RAG & Anima & DB
    Graph --> LLM & Shadow & Speech & Vision
    RAG & Anima & LLM --> Verify --> Elder & Family
```

---

## 核心技术亮点

### 1. 六库专业 RAG 与个人长期记忆隔离
- **六大权威专业知识库（537 片段，跨库 0 重复）**：涵盖 `medical_knowledge`（医学知识 127 段）、`caregiving_guides`（日常照护 118 段）、`communication`（沟通技巧 93 段）、`safety_guides`（居家安全 69 段）、`nutrition_sleep`（营养睡眠 68 段）、`caregiver_support`（照护者支持 62 段）。
- **来源与许可严格准入**：全部源自 WHO、NIA/NIH（公有领域）、NHS（OGL v3.0）、US VA（公有领域）及香港特别行政区政府卫生署长者健康服务，记录完整 `source_url`、`publisher`、`license` 与 `sha256`；杜绝未经核实的网帖或 AI 生成综述。
- **独立 SQLite 长期记忆索引与时间线（P6.1）**：按老人 `UUID` 分库构建独立 SQLite 记忆索引（支持原子临时目录重建），覆盖 10 类生活与个人记忆（家庭成员、生活习惯、个人偏好、兴趣爱好、家庭故事、生活事件、个人事实、跟进事项、纠错记录等），支持开放式偏好追问的真实多轮召回（如确认粤剧偏好后询问「最近不知道听什么」自动召回）、老人端个人记忆时间线（含类别/来源/状态/纠错/撤销/逐条分享），并在每次召回前经 MySQL 复核版本号（`revision`）与共享授权，与公共 RAG 物理及逻辑双隔离。

### 2. 本地多模态与模型稳定性体系
- **本地大语言模型（Qwen3-4B Vulkan）**：通过 `llama-server` 在 Intel Arc 130T Vulkan 本地推理，配套 `chat4b_supervisor.py` 进程守护（实测强杀工作进程后 **7.77 秒**自动拉起恢复，且宕机期间安全规则照常工作）与 `LocalTurnQueue` 有界并发队列（防止多端并发雪崩）。
- **流式语音与音画同步**：
  - 语音识别支持普通话 `Vosk` 与粤语 `SenseVoice INT8`（带人工确认门禁）；
  - 语音合成支持接入本地 **Breeze-TTS 2（Vulkan）** 进行亲情参考音色克隆与低延迟 PCM 分块流式推送，前端实现**首块音频开播瞬间同步显示回复文字**，并在离线时自动回退 Windows SAPI 语音。
- **本地视觉多轮对话、照片记忆融合与 3D 认知康复训练（P6.2）**：
  - `SmolVLM-256M` + `Qwen3-4B` 支持老人端「图片与音色」窗口内上传/显式确认拍照、基于隔离 `image_id` 的连续多轮图片追问、TTS 朗读回答，以及将老人讲述的照片故事整理为**待确认记忆候选**（老人本人确认后方可跨会话召回，撤销即刻失效，原图不落盘/不自动入记忆）；
  - 老人端集成基于 `Three.js` + `MediaPipe Hands` 的 **3D 交互式手指康复训练（`/elder/finger-exercise`）**，支持手势识别、节拍引导与康复雷达图反馈。

### 3. 数据可靠性与工程门禁
- 内置 [backup_restore.py](scripts/ops/backup_restore.py)：支持 MySQL `mysqldump` 逻辑备份与独立 SQLite 个人记忆库在线备份（WAL 安全）、全文件 SHA-256 清单核验，以及独立临时库隔离恢复与逐表行数一致性校验（绝不覆盖正式库）。
- 自动化验证：后端 `pytest` **284 passed**（0 failed）、Ruff **0 errors**；前端 `vue-tsc` / `eslint` **0 errors**、`vitest` **53 passed**、`vite build` 生产构建通过；六库 48 题独立认知障碍专项评测 Top-6 命中 **83.3%**（普通话 **90.0%**，安全与证据不足边界 **100%**）。

---

## 双端功能模块总览

| 端别 | 主要路由 | 核心能力 |
| --- | --- | --- |
| **老人端** | `/elder/chat` | 大字适老化首页、双时钟时间定向、首页家庭回忆照片、今日照护安排与个人记忆管理 |
| **老人端** | `/elder/companion` | 本地 4B 自然语言陪伴、音画同步语音朗读、普通话/粤语语音输入、情绪纠偏、专业问答引用 |
| **老人端** | `/elder/media` | 显式授权摄像头拍照与本地 SmolVLM 图像问答、授权音色试听 |
| **老人端** | `/elder/finger-exercise` | 3D 交互式手指操认知康复训练（手势追踪 + 语音节拍引导 + 训练总结） |
| **家属端** | `/family/dashboard` | 照护总览、今日提醒进度、近期告警与快捷入口 |
| **家属端** | `/family/care-plans` · `/family/reminders` | 周期照护计划、安静时段、提醒创建与完成同步 |
| **家属端** | `/family/alerts` | 脱敏紧急安全告警处置与人工照护事件记录 |
| **家属端** | `/family/album` · `/family/memories` | 家庭回忆相册管理、记忆候选提交与已授权记忆检索 |
| **家属端** | `/family/elders/:id` · `/family/voice-consents` | 老人档案与联系人管理、邀请码绑定、音色授权与撤销 |
| **共享 / 管理** | `/knowledge` · `/admin/users` · `/admin/logs` · `/settings/privacy` | 六库专业知识库原文检索与来源审计、账号启停管理、操作审计日志、隐私保留与导出 |

> **页面边界说明**：`/family/dialect`（方言样例模拟台）、`/admin/models`（训练演示页）、`/admin/experiments`（合成评测页）及 `/family/sensors`（设备配置接库但实体传感器硬件待接入）属于研究/实验辅助页，与上述正式业务闭环明确区分。

---

## 快速开始

### 环境要求
- Windows 10/11、Python 3.12+（后端虚拟环境）、Node.js 20+、MySQL 8.0 & Redis 7（Docker Compose / WSL）

### 1. 安装依赖
```powershell
# 后端依赖
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r backend/requirements-rag.txt -r backend/requirements-dev.txt

# 前端依赖
npm --prefix frontend ci
```

### 2. 启动方式
- **Windows 本地全栈一键启动（推荐）**：直接双击根目录 [启动栖护网站.bat](启动栖护网站.bat)，或运行：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts/local-test/launcher.ps1 -Action start
  ```
  启动完成后访问：老人端 `http://127.0.0.1:4324/elder/companion` · 家属端 `http://127.0.0.1:4324/family/dashboard`。停止服务请执行 `启动栖护网站.bat --stop`。
- **常规 Docker Compose 模式**：参考 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 配置 `.env` 后运行 `docker compose up -d --build --wait` 与 `npm --prefix frontend run dev:api`。
- **可选 Breeze-TTS 2 克隆音色**：在本机启动 `breeze-server.exe`（默认监听 `127.0.0.1:8080`）后，栖护自动切换为流式克隆音色；未启动时自动回退 Windows 系统语音。

### 3. 数据备份与隔离恢复
```powershell
# 备份 MySQL 与独立 SQLite 个人记忆库，并生成 SHA-256 清单
backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py backup-mysql --port 13324 --user root --password <PWD> --database qihu_local_test --out D:\Backups\qihu

# 在独立临时库执行隔离恢复与行数一致性校验（不覆盖正式库）
backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py restore-mysql --backup-dir D:\Backups\qihu --port 13324 --user root --password <PWD> --target-database qihu_restore_verify --drop-after-verify
```

---

## 技术栈与目录结构

| 目录 / 文件 | 说明 |
| --- | --- |
| `frontend/` | Vue 3、TypeScript、Vite、Element Plus、Three.js、MediaPipe（双端业务界面 + 3D 手指操） |
| `backend/` | FastAPI、SQLAlchemy、Alembic、LangGraph 多智能体、六库 RAG、独立 SQLite 长期记忆索引、安全与多模态服务 |
| `data/rag/` | 六库专业语料来源清单与索引约定（授权语料与发布索引独立于 Git 准备） |
| `scripts/local-test/` | Windows 本地隔离站启动器、Qwen3-4B 进程守护、视觉/语音桥接与联调脚本 |
| `scripts/ops/` | MySQL / SQLite 与个人记忆库备份、SHA-256 校验及隔离恢复工具 |
| `scripts/rag/` | 认知障碍专项 RAG 扩充与 48 题独立评测工具 |
| `training/` | Qwen3-4B LoRA 影子路由实验代码与契约（权重与冻结数据独立管理） |
| `docs/` | 核心架构、部署、安全、测试与人工实机验收文档 |

---

## 核心文档与已知边界

| 文档 | 内容 |
| --- | --- |
| [系统架构](docs/ARCHITECTURE.md) | 对话全链路、组件边界与模型分工 |
| [部署与备份恢复](docs/DEPLOYMENT.md) | 常规 Compose、Windows 隔离站、模型准备及 MySQL 隔离恢复 |
| [功能与验收状态](docs/FEATURE_STATUS.md) | 各阶段能力状态与真实边界 |
| [测试指南](docs/TESTING.md) | 前后端自动化测试、代码规范与实机复验命令 |
| [隐私与安全边界](docs/SECURITY.md) | 数据隔离、授权撤销与仓库发布安全要求 |
| [实体硬件与整机重启人工验收清单](docs/MANUAL_HARDWARE_ACCEPTANCE.md) | 真人麦克风/噪声、粤语母语者、实体摄像头及整机重启验收步骤 |
| [第三方许可声明](P7_THIRD_PARTY_NOTICES.md) | 开源依赖、权威资料来源与素材授权记录 |

> **诚实边界**：托管实时动态数字人视频流与云端亲属声音克隆尚未启用；实体麦克风真人/噪声、实体摄像头实景与 Windows 整机重启恢复需按 [人工验收清单](docs/MANUAL_HARDWARE_ACCEPTANCE.md) 实机签收。仓库不包含任何模型权重（`.gguf`/`.onnx`/`.task`）、个人隐私数据、数据库文件或运行日志。
