# P3.1.1 隔离恢复与部署验证

2026-11-26（北京时间）。虚构数据演练通过，真实业务库备份、恢复及切换待批准。旧 `qihu-p1` 的 API、MySQL、Redis 均保持停止。

## 已完成验证

| 项目 | 实际结果 |
| --- | --- |
| 源路径及配置 | Docker 卷 `qihu-p1_mysql_data` 位于 WSL `/var/lib/docker/volumes/qihu-p1_mysql_data/_data`，旧 MySQL 中挂为 `/var/lib/mysql`。Compose 配置为项目根 `compose.yaml`、`.env` 与 `backend/alembic.ini`。检查了文件位置，未读取密钥值。 |
| 加密备份条件 | WSL `/root` 归 root、权限 0700、可写，文件系统约有 1.01 TB 可用。原数据卷已分配约 200 MiB。`/root/qihu-backups` 为拟建目录。GnuPG 2.4.8 用 AES256 对虚构 SQL 备份做了加解密，解密后 SHA-256 与原 SQL 一致，加密文件为 0600。 |
| 环境隔离 | 使用独立 MySQL 8.4.13、Redis 和新构建 API 镜像 `qihu-p311iso-api:validation`（本机短 ID `322109509672`）。三容器仅加入内部网络 `p311iso-net`，均无发布端口；测试 API 内无法解析旧业务容器名。DB 连接只指向独立容器。模型配置为空，未向百炼发送数据。 |
| 备份与恢复 | 虚构旧库从 `20261123_01` 导出 23,573 字节逻辑 SQL，恢复后的旧 schema 为 19 张表，测试用户 1 行。 |
| 迁移 | 隔离恢复库成功升至 `20261125_02`，共 21 张表，测试用户仍为 1 行。`memory_shares.allow_model` 默认值为 0。 |
| 故障与回滚 | 在失败演练库中预建同名表触发 DDL 冲突。Alembic 版本仍是旧版，先前添加的候选字段已存在。重建仅限该虚构演练库，并从旧备份恢复，确认回到 19 张表、1 行用户、旧版本和无新增字段。这个案例表明切换时需要验证实际表结构，不能只读版本号。 |
| Anima Brain | 独立命名卷挂载 `/srv/.personal-memory`，服务用户 `appuser`（UID 999），目录 0700、SQLite 文件 0600。API 容器重启前后索引 SHA-256 相同，召回同一事实 ID。更正后旧内容不再命中，撤销和删除后无法召回，SQLite 投影随之移除。第二位老人及未获许可的家属无法读取第一位老人的记忆。 |
| 云模型关闭的功能 | 容器实测两端登录、无授权私聊 404、未核实不召回、确认后检索、个性化多轮追问、高风险分流、证据不足。即使本轮请求显式携带允许模型，普通闲聊明确返回 `model_unavailable`，证据型追问仍可用本地记忆。 |
| 专业 RAG | 在专业索引的独立副本上运行全部 39 项后端测试，含六库独立、联合检索和来源定位；这是独立测试进程结果。现有正式索引各库仍为 101 / 33 / 31 / 30 / 31 / 36，已有 519 项 SHA-256 无变化。 |
| 清理 | 核验后移除三个独立测试容器、匿名数据卷、Anima 命名卷和内部网络，移除 Linux 临时测试 SQL 密文及明文样例。Windows 临时专业 RAG 副本及虚构测试夹具的递归清理被自动执行策略拒绝，未强行执行。其目录为系统临时目录下的 `p311iso-rag-61420ea69978456c8144d592a1f5b67f`，其中没有真实业务数据库。验证镜像保留在本机。 |

## 待批准的真实备份命令

本段仅供审批，**未执行**。建议备份停机状态下的本地 MySQL 物理卷。这样可以先恢复到隔离容器，再从隔离实例做逻辑导出、SQL 精确行数核验和迁移演练。备份范围为整个 MySQL 数据卷，包含系统库、业务库、账户元数据以及卷内事务和日志文件。它不包含项目 `.env`、Redis、Anima 个人索引或 P2 资料。密文保存在本机 WSL，不上传。实际口令由有权人员经 GPG 交互输入并单独保管。WSL root 与能控制宿主的管理员应纳入可信边界。

- **源** `/var/lib/docker/volumes/qihu-p1_mysql_data/_data`
- **目标** `/root/qihu-backups/qihu-p1-mysql-<北京时间戳>.tar.gpg` 与同名 SHA-256
- **恢复目标** 独立 Docker 命名卷 `qihu-p311-approved-restore-<时间戳>`，仅接入新的内部网络，无发布端口，以现有 MySQL 8.4.13 镜像启动。禁止将该恢复卷作为生产实例的卷。
- **审批后在 WSL root 的交互 Bash 执行**。创建目标目录、核对停止和挂载条件、从源卷只读归档并流式加密，清单验证仅将明文送入本地管道。

```bash
set -euo pipefail
umask 077
export GPG_TTY="$(tty)"
src=/var/lib/docker/volumes/qihu-p1_mysql_data/_data
dest=/root/qihu-backups
test "$(docker volume inspect -f '{{.Mountpoint}}' qihu-p1_mysql_data)" = "$src"
test -z "$(docker ps -q --filter volume=qihu-p1_mysql_data)"
test "$(docker inspect -f '{{.State.Status}}' qihu-p1-mysql-1)" = exited
install -d -m 700 -o root -g root "$dest"
stamp="$(TZ=Asia/Shanghai date +%Y%m%dT%H%M%S)"
out="$dest/qihu-p1-mysql-$stamp.tar.gpg"
test ! -e "$out"
tmp="$(mktemp "$dest/.qihu-mysql.XXXXXX")"
trap 'rm -f -- "$tmp"' EXIT
tar --numeric-owner --acls --xattrs -C "$src" -cpf - . |
  gpg --yes --cipher-algo AES256 --symmetric --output "$tmp"
test -s "$tmp"
gpg --decrypt "$tmp" | tar -tf - >/dev/null
ln -- "$tmp" "$out"
(cd "$dest" && sha256sum -- "$(basename "$out")" > "$(basename "$out").sha256")
```

## 等待确认

1. 是否批准从上述停机卷复制到本机加密目标目录，以及该目录的保留期和访问人员。
2. 是否批准从密文恢复到上述独立卷。恢复后先做精确行数、约束、旧事实及迁移兼容性核对，用虚构测试账号做功能验证。
3. 正式替换旧容器、对原业务库进行迁移、开放真实个人记忆外发均属单独审批事项。本次备份审批不授予这些操作。
