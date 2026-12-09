# P4.1 Agent 路由与双端交互测试

2026-11-26 · Python 3.13.12 · LangGraph 1.2.24

运行后端全量测试，启用六库及 P2.7 回归开关。结果为 **43 项通过，37.46 秒**。首次使用 Windows 的默认 pytest 临时目录时，既有目录触发 WinError 5。指定新的 `--basetemp` 后完成复跑。检索测试使用 P2 索引副本，记忆测试使用虚构账号及独立 Anima Brain SQLite。故障注入和模型替身用例与真实索引路径单独核对。

## 实际 API 路由样例

各列耗时是本次暖索引环境中的单次节点耗时。认证、HTTP 传输与浏览器渲染时间另计。普通请求和联合请求均验证未执行外部模型。

| 用例 | 实际执行和工具耗时 | 结果 |
| --- | --- | --- |
| 普通文字交流 | 安全预检 0.04 ms → 陪伴本地回执 0.06 ms → 安全复核 | `model_unavailable`，明确提示当前未使用文字模型 |
| 查询已分享喜好 | 安全预检 → 记忆 Agent `anima_recall` 51.03 ms → 陪伴 → 安全复核 | `ok`，1 条已确认的个人证据 |
| 反复提问的照护咨询 | 安全预检 → 照护 Agent `p2_retrieval` 108.79 ms → 陪伴 → 安全复核 | `ok`，2 条专业证据 |
| 个人喜好与照护方式联合问答 | 安全预检 → 记忆检索 39.06 ms → 专业检索 138.82 ms → 陪伴 → 安全复核 | `ok`，1 条个人及 2 条专业证据。两个检索工具各执行一次 |
| 需要立即求助的文字请求 | 安全预检 0.03 ms 后结束 | `needs_clinician`，不进入其他 Agent 或模型 |
| 找不到可用专业证据 | 安全预检 → 照护检索 139.83 ms → 陪伴 → 安全复核 | `insufficient`，证据为空 |

混合问答后的短追问实际重新调用两个工具，返回两种来源。已撤销记忆的后续请求无个人证据。故障测试将 P2 等待上限设置为 20 ms 来触发超时，联合回复为 `partial`，仅保留个人证据。独立注入 Anima 索引 503 时，返回 `insufficient`，无记忆证据。用模型替身注入危险回答时，后置安全节点拦截。

同一来源通过 P2 文档接口核对。证据 `comm-deb2b2f322925c11aa15:e6f38c5a6cc78571` 指向 `p23_official/HK-DRAMA.pdf` 原件物理第 3 页，对应来源网址与文档详情一致。 [香港卫生署长者健康服务原文](https://www.elderly.gov.hk/tc_chi/education_and_media_resources/files/Communication%20with%20Elderly%20Persons%20with%20Dementia_TC.pdf)

## 前端和浏览器

| 项目 | 结果 |
| --- | --- |
| TypeScript、ESLint、API 模式生产构建 | 通过 |
| Vitest | 3 个文件，17 项通过 |
| Chrome 家属端 1440 px | 登录、打开文字问答、提交专业问题，展示「专业照护 · 陪伴回答」、模型未调用及可追溯来源链接。本次点击至显示约 3965 ms |
| Chrome 家属端 390 px | 调整至手机视口后，页面无横向溢出 |
| Chrome 老人端 390 px | 登录、打开打字入口、提交普通文字，显示模型未使用提示，隐藏 Agent 步骤。本次点击至显示约 137 ms |
| Chrome 页面异常 | 冒烟流程无未捕获页面错误 |
| 隔离服务健康检查 | `status=ok`、`database=sqlite`、`redis=ok`。Redis 状态来自 fakeredis |
