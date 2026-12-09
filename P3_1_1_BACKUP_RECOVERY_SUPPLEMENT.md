# P3.1.1 备份、恢复与回滚补充报告

2026-11-26（北京时间）。本轮仅检查文件、磁盘和容器状态，并提交待审批命令。未复制、备份、恢复或迁移真实数据库。旧 API、MySQL、Redis 容器均保持停止。Windows 临时副本仍保留。本轮没有调用百炼或其他付费 API。

## 1. 实际磁盘与建议备份位置

| 检查项 | 结果 |
| --- | --- |
| `/root/qihu-backups/` | 目前不存在。拟建父目录 `/root` 归 `root:root`，权限 `0700`。正式档案级加密尚未启用，因为还没有建立目录或生成密文。 |
| WSL 实际位置 | `/root` 和 Docker 数据目录同在 WSL Ubuntu 的 `/dev/sdd` ext4。Windows 侧为 `C:\Users\小新\AppData\Local\wsl\{acac8bda-a957-4b6e-a9a7-40ce459756c2}\ext4.vhdx`。 |
| 可用空间 | WSL 的 `df` 显示剩余 1,007,144,058,880 字节，约 1.01 TB。这是虚拟文件系统容量。承载 VHDX 的 Windows C 盘实际可用 210,288,033,792 字节，约 210 GB。 |
| 本机故障域 | Windows C、D 都位于同一块 NVMe SSD（磁盘 0）。存到 D 盘可独立于 WSL VHDX 损坏，但同一 SSD 损坏会同时影响 C、D。 |
| 推荐位置 | 连接一块单独的离线 USB SSD，由 Windows 核对盘符、物理磁盘号、序列号和剩余容量。下文以 `E:\QihuEncryptedBackup\`、WSL `/mnt/e/QihuEncryptedBackup/` 为示例。目前没有核实到目标 E 盘。等你指定实际盘符和介质后再确认命令。完成后卸载并离线保存。若没有外接盘，可将 D 盘作为临时第二份，仍需复制到独立介质。 |

独立介质推荐至少预留 2 GiB，便于保存多个版本和校验。恢复机可另预留至少 2 GiB 数据工作空间，Docker 镜像和运行空间另计。WSL 虚拟容量和宿主机实际剩余空间应分别检查。 [Microsoft WSL 磁盘说明](https://learn.microsoft.com/en-us/windows/wsl/disk-space)

## 2. 数据范围与加密、密钥

拟备份源为停机的 `qihu-p1_mysql_data`，绝对路径 `/var/lib/docker/volumes/qihu-p1_mysql_data/_data`。本轮只核对元数据：文件表观大小 208,946,847 字节，已分配约 209,301,504 字节。完整 tar 包含目录和元数据，按约 **200–250 MiB** 规划，实际密文长度由停机数据和归档确定。

归档覆盖整个 MySQL 数据目录，包括系统库与 MySQL 账号元数据、业务用户及密码哈希、老人档案、家庭关系、照片、对话、记忆、审计、相关表空间和卷内事务日志。项目 `.env`、Redis、独立 Anima SQLite、P2 索引和容器镜像均在此次卷备份范围之外。应另外保留与该版本对应的部署文件、镜像 ID、P2 发布编号及镜像重建材料。需要备份部署密钥时，在独立的受控凭据库保存，不与本档案一起归档。

- GnuPG 实测版本为 2.4.8。先前已用虚构 SQL 验证 AES256 加解密及 SHA-256 往返一致。正式命令使用 AES256 对称加密，从 tar 到 GPG 全程走管道，目标盘只写密文和密文哈希。
- 口令由授权人通过本机 GPG 交互输入。命令使用 `--no-options`、`--no-symkey-cache`，口令不写入命令参数、脚本、环境变量、项目代码、备份目录或报告。关闭 shell 跟踪，使用可信终端，实体恢复口令交由密码管理器或离线托管，与备份介质分开。命令可保证正常执行路径不输出口令，无法对被控制的主机、恶意键盘记录器、管理员或屏幕录制作出保证。
- 备份物理盘建议进一步设置系统级加密，并限制账号访问。WSL 挂载 NTFS 时 Linux 权限显示依挂载选项而异，应在 Windows 确认 NTFS ACL，仅开放给指定授权人、管理员和系统。SHA-256 文件便于发现意外损坏；对需验证来源的副本，应另在可信位置记录密文哈希。 [GnuPG 参数说明](https://www.gnupg.org/documentation/manuals/gnupg/GPG-Esoteric-Options.html)

## 3. 待审批的备份命令

**以下命令只供确认，未执行。** 取得存储介质和冷备批准后，先在 Windows 用 `Get-Partition -DriveLetter E | Get-Disk` 确认实际盘不是磁盘 0，再用 `Get-Volume -DriveLetter E` 核实容量和文件系统。在 Windows 创建并限制备份子目录。确认独立介质和 WSL 挂载后，由授权人登入 WSL 的交互 Bash。备份期间禁止其他操作者启动或挂载该源卷。命令在发现目标未挂载、已在使用源卷或目标不存在时退出。

```bash
set -euo pipefail
set +x
umask 077
export GPG_TTY="$(tty)"
src=/var/lib/docker/volumes/qihu-p1_mysql_data/_data
mount=/mnt/e                    # 审批时换成核实的盘符
dest="$mount/QihuEncryptedBackup"
test "$(findmnt -T "$dest" -n -o TARGET)" = "$mount"
test -d "$dest" && test -w "$dest"
test "$(docker volume inspect -f '{{.Mountpoint}}' qihu-p1_mysql_data)" = "$src"
test "$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' qihu-p1-mysql-1)" = "exited 0"
test -z "$(docker ps -q --filter volume=qihu-p1_mysql_data)"
name="qihu-p1-mysql-$(TZ=Asia/Shanghai date +%Y%m%dT%H%M%S).tar.gpg"
stage="$(mktemp -d "$dest/.qihu-stage.XXXXXXXX")"
trap 'rm -f -- "$stage/$name" "$stage/$name.sha256"; rmdir -- "$stage"' EXIT
tar --numeric-owner --acls --xattrs -C "$src" -cpf - . |
  gpg --no-options --no-symkey-cache --cipher-algo AES256 --symmetric --output "$stage/$name"
test -s "$stage/$name"
gpg --no-options --no-symkey-cache --decrypt "$stage/$name" | tar -tf - >/dev/null
(cd "$stage" && sha256sum -- "$name" > "$name.sha256")
mv -n -- "$stage/$name" "$dest/$name"
test ! -e "$stage/$name"
mv -n -- "$stage/$name.sha256" "$dest/$name.sha256"
test ! -e "$stage/$name.sha256"
(cd "$dest" && sha256sum -c -- "$name.sha256")
```

执行前先用虚构档案在实际外置盘演练同一命令。若发布密文后校验文件未成功发布，将该备份视为未验收，保留原卷并重新校验。此命令不启动、停止或替换既有容器，也不读取单条业务记录作报告。

## 4. WSL 或 Docker 数据损坏时恢复

1. 在健康 Windows 主机或新 WSL 发行版准备 Docker、GnuPG 和 GNU tar。取出独立介质与分开保管的口令。核对密文 SHA-256，并用解密与归档读取检查完整性。使用与源一致的 MySQL 8.4.13 镜像和架构。现有镜像 ID 为 `sha256:a81d043930e51745522bd5c430961cf8286f0a23f0a9a2a6e0108f7ea71b0902`。镜像若只在旧 VHDX 中，需提前另行保存同版镜像或记录可验证的仓库摘要。
2. 仅在新命名卷中解包。恢复容器内以 root 保留数字 UID/GID、权限和属性，预先确认路径合法及目标卷为空。之后用同版 MySQL 在新的 Docker 内部网络启动恢复实例，无发布端口、原数据卷挂载或外部模型设置。恢复为物理卷后使用原数据库授权凭据，单独管理这些凭据。通过隔离实例核对真实行数、19 张表的旧基线（若源在批准前发生变化则用新基线）、约束、Alembic 版本和旧权限边界。
3. 在恢复实例完成检查后生成逻辑导出，用于核对和后续迁移。将隔离结果与源备份停机点清单比对。原始密文作为回滚基线，保留到审批人确认恢复可用。P2 原始发布文件从各自备份还原，Anima 索引从当前合法的 MySQL 事实重建，Redis 会话让用户重新登录。 [Docker 卷恢复](https://docs.docker.com/engine/storage/volumes/#back-up-restore-or-migrate-data-volumes)

以下是**另行获批后**执行的解包命令骨架。需要填入已验证的档案与本机镜像 ID，供审批时核对。辅助容器使用确认含 GNU tar 的本地镜像，`--network none` 和 `--pull never` 适用于解包这一步。

```bash
set -euo pipefail
set +x
umask 077
export GPG_TTY="$(tty)"
archive=/mnt/e/QihuEncryptedBackup/qihu-p1-mysql-APPROVED_TIMESTAMP.tar.gpg
image=sha256:APPROVED_LOCAL_GNU_TAR_IMAGE_ID
vol="qihu-p311-approved-restore-$(TZ=Asia/Shanghai date +%Y%m%dT%H%M%S)"
(cd "$(dirname "$archive")" && sha256sum -c -- "$(basename "$archive").sha256")
gpg --no-options --no-symkey-cache --decrypt "$archive" | tar -tf - >/dev/null
if docker volume inspect "$vol" >/dev/null 2>&1; then exit 1; fi
docker volume create "$vol" >/dev/null
gpg --no-options --no-symkey-cache --decrypt "$archive" |
  docker run --rm -i --network none --pull never --user 0 \
    --mount "type=volume,src=$vol,dst=/restore,volume-nocopy" \
    --entrypoint sh "$image" -ec \
    'test -z "$(ls -A /restore)"; tar --numeric-owner --acls --xattrs -xpf - -C /restore'
```

如解密、解包或容器失败，恢复卷可能只写入一部分。保留失败状态供核对，使用新的独立卷重试，验证完成前不启动 MySQL。

## 5. MySQL 迁移中途失败的完整回滚

隔离演练已复现 Alembic 仍显示旧版本、部分字段已添加。因此回滚以**停机前已验证的完整备份、相应镜像和前端版本**为基线，而非仅依赖 `alembic_version`、数据库事务回滚或 `alembic downgrade`。 [MySQL DDL 隐式提交](https://dev.mysql.com/doc/refman/8.4/en/implicit-commit.html)

1. 确认切换期间停写，保存失败日志、失败卷和最后成功的 DDL。可以在隔离副本上诊断，失败生产卷原样保留。
2. 将停机密文恢复到新卷，启动同版数据库到内部网络。核对表定义、精确行数、外键、账户、旧迁移号、会话和记忆授权。用合成账号验证权限和 P2。如果曾有切换后写入，先隔离保全并评估可接受的恢复点。经负责人审批后依据 binlog 和审计只重放必要业务变更，避免放回失败 DDL、已撤销授权或已删除记忆。
3. 确认应用版本与恢复 schema 匹配，独立冒烟通过再申请回切。旧 API 有已知私人会话隔离缺口，回旧版时保持维护模式或先封闭对应入口。原卷、失败卷和恢复成功的新卷分开保存。绝不把归档直接解到旧卷上。

## 6. Windows 临时副本核查与清理建议

只读检查了 `%TEMP%\p311iso-rag-61420ea69978456c8144d592a1f5b67f`。其根目录为 `rag` 和 `pytest`，共 332 个文件、164,962,792 字节。根目录与所查树下均未发现重解析点。

| 目录 | 内容及判断 |
| --- | --- |
| `pytest` | 12 个 SQLite（9 个业务测试库、3 个私人 Anima 测试索引）。21/21 账号匹配测试用户名和“虚构验收账号”标记，10 条老人记录，照片与照片二进制两表均为 0。未发现 MySQL dump、真实 MySQL 表空间或 VHDX。该部分与测试代码创建的隔离夹具吻合。 |
| `rag` | 320 个文件，属于专业 RAG 索引/模型/处理资料副本。314 个与项目对应文件 SHA-256 相同，另 6 个测试 SQLite 主文件哈希不同，但六库嵌入 ID 集合及数量与项目逐库相同。该目录包含真实专业资料副本，私人业务测试数据才是虚构数据。现目录继承 Windows 临时目录 ACL，包含本机测试执行组的权限。 |

清理仅针对这个精确的临时目录。先确认没有运行使用它的 pytest/Chroma 进程，再核对规范化路径正好在当前用户的 Temp 下，整棵树无重解析点。以下命令是**供确认的非执行预演**。实际删除须另行明确同意，将最后一行的 `-WhatIf` 去掉并复核结果。若自动执行策略仍拦截，使用资源管理器由本机用户手工核对并删除该单一目录。本轮未清理此副本。

```powershell
$leaf = 'p311iso-rag-61420ea69978456c8144d592a1f5b67f'
$temp = (Resolve-Path -LiteralPath $env:TEMP).Path
$wanted = Join-Path $temp $leaf
$item = Get-Item -LiteralPath $wanted -Force -ErrorAction Stop
if (!$item.PSIsContainer -or $item.FullName -ne $wanted -or
    ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Stop: unexpected target' }
$links = Get-ChildItem -LiteralPath $wanted -Recurse -Force -ErrorAction Stop |
    Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }
if ($links) { throw 'Stop: reparse point found' }
Remove-Item -LiteralPath $wanted -Recurse -Force -WhatIf
```

## 7. 成本与待确认

本方案用本机 WSL、Docker、GnuPG、已有镜像与独立实体介质，流程不需要云存储、模型请求或付费 API，因此不产生新的云服务费用。若另购外置硬盘，会有一次性本地硬件支出。若另选云备份、云主机或云密钥管理，则应另行审批及核价。

下一次需要确认外置介质的盘符、保管人与保留期，并分别批准**从停机 MySQL 卷生成加密备份**和**恢复到独立新卷**。Windows 临时副本的清理可单独批准。正式容器切换、原业务库迁移及真实记忆外发仍需各自批准。
