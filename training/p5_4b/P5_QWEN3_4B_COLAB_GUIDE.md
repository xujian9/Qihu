# 栖护 Qwen3-4B Colab T4 操作与评估指南

## 1. 只读预检

上传 `P5_QWEN3_4B_COLAB_T4_QLORA.ipynb`，在“运行时 → 更改运行时类型”选择免费 T4。没有免费 T4 时也可用 CPU 执行默认的 `inspect`。按顺序执行前三节。43 条训练种子、18 条验证题和运行代码内置，独立测试题由保管人另行提供。默认开关只读，不加载基座或执行参数更新。免费 GPU 型号和时长随供给变化。 [Colab 官方 FAQ](https://research.google.com/colaboratory/faq.html)

预检通过后，若另行决定运行 GPU 冒烟，可用 `INSTALL_PINNED_DEPS=True` 安装指定版本，然后重启运行时、关掉安装开关并重跑。保留 Colab 的 CUDA PyTorch。启动探针会检查 T4 和版本，并执行一层 NF4 的 FP16 前向与输入梯度检查。首次确需基座时才开启 `ALLOW_OFFICIAL_DOWNLOAD`，后续关闭以复用缓存。基座从公开官方固定修订读取，运行前重新校验三片 safetensors 的大小与 SHA-256。 [Qwen3-4B 固定修订](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c) · [bitsandbytes 兼容性](https://huggingface.co/docs/transformers/quantization/bitsandbytes)

选择 `ACTION="baseline"`，在验证集生成 B 的预测。再选 `ACTION="smoke"`，运行 32 条、微批 1、梯度累积 8、最多 4 个优化器步的隔离检查。每两步保存，日志检查非有限值与优化器跳步，最终核验 LoRA 参数变化并在新加载的基座上重载适配器。默认开发数据用于工程检查。即便冒烟通过，也要保留它的人工审核状态和适用范围。

## 2. 审核版数据与正式训练

在独立目录准备 `train.json` 和 `validation.json`，沿用样本字段，填入实际审校结论。粤语由能核对该表达的人确认文字与语义，再填写 `human_confirmed_text`。审核中发现的争议先修订或隔离，保存版本与依据。确认语义模板分组贯穿所有改写、同一前情和同一场景，分组名不能代替内容复核。不要提供真实身份、私人对话、已保存的记忆正文或原始音频。

评审负责人签核后在本机生成新目录的清单。`--review-record` 应指向你能追溯的实际人工审核记录编号。工具只验证结构、分组、状态和哈希。没有审核时可省略该参数，生成的清单保持 `human_review_pending`。

```powershell
python -B training/p5_4b/prepare.py <独立审核版数据目录> --review-record <审核记录编号>
```

仅上传新目录的 `train.json`、`validation.json` 和 `data_manifest.json`，将 `INPUT_DIR` 指向该目录。选择同一 `RUNS` 先完成审核版自己的 `baseline`、`smoke`。获得正式训练确认后才选择 `train` 并打开 `APPROVE_TRAINING`。以 3 epoch 为上限，按 5 个优化器步进行验证与保存，按验证损失选择最佳适配器，连续两次未改善时早停。验证的生成预测和结构化指标另存。可在隔离环境查看训练损失与验证损失差异，以及各标签表现，再冻结最终参数。改变训练配置或数据需另建实验版本。 [Transformers Trainer](https://huggingface.co/docs/transformers/v4.57.6/en/main_classes/trainer)

## 3. 恢复与导出

Colab 临时目录会随运行时回收。需要跨会话恢复时，可手动挂载自己的私有 Drive 并指定新运行目录。下载授权、已签核数据上传和 Drive 挂载均由你在 Colab 主动控制。若从结果 ZIP 恢复，先核对你保留的整包哈希及内部清单，在私有隔离目录还原原有目录结构。

断线后重新选择相同的依赖、数据、基座和输出路径。检查 `run-spec.json`、最新 `checkpoint-*/complete.json`，以及适配器、优化器、调度器、FP16 缩放器、随机数状态和训练器步号。确保其他运行时已经退出；异常退出遗留 `active.lock` 时，先保留副本并核实没有活动运行，再清除该锁。正式训练将 `TRUSTED_RESUME=True` 后从最后一个验证通过的自有检查点继续。损坏或未完成的高步检查点需要先完整保留，在与原路径兼容的可信工作副本中移出检查点扫描范围；不会自动选用旧步或删除文件。最后一个已保存检查点之后的未持久化更新可能被重算，验收以恢复记录为准。恢复文件可能包含 pickle，禁止拿他人不可信的优化器文件加载。

默认冒烟用于一次性检查。若中断，请保留日志和断点，换新的输出根目录重跑，以免把新运行说成断点恢复。最终阶段可把 `EXPORT_RUN` 指向具体阶段路径生成带文件清单的 ZIP。运行成功证据包含 `completed.json`、`steps.jsonl`、`evaluation.json`、运行版本、适配器文件和检查点。下载适配器后，先核对哈希，再显式加载同一个 Revision 的 Qwen3-4B 和 LoRA。只做推理时不要加载 `optimizer.pt`。 [PEFT 检查点格式](https://huggingface.co/docs/peft/developer_guides/checkpoint)

## 4. A、B、C 的最终独立比较

由未参与开发的评审人员以另一个目录提供新 `test.json`，并保管输入、参考标签及评分。该目录本机同时放入与训练正式锁定版完全一致的两份数据文件，仅为做泄漏核查。冻结命令还以旧 160 条测试题做近似重合检查，结果只报告拦截数量，不输出旧题。确认无误后，由保管人冻结新测试集并执行一次正式评估。

```powershell
python -B training/p5_4b/prepare.py <保管人目录> --freeze-test --review-record <评审记录编号> --custodian <保管人编号>
backend/.venv/Scripts/python.exe -B training/p5_4b/rule_baseline.py <保管人目录>/test.json test <保管人目录>/rule_test.json
```

正式适配器冻结后，保管人在 Colab 单独加入 `test.json`、`test_manifest.json`、`rule_test.json`，选择 `ACTION="test"` 并启用 `APPROVE_FINAL_TEST`。A 使用实际 LangGraph 的安全节点与分类节点，以相同文字、角色和前情预测，隔离数据库、记忆与检索执行。B 与 C 使用同一 T4、NF4 基座、模板和确定性解码，C 额外挂载已核验 LoRA。当地 Windows 的 A 时延和 Colab 的 B/C 时延须带环境解读。GPU 推理和本地规则均记录资源，CPU RSS 为进程量级采样。测试数据与结果只在审核范围内保存。

评分同时记录多标签 micro/macro F1、每类 P/R/F1、紧急意图召回及误报、完整 Agent 集合匹配、JSON 有效率、子问题召回和精确率、平均及 P95 延迟。子问题按同标签和当前句原文位置进行一对一匹配，交并比至少为 0.5，避免一个任务覆盖多个金标准。无效 JSON 计为零任务。A 的安全短路也会影响其混合任务覆盖，报告应单列此类样本。安全召回必须附分子分母和漏判案例。小样本应同时给出置信区间或分组重采样区间，优先确认安全和权限部分，避免用较低训练损失替代比较结果。若看过独立题后修改模型或规则，需另用新独立集验证改动。

后续接入只考虑服务端旁路提议。`personal_memory`、`professional_knowledge`、`safety`、`clarification` 向现有 `family_memory`、`care_info`、`urgent_help`、`unknown` 显式映射。`care_plan` 在当前旁路 Schema 无对应枚举，需经后续接口评审。模型不输出经校准的置信度，不能直接填充现有旁路的置信度阈值或替代规则安全分流、授权和照护计划确认。
