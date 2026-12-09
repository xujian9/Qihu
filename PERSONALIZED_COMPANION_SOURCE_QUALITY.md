# 个性化陪伴系统 V1.0 源码质量审查与整理

项目为《基于情景记忆与上下文增强的个性化陪伴系统 V1.0》。本次修改的是现有项目中的真实业务源码。以下行号以修改后的文件为准。原送审 Word 是先前版本的摘录，本次只给出最新源码范围及变更说明。

## 问题和修复

| 问题 | 源码位置 | 修复前后 |
| --- | --- | --- |
| 情景提取需要事件动词前有文字，且允许「一起」单独充当事件。 | [personal_memory.py](backend/app/services/personal_memory.py#L39) | 「我昨天去了公园」可成为待确认候选。「我昨天和家人聊天」仍需用户提供本规则能够识别的明确事件。 |
| 部分否定、明确拒绝、跨行内容和全角数字会漏过候选校验，未知角色直接索引词典。 | [personal_memory.py](backend/app/services/personal_memory.py#L61) | 明确拒绝或否定的案例不产生候选。拒绝跨行文本，使用 Unicode 数字规则检查数字，未声明的角色返回空。保留候选仍须老人本人确认。 |
| 情景查询通过全局替换删除「我」「呢」等文本，可能改变事件本身。 | [personal_memory.py](backend/app/services/personal_memory.py#L182) | 仅处理问题开头和末尾的语气成分，正文仍按已确认事实匹配。没有明确事件证据时返回空。 |
| 两条分支重复查询缺少索引时用户是否有权限。SQLite 文件缺失也被包装为人为抛出的异常。 | [personal_memory.py](backend/app/services/personal_memory.py#L157) | 合并共享权限查询。索引缺失、待同步和索引异常分别返回明确状态，SQLAlchemy 异常仍按原服务错误处理，索引读取失败不返回旧结果。 |
| 相同事实换分类后可重复确认。历史授权行若版本不一致，通过界面重新授权也可能一直失效。 | [memory.py 去重](backend/app/api/memory.py#L195)、[memory.py 授权](backend/app/api/memory.py#L357) | 同一老人已确认事实执行跨分类正文去重，标题冲突仍限同分类。旧授权继续失效，只有老人明确再次分享才会为现版本重新登记，并保留审计。 |
| 时间线过滤的是截断后的摘录，长条目末尾的敏感词可能被遗漏。 | [experience.py](backend/app/api/experience.py#L151) | 检查完整事实再制作摘录，读取与修订、撤销共用老人档案行锁。对历史敏感条目增加回归测试。 |
| 情景巩固把数据库失败和分组失败放在同一重试分支，回滚后可能对其他任务登记错误。 | [episodes.py](backend/app/services/episodes.py#L59) | 分组异常在持有原任务锁时记录退避。数据库错误交给工作循环按数据库异常处理，待执行记录仍保留。提交前确定返回状态。 |
| 老人端分页提前改页码，读取失败时旧数据仍显示；写入成功后的列表读取失败也混在同一状态。 | [ElderMemory.vue 分页](frontend/src/views/companion/ElderMemory.vue#L36)、[ElderMemory.vue 写入](frontend/src/views/companion/ElderMemory.vue#L64) | 分离读取和保存状态。请求成功后再换页，删除末页后回到最近的有效页。保存成功和刷新失败各自提示。 |
| 模型分享复选框会先显示浏览器的临时状态，提交失败后容易误认为授权已生效。 | [ElderMemory.vue](frontend/src/views/companion/ElderMemory.vue#L83) | 控件以服务端授权为准，提交后读取最新状态。若保存成功但无法刷新，则关闭对话框并说明重新读取。 |
| 家属切换档案时，旧请求的结束逻辑可能清掉新请求状态，且私密或未保存输入可能成为后续上下文。 | [FamilyMemoryChat.vue](frontend/src/views/memory/FamilyMemoryChat.vue#L31) | 取消旧请求并清空当前显示，结束时核对请求实例。后续追问排除拒绝处理、未提取及候选回合。 |
| 双端时间线忽略旧结果但没有取消旧请求，切换档案时加载状态可能残留。 | [MemoryEpisodes.vue](frontend/src/components/common/MemoryEpisodes.vue#L15)、[experience.ts](frontend/src/api/experience.ts#L54) | 重新请求及销毁组件时取消旧请求，只有当前请求可以更新列表和状态。 |
| 部分注释没有交代权限与锁顺序。应用路由导入不符合 Ruff 导入分组。 | [anima_index.py](backend/app/services/anima_index.py#L13)、[main.py](backend/app/main.py#L19) | 注释准确说明数据库、索引和授权关系。为索引适配器添加返回类型，按 Ruff 分组导入。 |

## 软著源码对应范围

| 软件功能 | 实际实现 |
| --- | --- |
| 候选提取、本人确认、来源 | `backend/app/services/personal_memory.py` 的提取与来源序列化，`backend/app/api/memory.py` 的候选和确认接口，`backend/app/api/companion.py` 的候选回合。 |
| 业务持久化、情景组织 | `backend/app/models/entities.py` 中的记忆、分享和投影模型，`backend/app/services/episodes.py`，`backend/app/api/experience.py` 中的时间线和情景分组接口，以及相关迁移。 |
| 检索、修订、撤销、分享 | `backend/app/services/anima_index.py` 是本项目适配层。继续纳入 `personal_memory.py` 中的索引同步、权限过滤，`api/memory.py` 中的修订、撤销、删除及分享。 |
| 上下文增强与陪伴策略 | `backend/app/api/companion.py` 的个人记忆调用和交付复权，`backend/app/services/companion_context.py` 的会话隔离，`companion_routing.py`、`companion_preferences.py` 与 `grounded_reply.py` 中和个人陪伴有关的实现。 |
| 老人端与家属端 | `frontend/src/api/personalMemory.ts`、`views/companion/ElderMemory.vue`、`ElderCompanionChat.vue` 的个人记忆交互，`views/memory/Memory.vue`、`FamilyMemoryChat.vue`、`components/common/MemoryEpisodes.vue` 与 `CompanionSettings.vue`。 |

按以上功能选取具体实现。在同一文件中，P2 专业知识导入、其他照护界面、语音或视频实验可从本项摘录范围中省略。测试数据、生成物、第三方依赖包代码和其他软著项目的整包源码均不作为这一项的业务实现。仓库快照缺少 Git 元数据，变更追溯使用本报告、文件位置和回归记录。

## 第三方依赖与许可证

版本和许可证来自当前已安装 Python 包的 `METADATA` 与前端包的 `package.json`。下列为本项代码直接使用的主要组件。

| 组件 | 版本 | 许可证 |
| --- | --- | --- |
| companion-engine | 0.6.0，锁定提交 `1acd8d1b537ed32a9d6181759188edc6e905e305` | MIT，保留上游 `LICENSE` 和 `THIRD_PARTY_NOTICES.md) |
| FastAPI、Pydantic、LangGraph | 0.165.0、2.14.4、1.2.24 | MIT |
| SQLAlchemy、Alembic、PyMySQL、redis-py | 2.0.58、1.20.1、1.2.4、7.4.1 | MIT |
| cryptography | 50.0.2 | Apache-2.0 或 BSD-3-Clause |
| Vue、Vue Router、Pinia、Axios、Element Plus | 3.5.46、4.6.5、3.0.4、1.21.1、2.14.8 | MIT |
| lucide-vue-next | 0.468.0 | ISC |

第三方引擎与框架的许可证和版权归属按相应上游文件保留。SQLite FTS5 由运行环境提供，Redis 服务端与 MySQL 服务端属于部署组件，不能用 Python 客户端的许可证代替服务端发行版本的许可证。现有来源记录见 [P7 第三方声明](P7_THIRD_PARTY_NOTICES.md)。

## 回归结果

| 检查 | 实际结果 |
| --- | --- |
| Python `compileall` 与 Ruff | 通过，涵盖后端应用、测试，以及迁移文件的语法检查。 |
| 后端全量自动化 | 105 项通过，使用隔离环境及本地六库索引副本。 |
| 记忆确认与撤销、权限隔离、索引同步恢复 | 通过。覆盖本人确认、家属按条授权、修订后旧授权失效、正在执行的回复失去权限、磁盘写入失败和索引丢失后的重建。 |
| 情景巩固与时间线 | 通过。覆盖失败退避、重新执行、幂等、修订及撤销后的失效、完整正文敏感过滤。 |
| 前端 Vitest、TypeScript、ESLint、API 模式生产构建 | Vitest 27 项通过，类型检查、Lint 和构建通过。 |
| Edge 浏览器故障注入 | 登录隔离站后向第二页注入 503，界面保留原页码和列表，并能通过「重新加载」恢复。列表样本为虚构数据。 |

## 尚待完善

- 提取、时间线分组及冲突检查仍基于保守规则，无法覆盖任意口语、同义事实和复杂事件关系。
- 历史敏感条目在列表里会被略过，分页总数仍是过滤摘录之前的已授权条目数量。后续若清理旧数据或调整查询分页，需单独核对该行为。
- 本次回归验证的是隔离环境及虚构数据。既有 Word 未重新从本轮源码导出。
