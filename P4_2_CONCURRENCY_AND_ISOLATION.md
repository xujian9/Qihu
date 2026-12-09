# P4.2 并发、隔离与资源测试

2026-11-26

FastAPI 与测试客户端运行在同一 Linux 测试容器内，经真正的 Uvicorn HTTP 端口访问。后端连接独立 MySQL 8.4.13（READ COMMITTED，Alembic `20261125_02`）和 Redis 7.4.12。运行 Python 3.13.18、LangGraph 1.2.24。Docker 内部网络禁止外部模型连接，回归检索只使用本地 P2 副本。

API 配额 2 CPU、3 GiB。MySQL 配额 1 CPU、850 MiB、32 最大连接、96 MiB InnoDB 缓冲区。Redis 配额 0.5 CPU、96 MiB，数据上限 48 MiB。平台为本机 WSL Docker。压测样本是暖索引，两名虚构老人及有限请求量。

## HTTP 性能

各组每轮约 75% 的请求需要专业检索。单老人组部分请求为连续追问，实际比例低于跨老人组。各组的 P50/P95 使用最近秩百分位。隔离 Redis 中各组的测试限流计数独立，线上限流逻辑按原配置验证。

| 场景 | 并发 | 请求数 | P50 | P95 | HTTP 错误 | 降级 | 外人记忆 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 跨老人 | 1 | 20 | 608.10 ms | 739.40 ms | 0 | 0 | 0 |
| 跨老人 | 4 | 20 | 1085.14 ms | 2110.17 ms | 0 | 0 | 0 |
| 跨老人 | 8 | 32 | 1937.22 ms | 3826.07 ms | 0 | 0 | 0 |
| 同一老人 | 4 | 20 | 1236.09 ms | 1768.22 ms | 0 | 0 | 0 |

总计 **92 个请求，HTTP 错误 0，降级 0，错误记忆 0**。跨老人并发 4 的 P95 超过预设的 1500 ms。首次运行同组 P95 为 1685.13 ms，两次均超过阈值。样本规模和配额只代表本机单进程。代码检查显示文字回合从授权阶段持有老人记录的锁，照护查询在锁内运行。请求等待与本地向量检索均可能贡献延迟，本轮未将其拆成独立的锁等待和 CPU 耗时。 [MySQL 行锁说明](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking-reads.html)

## 故障和恢复

| 场景 | 实测结果 |
| --- | --- |
| 专业检索超时 | 注入 40 ms 阈值，工具 40.45 ms 返回超时，整轮 246.26 ms，`partial`，只返回个人证据 |
| 个人索引异常 | 注入 503，整轮 515.25 ms，`partial`，只返回专业证据 |
| Redis 会话失效 | 删除测试会话键后返回 401。重新登录后查新会话返回 200 并取得正确老人记录 |
| 触发 Redis 限流 | 单独验证第 36 次配额对应的请求返回 429 |
| HTTP 请求取消 | 客户端 80 ms 读取超时并关闭连接，已启动的同步检索仍完成。当前取消无法释放正在执行的工具 |
| LangGraph 中断和恢复 | 注入图执行异常返回 500，证据为空。移除故障后重新发起完整一轮，579.32 ms，返回 200 及专业证据 |

此版本关闭 checkpoint，中断后可以重做当轮。没有从某个节点继续执行的持久恢复。 [LangGraph 状态持久化](https://docs.langchain.com/oss/python/langgraph/persistence)

## 复测方法

在本机 Docker 内部网络启动仅含测试数据的 `qihu-p42-mysql` 和 `qihu-p42-redis`。服务名、库名 `qihu_p42` 和 Redis 地址由评测脚本校验。API 测试镜像安装项目依赖，以只读方式挂载 `backend` 到 `/src`，并以写入方式挂载隔离目录到 `/lab`。将 P2 副本放在 `/lab/rag`。启动脚本前设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`QIHU_RAG_DIR=/lab/rag`、`P42_OUTPUT=/lab/p42_result.json`，关闭模型和外部追踪。在 `/src` 运行 `PYTHONPATH=/src python tests/p42_evaluation.py`。脚本只对已验证的隔离库执行 Alembic，并写入虚构记录。

[评测脚本](backend/tests/p42_evaluation.py) · [每个并发请求的记录](backend/tests/results/p42_evaluation_results.json)
