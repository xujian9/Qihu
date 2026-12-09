# P1 API 接口文档

接口前缀 `/api/v1`。本机 OpenAPI 在 [Swagger UI](http://127.0.0.1:8000/docs) 与 [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)。旧的 `docs/p0-api.yaml` 是 P0 UI 草案。P1 保留真实的只读 `/workspace` 聚合层，写操作通过各资源接口提交。

| 路径 | 方法 | 说明 |
| --- | --- | --- |
| `/health/live`、`/health/ready` | GET | 进程可用性，迁移表与 Redis 就绪检查。 |
| `/auth/register`、`/auth/login` | POST | 家属和老人注册，按账号与密码登录。注册不开放管理员身份。 |
| `/auth/logout`、`/auth/me` | POST、GET | 撤销 Redis 会话、查询当前账号与首个可访问老人 ID。 |
| `/elders` | GET、POST | 分页列出可访问档案，家属创建档案并成为所有者。 |
| `/elders/{elder_id}` | GET、PATCH、DELETE | 查阅、编辑和由所有者删除档案。 |
| `/elders/{elder_id}/profile`、`/preferences`（同档案下） | PUT、PATCH | 档案与联系人原子保存，偏好更新。 |
| `/elders/{elder_id}/family` | GET、POST | 查阅和添加联系人。 |
| `/elders/{elder_id}/family/{relation_id}` | PATCH、DELETE | 编辑联系人、撤销关联访问。 |
| `/elders/{elder_id}/family/{relation_id}/invite` | POST | 所有者为尚未绑定的联系人生成 24 小时单次邀请码。 |
| `/family/invitations/redeem` | POST | 已登录受邀账号用 token 建立关联。 |
| `/elders/{elder_id}/reminders` | GET、POST | 按提醒类别、启用、日期筛选，创建提醒。 |
| `/elders/{elder_id}/reminders/{reminder_id}` | GET、PATCH、DELETE | 查看、编辑、移除提醒。 |
| `/elders/{elder_id}/reminders/{reminder_id}/completion` | PUT | `{"done": true}`，按当日幂等确认或撤销。 |
| `/elders/{elder_id}/care-events` | GET、POST | 按严重度筛选。家属提交观察、活动或安全事件。关注、优先事件同时创建预警。 |
| `/elders/{elder_id}/alerts`、`/alerts/{alert_id}/acknowledge`（同档案下） | GET、POST | 按状态查找和提交人工确认。 |
| `/elders/{elder_id}/conversations` | GET、POST | 列出和建立会话。 |
| `/elders/{elder_id}/conversations/{conversation_id}` | DELETE | 删除会话及消息。 |
| `/elders/{elder_id}/conversations/{conversation_id}/messages` | GET、POST | 分页查看或保存人工文本。 |
| `/elders/{elder_id}/memory-candidates` | GET、POST | 查询状态、登记待核实条目，支持关联同档案内已有消息。 |
| `/elders/{elder_id}/memory-candidates/{candidate_id}`、`/{candidate_id}/confirm`（同资源下） | PATCH、DELETE、POST | 更正、删除或确认候选。 |
| `/elders/{elder_id}/memory-facts` | GET | 按类别和状态查询事实，老人只读已核验事实。 |
| `/elders/{elder_id}/memory-facts/{fact_id}`、`/{fact_id}/revoke`（同资源下） | PATCH、DELETE、POST | 更正、删除或撤销事实。 |
| `/elders/{elder_id}/photos` | GET、POST | 查询相册及上传。照片上传使用 multipart 的 `metadata` JSON 字符串和 `image` 文件字段。 |
| `/elders/{elder_id}/photos/homepage` | PUT | 指定已确认照片或 `{"id":null}` 取消展示。 |
| `/elders/{elder_id}/photos/{photo_id}` | GET、PATCH、DELETE | 查看、编辑、删除照片及关联。 |
| `/elders/{elder_id}/photos/{photo_id}/content` | GET、PUT | 鉴权读取和替换照片，替换使用与上传相同的 multipart 字段。 |
| `/elders/{elder_id}/voice-consents` | GET、POST | 查询状态与登记待授权申请。 |
| `/elders/{elder_id}/voice-consents/{consent_id}`、`/{consent_id}/revoke`（同资源下） | DELETE、POST | 删除和撤销授权记录。 |
| `/elders/{elder_id}/devices`、`/devices/{device_id}`（同档案下） | GET、POST、PATCH | 设备档案管理。 |
| `/workspace?elder_id=…` | GET | 当前绑定老人或指定授权档案的 Vue 兼容投影。 |

## 请求与响应

- 登录成功设置 `qihu_session` HttpOnly Cookie。前端经同源 `/api/v1` 代理；开发 Cookie 可在 HTTP 使用，HTTPS 部署设置 `COOKIE_SECURE=true`。
- 列表使用 `page` 和 `size`，上限 100，返回 `items`、`total`、`page`、`size`。相册是最多 20 张的单一集合。
- 错误响应结构为 `{"error":{"code":"not_found","message":"…","request_id":"…"}}`。验证错误可带字段路径，避免回显患者信息、图片或密码。越界档案或子资源返回 404，已知档案内禁止的操作返回 403。
- 图片支持 JPEG、PNG、WebP，原始上传限 8 MiB，检查 MIME、像素与解码结果。输出为重新编码的 JPEG，不使用客户端文件名。
- 语音、RAG、长期记忆、模型与 Agent 的未来接口见 `backend/app/agents/contracts.py`。P1 的专业 RAG 样例来自原 P0 前端，`data/rag` 与运行接口无连接。
