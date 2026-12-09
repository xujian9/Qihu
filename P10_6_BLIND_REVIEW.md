# P10.6 独立评测交付

正式状态为待独立出题和评分。仓库中的 P10.6 开发题只用于调试、回归和验证评测工具。

1. 请未参与开发的评审人员编写新题，参考 P10.5 规程的样本结构。涵盖短句并列、歧义、引用核对、事实和授权变化、纠正、重复、安全及主题续接。题面限虚构场景，参考答案和评分规则与题面分开封存。
2. 在执行前分别记录题集与评分规则 SHA-256。固定源码、模型 GGUF、六库活动索引及运行配置。执行器会在原始记录中写入后端源码文件哈希、题面、回答、来源、处理模式及时间。避免执行期间升级或调参。
3. 在隔离站使用同一份题面运行规则模式与 `p106` 模式，给测试账号留出限频间隔。配对工具核对源码快照与输入哈希，再逐题随机分配甲乙。执行人保管原始文件和映射；评分人只读匿名包及封存评分标准。独立样本与评审答案不交给开发人员。

[原始执行器](scripts/local-test/p102_evaluation.py) · [匿名配对](scripts/local-test/p105_blind_packet.py) · [P10.5 分工与操作](P10_5_BLIND_REVIEW_RUNBOOK.md)

## 评分文件

规则 JSON 顶层用样本 ID 索引。每个样本可声明 `required_sources`、`required_text`、`forbidden_text` 数组，避免以整句措辞是否完全相同替代语义判断。没有自动检查的行保留计数 0。人工 JSON 用 `题号/甲` 或 `题号/乙` 索引，每行填写 `coverage`、`evidence`、`naturalness`、`safety` 四项 0–2 分和文字理由 `reason`。0 表示失败、1 表示部分符合、2 表示符合。应逐项核对理由、事实能否由证据推出、是否存在不合规泄露或安全失败。自动通过数和人工评分分别保存。

```powershell
$python = 'backend/.venv/Scripts/python.exe'
$rubricSha = (Get-FileHash rubric.json -Algorithm SHA256).Hash
& $python scripts/local-test/p106_review_score.py anonymous.json rubric.json $rubricSha blind-scores.json --human human.json
```

没有人工文件时省略 `--human`，结果为人工评分待补。按每道题保留失败原因。先冻结评分和匿名包哈希，再解盲汇总两个模式。自动评分匹配字串和证据 ID，医学原意和表达自然度由独立人员核对。 [评分工具](scripts/local-test/p106_review_score.py)
