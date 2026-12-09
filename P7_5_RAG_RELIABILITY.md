# P7.5 RAG 性能与可靠性

Windows 本机，Intel Core Ultra 5 225H，32 GiB RAM，隔离 FastAPI、MySQL、Redis、Chroma，本地向量模型。冷态为五个新 API 进程各自通过健康检查后的首个对话请求，进程启动和登录耗时独立于此表。热态为一次预热后实际调用的 30 次请求。P95 使用最近秩。

| 指标 | 冷态 n=5 P50 / P95 | 热态 n=30 P50 / P95 |
| --- | ---: | ---: |
| 对话 HTTP 端到端 | 4,306.37 / 5,361.64 ms | 165.80 / 232.99 ms |
| LangGraph 编排总耗时，含工具 | 4,249.54 / 5,290.13 ms | 97.30 / 145.65 ms |
| RAG 检索工具 | 4,234.39 / 5,261.00 ms | 90.21 / 134.36 ms |
| 真实文本生成 | 样本 0 | 样本 0 |

35 次请求全部获得 HTTP 200 和引用证据。云文字模型保持关闭，当前结果覆盖检索、证据和已有回复构建。单条专业证据保留原始文档及定位。用老人、家属两种独立登录并发发送日常安全与沟通混合问题，四次均获得 HTTP 200 和两个来源，热态端到端 P50 125.49 ms，P95 139.11 ms。证据不足请求返回 `insufficient`。

固定故障回归覆盖检索 503、Redis 故障恢复、检索中撤销分享及同会话冲突处理。撤销竞态中保留有效专业引用，移除已撤销的私人证据。故障注入使用隔离测试替身，测试真实 FastAPI 和 LangGraph 的处理逻辑。

六库正式发布计数为 101、33、31、30、31、36，共 262。30 个发布清单和向量文件与项目原件逐个 SHA-256 一致。六个 Chroma SQLite 的内容和索引逻辑表查询结果也一致，排除了运行期维护表、全文检索内部文件和数据库锁状态。

逐次原始数据位于 `%LOCALAPPDATA%/Qihu/LocalTest/p75` 的 `rag-performance.json`、`rag-reliability.json`、`rag-file-hashes.json` 和 `rag-sqlite-integrity.json`。运行入口为 [冷暖态脚本](scripts/local-test/p74_rag_performance.py) 和 [并发测试脚本](scripts/local-test/p75_companion_experiment.py)。
