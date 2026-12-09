# P3.1 Anima Brain 文字长期记忆集成

## 实现和验证环境

2026-11-25，已复核七份 P3.0 报告和上游源码。后端依赖锁定 `companion-engine 0.6.0` 的 Git 提交 `1acd8d1b537ed32a9d6181759188edc6e905e305`，并固定按提交下载的源码 ZIP 的 SHA-256。Windows Python 3.13 已安装该提交并验证 FTS5。该模块为上游 Alpha 版本，使用 MIT 许可，分发需保留版权及许可说明。 [上游源码](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/engine.py) · [上游许可](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/LICENSE)。

MySQL 保存候选、确认态、来源、事实版本、家属分享和索引待同步标记。Anima SQLite 每人一个，以随机 vault ID 作为文件名与 owner，固定角色关闭自动写入和关系模拟。投影只写经业务确认、可用于陪伴的事实。适配器调用上游 `Engine`、`create_character`、`remember`、`search`。业务事实 UUID 作为 Anima 记忆 key，召回结果逐条回 MySQL 复核权限。编辑、撤销和删除后用仍有效的业务事实重建该老人投影，同时清理旧 SQLite、WAL、SHM、journal。此方式避免保留上游单条修订历史、摘要或旧版本。P3.1 使用 FTS5 的中文词法检索。

## 文字链路

- 用户主动勾选“请帮我记下这句话”后，后端本地规则从明确的中文描述提取候选，保存该轮原话、时间及候选来源。猜测、角色扮演、常见敏感字段、含糊内容和无匹配输入被跳过。需要老人本人逐条确认。
- 一般问答在单轮同意并配置模型后可以调用 OpenAI-compatible Provider。个人事实问答先经 Anima 召回和 MySQL 权限复核，未开通模型时直接显示已核实原文。本人另行同意后可将本轮所需证据交给配置模型选取 ID，系统校验白名单并只渲染已核实内容。家属仅在本地查其获分享的事实。生成模式带明确状态，未配置时返回提示。
- P2 医学问答保留原有证据摘录和来源，沿用高风险分流。专业入口不使用个人索引和候选。P2 源码、片段、向量和历史评测没有迁移或重建。

## 文件与配置

| 路径 | 内容 |
| --- | --- |
| `backend/app/services/anima_index.py`、`personal_memory.py` | 实际 SDK 投影与检索，候选提取、授权范围、同步和重试。 |
| `backend/app/api/memory.py`、`companion.py`、`services/companion_text.py` | 私密会话、确认及分享、文字回合与可替换模型。 |
| `backend/app/api/elders.py`、`api/photos.py`、`services/workspace.py` | 本人绑定约束、删除清理、相册与工作区的同一权限边界。 |
| `backend/app/repositories/ownership.py`、`core/db.py`、`models/entities.py`、`schemas/contracts.py`、`agents/contracts.py` | 授权锁定顺序、MySQL READ COMMITTED、数据和接口契约。 |
| `backend/migrations/versions/20261125_01_personal_memory.py` | 迁移来源和版本列、逐条分享、投影同步记录。旧事实无初始家属授权。 |
| `backend/app/main.py`、`core/config.py`、`backend/requirements.txt`、Dockerfile、Compose、环境模板与忽略项 | 注入 SDK 与模型，轮询重试，独立卷及配置。 |

从项目根目录使用既有 Compose `docker compose up -d --build api`，API 启动时执行 Alembic。非容器运行先按 `backend/requirements.txt` 安装，在 `backend` 下执行 `python -m alembic upgrade head` 和 `python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000`，在 `frontend` 下执行 `npm run dev:api`。生产库先备份，首次切换前核对部署账号、模型数据处理条件和记忆卷只供 API 服务访问。本人可在“认知辅助”中执行“刷新记忆查找”，为已存在的确认事实建立投影。

项目专用模型参数为 `COMPANION_LLM_BASE_URL`、`COMPANION_LLM_MODEL`、`COMPANION_LLM_API_KEY`。本轮用替代 Provider 验证契约、授权和迟到结果处理；未调用实际模型。普通文本客户端暂存在当前页面，模型按本轮内容调用，历史消息不会自动发送。可继续沿用 `PersonalMemory` 业务工具契约和新增的 `CompanionTextProvider`。
