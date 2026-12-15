# 栖护 P11.2 场景验收记录

2026-12-11。本轮在 Windows 隔离站使用虚构账号、合成图片和现有语音样本。基线为 `main` 的 `deb9e17`，开始时已有 6 个未提交文件。保留这些改动和现有 Git 历史，审查结果及本轮修复留在工作区。隔离站的 Vue、FastAPI、MySQL 和 Redis 已通过就绪检查。

## 代码改动

| 路径 | 内容 |
| --- | --- |
| `backend/app/agents/care_graph.py`、`backend/app/api/companion.py`、`backend/app/services/companion_routing.py` | 用当前会话的服务端上下文识别虚构角色更正。已更正的角色进入短期故事上下文，旧情节退出。缺少上文的代词续聊先问清角色。“反复提问”子题进入专业检索。 |
| `backend/app/services/companion_quality.py`、`backend/app/services/companion_fallback.py` | 保留脱离技术术语的陪伴回复，把共情豁免限定在完整且不声称私人事实的句式。拦截无依据的家庭信息及助手声称身处老人身旁的表述。 |
| `backend/app/services/care_explanation_drafts.py` | 已有工作区变更继续保留。当前 8 条草稿仍待审核，已审核表保留 4 条原句级说明。 |
| `frontend/src/views/companion/Companion.vue` | 今日简报仍朗读实际时间和日程，移除未经核验的地点与安全判断。 |
| `backend/tests/test_p1062_continuity.py`、`backend/tests/test_p311_provider.py`、`scripts/local-test/p75_browser_acceptance.py` | 覆盖角色更正、共情边界和混合问答，更新浏览器脚本以跟随现有相册入口。 |

## 实测与回归

| 场景 | 结果 |
| --- | --- |
| 图像与授权记忆 | 本地 SmolVLM 识别合成图中的红色物品。关联回忆撤销后只返回视觉观察。人物身份请求被拒绝，空白图降级。两次真实视觉请求的 HTTP 耗时为 10.45 和 11.58 秒，测试期间有回归并行运行。 |
| 浏览器跨端撤销 | Chrome 和 Edge 各通过 3 次家属分享撤销，界面清除耗时合计范围约 34–860 ms。照片故事的旧版本清除和断线重连复核通过。测试播放器收到停止朗读调用，实体扬声器待测。 |
| 浏览器固定音频 | Chrome 和 Edge 的普通话、粤语各通过一次固定音频回放链路。均在确认前发送 0 次，确认后发送 1 次，支持编辑转写、停止朗读和切回打字。Chrome 粤语在并行测试时曾超时，单独复测通过。两次粤语成功试验均有循环输入造成的首词重复，不能作为自然断句成绩。 |
| 麦克风权限 | Chrome 和 Edge 自动化拒绝权限后显示提示，仍可切回文字。实体设备拔插及恢复待人工验收。 |
| 专业问答 | 普通话测试音频经 Vosk 转写，未确认返回核对提示。确认后引用短句交流证据 `comm-0a4b46301f206121999b:7f23b1b7fc200f00`。“怎样说短句”和“长辈反复提问怎么办”从仅一项获得直接证据改善为两项均绑定证据。第二项英文证据的中文解释仍待审核。 |
| 偏好与今日安排 | 仅使用已确认偏好。待确认计划不进入回答，确认后可查询。对话读取路径为只读，紧急混合请求先走安全分流。未找到已确认记忆的亲属姓名请求如实提示依据不足。 |
| 本地 Qwen3 | 初始故事在追加复测中真实生成并交付。角色更正由服务端处理，随后可按更正结果查到新角色。继续写故事的模型输出被事实边界校验拦截，安全降级。当轮换话题也触发了降级。具备本地实测记录，自由续写稳定性仍未验收。 |
| 工程检查 | 后端含六库索引 180 项，前端 45 项，全部通过。Ruff、ESLint、TypeScript 和 API 生产构建通过。构建保留大包体提示。六份活动索引清单与隔离副本 SHA-256 一致，总计 262 段。 |

逐次输出保存在本机 `%LOCALAPPDATA%/Qihu/LocalTest/p112/`，包括 `live-final.json`、`story-sequence.json`、`browser-revocation.json`、`browser-voice-retry.json`、`browser-chrome-cantonese.json`、`permission.json` 及六库活动清单校验。本轮使用本地服务，费用为零。

## 人工验收入口

- [老人端陪伴](http://127.0.0.1:4324/elder/companion) · [家属端](http://127.0.0.1:4324/family/dashboard)
- 在 Chrome 和 Edge 用实体麦克风分别完成普通话与粤语各三轮。核对首份转写、手动改字、确认前零提交、确认后单次提交、扬声器首声与打断。粤语仍需单独测试虚构紧急求助及否定对照，只检查分流和求助入口，不实际拨号。详见 [P9.4 试读脚本与记录表](P9_4_REAL_CANTONESE_ACCEPTANCE_PREPARATION.md)。
- 粤语紧急语音、真实语音断句、实体扬声器、自由续写稳定性、专业草稿审校及独立盲评仍待验收。语音固定音频及开发题结果按各自范围记录。
