# P4.3 并发性能与请求剖析

2026-11-27

## 环境与口径

Windows 本机 Intel Core Ultra 5 225H，14 核、14 逻辑处理器。WSL Docker 内部网络，Python 3.13.18、LangGraph 1.2.24、MySQL 8.4.13、Redis 7.4.12。API 2 CPU、3 GiB，MySQL 1 CPU、850 MiB，Redis 0.5 CPU、96 MiB。与 P4.2 使用同一隔离网络及资源配额，回合数据由测试脚本生成，RAG 使用隔离副本。

性能主对照复用 P4.2 的暖索引工作负载。每个配置完成 92 个 HTTP 请求。P50、P95 使用最近秩法。P4.3 优化前剖析包含已合入的证据规则和输出绑定，尚未缩短事务、接入取消或修改检索性能。并发工作负载的查询内容一致。P4.2 历史原成绩另列。

| 场景 | 样本 | 本轮优化前 P50 / P95 | 本轮优化后 P50 / P95 | 独立复跑 P50 / P95 |
| --- | ---: | ---: | ---: | ---: |
| 跨老人，1 并发 | 20 | 771.51 / 852.02 ms | 526.06 / 609.17 ms | 564.47 / 605.31 ms |
| 跨老人，4 并发 | 20 | 1143.13 / 2567.86 ms | **352.50 / 601.02 ms** | **426.16 / 748.51 ms** |
| 跨老人，8 并发 | 32 | 2045.63 / 5011.63 ms | 609.15 / 1081.04 ms | 576.33 / 1005.09 ms |
| 同一老人，4 并发 | 20 | 2023.26 / 2565.43 ms | **531.98 / 931.65 ms** | **577.39 / 1025.32 ms** |

三轮负载的 HTTP 错误、工具繁忙降级和串用计数均为 0。P4.2 历史跨老人 4 并发 P50/P95 分别为 1085.14/2110.17 ms。本轮主对照的 4 并发 P95 从 2567.86 ms 降至 601.02 ms，降幅约 76.6%。P4.3 中间版本仅改事务与请求内复用，P95 为 1508.80 ms。最终版本停用 ONNX 空闲自旋，并复用发布时已校验的片段计数，两次测量均低于 1500 ms。

## 混合请求分段

取包含实际 RAG 与 Anima 检索的混合请求，每版本 67 个。表内为每个请求内相同阶段调用合计的中位数。SQL 与权限阶段、工具与总时间存在包含关系。

| 阶段 | 优化前 | 优化后 |
| --- | ---: | ---: |
| 服务端完整 ASGI 请求 | 1810.34 ms | 563.31 ms |
| 老人关系与权限检查 | 959.81 ms | 105.67 ms |
| 会话归属检查 | 2.13 ms | 4.11 ms |
| Agent 意图路由 | 0.03 ms | 0.03 ms |
| 专业 RAG | 585.06 ms | 219.87 ms |
| Anima Brain 读取 | 206.80 ms | 123.27 ms |
| 证据合并与展示选择 | 0.02 ms | 0.02 ms |
| Redis 普通命令 | 1.45 ms | 3.48 ms |
| Redis 限流流水线 | 0.79 ms | 0.83 ms |
| MySQL 查询 | 963.17 ms | 112.19 ms |
| 其中持锁查询 | 954.58 ms | 95.19 ms |
| JSON 响应编码 | 0.12 ms | 0.07 ms |

新增权限复核和加密主题的 Redis 调用增加少量耗时。缩短老人档案锁持有时间贡献最明显。请求内向量复用减少重复推理，关闭 ONNX 空闲自旋降低受配额 CPU 的争用。单次首个专业查询冷启动约 8.40 秒，未纳入暖索引负载 P95。

复测使用 P4.2 的隔离容器启动方式。脚本换成 `PYTHONPATH=/src python tests/p43_profile.py`，独立集运行额外设置 `P43_FIXTURE=p43_independent.json`。输出包含逐题、逐请求与逐阶段记录。

[剖析脚本](backend/tests/p43_profile.py) · [优化前请求](backend/tests/results/p43_before.json) · [优化前剖析](backend/tests/results/p43_before_profile.json) · [优化后请求](backend/tests/results/p43_optimized.json) · [优化后剖析](backend/tests/results/p43_optimized_profile.json) · [独立复跑](backend/tests/results/p43_independent.json) · [独立复跑剖析](backend/tests/results/p43_independent_profile.json) · [ONNX Runtime 线程设置](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)
