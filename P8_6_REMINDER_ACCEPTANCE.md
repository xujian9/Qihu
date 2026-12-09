# P8.6 照护提醒工程与验收

2026-12-07。隔离站已升级，MySQL 和 Redis 健康检查通过。[老人今日安排](http://127.0.0.1:4324/elder/chat?view=today) · [家属照护计划](http://127.0.0.1:4324/family/care-plans)

## 架构与范围

- FastAPI 后台任务约每 8 秒扫描到期安排，以 MySQL 记录待投递状态、尝试和结果。按计划、日期、首次或稍后时间去重。同一老人的操作和任务领取共用行锁。Redis 服务故障会影响登录和业务访问，后台扫描和浏览器投递确认直接使用数据库，恢复后无需重建队列。现场重启保留数据库状态。明确的 429 和 5xx 最多尝试三次。网络超时或已经领取的任务异常中断会记为结果未明，保留站内提醒，避免盲目重发。
- 老人本人单独授权浏览器系统通知，同一老人最多一个设备接收，换机时旧订阅版本失效。系统通知只包含通用提示，推送内容仅有随机通知编号和订阅版本。Service Worker 请求显示授权时重新核验计划状态、免打扰、期限、现时关系和订阅版本。取消、完成、跳过和撤权会阻止过期授权继续被使用。已进入系统通知中心的提示可能受浏览器和操作系统控制，无法承诺跨设备撤回。
- 家属可查看其有权访问的计划、首次投递结果和计划授权变更。个人执行进度经本人主动分享后才由历史接口公开。定时提醒只覆盖 P8 照护计划，包含日常饮水、用餐和休息等，不包含药物、治疗及外部短信或电话。一次性任务过了当日不再投递，站内记录可按业务规则继续查看。
- 浏览器 Web Push 需要通知许可、防火墙允许连接推送服务，以及系统允许后台运行。站内今日安排持续可用，多设备通过服务端状态和前台轮询同步。服务供应方收到消息与浏览器实际显示独立记录。 [MDN Push API](https://developer.mozilla.org/en-US/docs/Web/API/Push_API) · [Edge 推送](https://learn.microsoft.com/en-us/microsoft-edge/progressive-web-apps/how-to/push) · [RFC 8292](https://www.rfc-editor.org/rfc/rfc8292.html)

## 实测与自动化

| 验收项 | 级别及实测 |
| --- | --- |
| Chrome、Edge 测试进程均关闭后的后台调度 | 真实通过。创建已到期虚构计划后 1.18 秒观察到数据库站内状态。重新打开后两个独立配置均显示该计划。 |
| Edge 关闭站点标签页的系统通知 | 真实通过。持续配置的浏览器保留空白标签。创建已到期计划后 10.874 秒，真实推送经 Service Worker 显示并回执。 |
| Chrome 关闭站点标签页的系统通知 | 真实订阅成功，实测 21.232 秒后记录为送达未明。未收到显示回执，站内降级可用。 |
| 整个浏览器进程退出后的系统通知 | 未取得送达回执。全关浏览器实测覆盖数据库调度与重开恢复。 |
| 多设备同步 | Chrome 完成计划，Edge 在 30.04 秒观察到完成，家属历史未显示此条未分享记录。 |
| 并发幂等、改用另一设备、旧回执无效、免打扰、稍后、过期、明确失败重试、撤权暂停 | 真实业务代码与数据库的自动化测试通过。外部推送供应方的状态码使用测试替身。 |
| 隔离 MySQL 迁移与索引 | 迁移头 `20261206_02` 已应用，通知唯一键 `plan_id/day/slot`、状态调度索引和计划调度索引已查验。 |
| P2 六库 | 六个发布清单与隔离副本的哈希一致，计数 101、36、33、31、31、30，共 262 段。 |
| 全量回归 | 后端 145 项、前端 37 项通过。Ruff、ESLint、TypeScript 和生产构建通过。构建仍提示已有 RTC 大资源包。 |

系统通知使用浏览器的标准免费推送通道。VAPID 私钥保存在隔离运行目录，正式设置默认未配置。企业策略和系统通知中心可见性仍需按目标设备复测。

## 改动文件

- 服务端 [后台调度](backend/app/services/care_notifications.py)、[推送传输](backend/app/services/web_push.py)、[订阅和回执 API](backend/app/api/care_notifications.py)、[数据模型](backend/app/models/care_notifications.py)、[迁移](backend/migrations/versions/20261206_02_care_notifications.py)、[计划索引](backend/app/models/care_planning.py)、[既有计划 API](backend/app/api/care_planning.py)、[计划授权](backend/app/services/care_planning.py)、[关系撤销](backend/app/api/elders.py)、[后台进程](backend/app/main.py)、[配置](backend/app/core/config.py)、[依赖](backend/requirements.txt)。
- 前端 [今日安排](frontend/src/components/common/ElderCareToday.vue)、[家属工作台](frontend/src/views/elders/CarePlans.vue)、[提醒 API](frontend/src/api/carePlanning.ts)、[站内更新](frontend/src/composables/careToday.ts)、[系统通知授权](frontend/src/composables/carePush.ts)、[Service Worker](frontend/public/elder/care-reminder-sw.js)。
- 部署与回归 [启动配置](scripts/local-test/serve.py)、[Alembic 模型注册](backend/migrations/env.py)、[后端回归](backend/tests/test_p86_notifications.py)、[两端浏览器](scripts/local-test/p86_browser_acceptance.py)、[关闭标签页推送](scripts/local-test/p86_push_acceptance.py)。本机实测 JSON 位于 `%LOCALAPPDATA%/Qihu/LocalTest/p86/`。

粤语实测与实体设备待验收项目见 [P9 实体设备验收](P9_REAL_MIC_ACCEPTANCE.md)。
