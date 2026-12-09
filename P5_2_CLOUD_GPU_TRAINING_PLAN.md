# P5.2 云端 GPU LoRA 训练方案

2026-11-29 · 栖护照护意图分类 · 待批准

**首选单张 16 GB NVIDIA RTX A4000 或同档 Ampere 及以上 GPU，使用 BF16 LoRA。** RTX A5000 24 GB 为备选。首轮只用既有 32 条人工对照过的虚构训练样本完成 4 次优化器更新，并验证第 2 步断点恢复。当前参数更新 **0/4**，云端资源、数据传输和新增费用均为 **0**。 [NVIDIA RTX A4000](https://www.nvidia.com/en-us/products/workstations/rtx-a4000/) · [NVIDIA RTX A5000](https://www.nvidia.com/en-us/products/workstations/rtx-a5000/)

## 1. 本地现状与数据冻结

- 复查了 P5.0 训练与评测设计、P5.1 的数据构建、质量审计、复核、模型下载与校验、环境与资源、验收和基线材料，以及 P5.2 的补录和验收记录。检查了数据生成与冻结代码、抽样、编码、模型校验、复核门槛和 CPU 更新与断点实现。 [P5.1 验收](P5_1_ACCEPTANCE_REPORT.md) · [P5.2 验收](P5_2_ACCEPTANCE_REPORT.md) · [现有训练脚本](training/p51/cpu_lora_smoke.py) · [数据审计脚本](training/p51/dataset.py)
- 本机 PyTorch 为 `2.14.0+cpu`，实际 `torch.version.cuda=None`、`torch.cuda.is_available()=False`。Windows 全局环境有 Python 3.13.12、Transformers 5.19.0、Accelerate 1.15.0、safetensors 0.8.0、psutil 7.2.2，未发现 PEFT，也未发现约定目录下的独立 P5 虚拟环境。检查时系统可用内存约 9.12 GiB，D 盘剩余约 382.95 GiB。
- 固定基座 `Qwen/Qwen3-0.6B`，修订 `c1899de289a04d12100db370d81485cdf75e47ca`，许可证 Apache-2.0。8 个配套文件本地校验通过。完整权重预期 1,503,300,328 字节，现有残件 1,310,720,000 字节，差 192,580,328 字节，完整快照约 1.519 GB。云端获批后可直接从官方固定修订获取完整快照，校验后再离线加载。权重预期 SHA-256 为 `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`。小文件按清单校验 Git blob SHA-1 或 SHA-256。 [官方固定修订](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) · [官方权重校验值](https://huggingface.co/Qwen/Qwen3-0.6B/blob/c1899de289a04d12100db370d81485cdf75e47ca/model.safetensors) · [项目快照清单](training/p51/model_manifest.json)

| 文件 | 实查条数 | 字节数 | SHA-256，均与清单一致 |
| --- | ---: | ---: | --- |
| `train.jsonl` | 720 | 418,056 | `11849a49e5f297be94a9270aaa007c1a713f7c5a9a31dfd37c8e93aef9e56b3f` |
| `validation.jsonl` | 120 | 71,938 | `5f9d9025abaf83ff9f10efeb1a124ed566278f259a3c23f44d4fcf8bb6a1f303` |
| `test.jsonl` | 160 | 91,680 | `6d13543d86b62985bddfa5699f46f1228819a41abd93b791b87268c0c1978ec0` |

原脚本 seed 42 选出 32 个不同场景，与对照表的样本 ID 逐项对应。**人工对照复核完成，32/32 一致，独立盲审待补。** AI 建议理由保留为附注。正式数据验收仍为 `pending`。现有 CPU 执行入口要求独立审核通过，保留其原有校验。获批后的云端工程冒烟入口单独记录审批依据、32 条派生包哈希、对照记录哈希和审核状态，此记录仅用于限定运行范围。 [冻结数据清单](training/p51/data/manifest.json) · [人工对照表](P5_1_LABEL_COMPARISON.md) · [正式复核模板](training/p51/review/review_record.template.json)

## 2. CUDA 兼容性与候选环境

现有脚本**不支持直接在 CUDA 执行**。入口将设备和精度写死为 CPU 与 FP32，权重和输入留在 CPU，训练循环拒绝非 CPU 参数，检查点只保存 CPU RNG。下表是获批后在独立 P5 目录实现和测试的改动，本轮只完成源码核对。

| 范围 | 沿用及必要改动 |
| --- | --- |
| 数据与目标 | 本机运行原确定性抽样，保留 32 条及顺序。GPU 入口核对派生包 SHA-256、样本 ID、顺序、父训练集哈希和审计范围。角色、问句和必要前情进入官方聊天模板，关闭思考模式。维持 JSON 意图标签、多标签、completion 与 EOS 的监督范围，超过 256 tokens 时报错，避免截掉监督目标。 |
| 设备与精度 | 显式选择一张 `cuda:0`，检查可见设备、驱动、架构及实际空闲显存。使用 `torch.cuda.is_bf16_supported(including_emulation=False)` 和实际 CUDA 张量运算验证原生 BF16。基座以 BF16 加载至同一张卡，输入与标签送到同一设备，适配器和 AdamW 状态用 FP32，交叉熵输入显式转 FP32。确认冻结基座与唯一的 LoRA 可训练参数集合。若只提供无原生 BF16 的卡，优先换同价格档的 Ampere 及以上实例。如另行批准使用 FP16，则新增 autocast、GradScaler、有限梯度检查、跳步记录和 scaler 恢复。 |
| 前反向 | 保留 q_proj/v_proj、rank 8、alpha 16、dropout 0.05、AdamW、学习率 1e-4、最大梯度范数 1.0。启用非重入梯度检查点，训练关闭 KV cache。保留 `logits_to_keep` 并验证目标对齐，仅累积 8 个 batch size 1 的微批后更新一次。 |
| 断点与步数 | 输出目录独立。第 2 步原子提交适配器、优化器、CPU/CUDA RNG、样本偏移和配置哈希，再释放模型并从固定基座与该断点重载。核对适配器张量与优化器状态后从第 3 步继续。用优化器调用完成日志和适配器数值变化双重验证 4 次更新。若中断使上一次更新是否发生无法确认，保留日志并终止本次实验，避免重复更新。 |
| 异常 | 显存或主机内存不足、非有限 Loss/梯度、适配器不变、包或断点校验失败即停止，保留已完成步号及错误原因。框架导入、设备枚举、最短前向与梯度链路检查可在计步之前完成，预检不给优化器执行更新。 |

建议隔离环境为 Linux x86_64（例如 Ubuntu 24.04 LTS）、独立 Python 3.12 venv、4–8 vCPU、16–32 GiB 主机 RAM，磁盘优先 30 GiB。下列为候选锁定组合，当前未在目标 Linux/CUDA 机器上安装或实测。

| 组件 | 候选及校验 |
| --- | --- |
| NVIDIA 驱动 / PyTorch CUDA | 选择有兼容驱动的镜像，候选 `torch==2.14.0` 的官方 `cu126` wheel。核对 `nvidia-smi`、实际 PyTorch CUDA 构建、GPU capability 与张量执行，驱动和 wheel 以目标镜像实测为准。 [PyTorch 官方安装矩阵](https://pytorch.org/get-started/previous-versions/) · [NVIDIA CUDA 驱动兼容性](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html) |
| Hugging Face | `transformers==5.19.0`、`peft==0.22.0`、`accelerate==1.15.0`、`safetensors==0.8.0`。使用官方 PyPI 文件并锁定传递依赖及校验值。待运行 `pip check`、框架导入及 Qwen3/PEFT 加载检查。 [Transformers](https://pypi.org/project/transformers/5.19.0/) · [PEFT](https://pypi.org/project/peft/0.22.0/) · [Accelerate](https://pypi.org/project/accelerate/1.15.0/) · [safetensors](https://pypi.org/project/safetensors/0.8.0/) |
| 监测和运行 | `psutil==7.2.2` 采样 RSS，PyTorch 在加载、训练、重载与验证各阶段同步并分别采集 CUDA 峰值，`nvidia-smi` 独立采集显存和 GPU 利用率。单卡原生 PyTorch + PEFT 足够，采用锁定镜像或 venv，关闭 Hub 上传、远程跟踪和遥测。模型下载阶段只访问官方仓库或官方存储端点，训练阶段从已校验的本地路径读取。 [PyTorch CUDA 显存统计](https://docs.pytorch.org/docs/2.15/notes/cuda.html) · [PyTorch AMP](https://docs.pytorch.org/docs/2.14/amp.html) |

## 3. 显存、磁盘与时间预算

估算以 28 层、最长预设 256 tokens、micro batch 1、梯度累积 8、BF16 基座、FP32 LoRA、激活检查点、逐条验证为条件。实际只读分词检查显示 32 条合计 **4,289 tokens，最长 168**，120 条验证合计 **16,019 tokens，最长 166**，均含目标，未加载完整模型。冻结测试集仅按原始字节校验和计数。

| 项目 | 规划估算及依据 |
| --- | --- |
| 冻结基座 | 残件的 safetensors 头部有 311 个 BF16 张量、751,632,384 个存储参数，乘 2 字节约 1.40 GiB。若改成 FP32 约 2.80 GiB。实测前按单模型常驻，断点重载前释放旧模型。 |
| LoRA、梯度与优化器 | 按 28 层、q_proj 1024→2048、v_proj 1024→1024、rank 8，共约 1,146,880 参数。FP32 适配器约 4.38 MiB，参数、梯度和 AdamW 两组状态合计约 17.5 MiB。GPU 临时副本和保存缓冲计入运行时余量。 |
| 激活、logits 与临时张量 | 预留约 0.5–2 GiB。28 层输入隐状态的 BF16 规模约 14 MiB（28×256×1024×2 字节），实际还包括重算、注意力、MLP 及反向工作区。词表 151,936，整段 BF16 logits 在 256 tokens 时约 74 MiB，按实测目标最长 11 tokens，保留 12 行约 3.5 MiB。 |
| CUDA 上下文、内核与分配器 | 另预留约 1.5–4 GiB，覆盖 CUDA 上下文、工作区、缓存碎片和短暂重载开销。峰值训练与评测顺序测量，避免同时常驻两组模型。各项为规划余量，属于估算。 |
| 16 GB GPU | 预计整个进程约 **4–8 GiB 峰值**，首选 16 GB 档。实例启动后建议至少有 10 GiB 可用显存，实测达到预留边界即停止并检查，不通过更换精度或缩减数据静默重试。 |
| 24 GB GPU | 相同配置预计仍为 **4–8 GiB 峰值**，额外容量给驱动差异、共享实例或后续已获批规模调整留余量。按实际租价、可用显存、驱动和实测吞吐决定，品牌标称容量与实例可见容量分别记录。 |
| 磁盘和网络 | 基座约 1.52 GB，环境及其缓存预留 6–15 GiB，产物、日志、传输临时文件另留 1 GiB。推荐 25–35 GiB 磁盘。基座按有效 20–100 Mbps 传输理论约 2–10 分钟，另外考虑依赖安装、下载重试和校验。32 条虚构数据和验证输入合计小于 0.5 MiB，适配器及日志常规回传按 10–50 MiB 预留，首轮无需传输优化器状态。 |

**时间与计费测算。** 4 步包含 32 个前反向微批，总计 4,289 个输入及目标 tokens。仅作预算情景，若含重算的有效速度为 200–1,500 tokens/s，纯更新计算约 3–22 秒，实际还包含启动、哈希校验、同步、checkpoint、重载和短序列解码开销。首轮可为预装环境准备 15–30 分钟可用窗口，包含安装与下载的冷启动准备 30–60 分钟。上述窗口是审批用的资源预留，实际耗时以及 P50/P95 均待目标机测量。若冷启动、完整验证或故障排查将超出约定窗口，先回传已完成的产物，再申请延长。

未来若另行批准 720 条训练，首轮 1 epoch、有效批量 8 对应约 90 次更新。届时用实测微批耗时、真实训练 token 数、验证和 I/O 时间外推。4 步结果只用来评估运行路径，不能确定正式训练时间或模型收益。

## 4. 数据上传审批清单

| 阶段 | 拟提交的内容及范围 |
| --- | --- |
| 四步工程冒烟 | 在本机从冻结的 720 条确定性派生出原 32 条，生成独立 `smoke32.jsonl`，仅含样本 ID、角色、虚构问句、必要前情和监督意图。附带派生文件 SHA-256、有序样本 ID、父文件 SHA-256、抽样脚本哈希、复核状态及对照记录 SHA-256。人工表全文和审核人身份留在本机。 |
| 验证集指标 | 若获批在云端评测，再单独上传验证集 120 条的输入投影，附投影哈希、原文件哈希和样本 ID。金标签保留本机，云端只回传 ID、预测及耗时，本机合并计分。也可审批选择全部在本机运行验证，此时云端只用 32 条工程样本。 |
| 后续扩展实验 | 完成正式数据审核并另行批准后，才可提交 720 条训练语料。冻结 160 条和金标签继续留在本机，最终独立对照时才启用。 |

用私有工作目录和经批准的 SSH/SFTP 通道传输白名单文件，下载官方基座无需提供付费模型 API 密钥。实例凭据经平台密钥管理或本机 SSH 密钥提供，不写入训练文件、命令参数和日志。上传清单排除项目整体目录、`.env`、P2 专业原文与向量、P3 私人记忆、P4 私人对话、生产数据卷及真实老人资料。挂载隔离目录即可运行工程实验。

## 5. 四步实验顺序与记录

1. 审批后校验运行环境、官方基座、32 条派生包和输出目录。固定 seed 42、模型/数据版本、依赖和训练配置。检查全部样本编码、CPU/GPU 设备一致性，以及禁用网络后的加载。
2. 保存初始适配器，运行第 1、2 步，每步消耗 8 个单样本微批。验证 Loss、梯度和参数变化，记录实际 `optimizer.step()` 次数。
3. 写入完整 `checkpoint-step-2/`，释放模型，重新加载适配器和优化器及随机状态。核对下一条样本索引为 16（从 0 开始）、适配器张量和历史步次数，再运行第 3、4 步。
4. 保存最终适配器并在 GPU 上从同一基座独立重载。核对初末 SHA-256、至少一个 LoRA 张量的非零有限改变量、冻结基座状态，以及计划内的 4 步和 32 条实际消费记录。用固定虚构问题做加载烟测，记录 JSON 是否可解析。报告此状态为工程运行结果。
5. 验证集评测获批后，基座 B 和适配器 C 使用同一基座修订、输入、模板、禁用思考模式、确定性解码、输出长度限制和解析器。Loss 单独用同一验证标签、本机离线从 completion/EOS 计分，按监督 token 数汇总。分类指标记录集合精确匹配、五标签 Macro-F1、micro Precision/Recall/F1、混合意图完整率、带前情子集表现、紧急请求漏报率、JSON 解析失败率和推理 P50/P95。非法输出计错。后续正式对照再用 160 条比较规则 A、基座 B 和完整实验候选 C，安全分流和权限仍由现有后端独立控制。 [原三组对照计划](P5_1_BASELINE_EVALUATION_PLAN.md)

## 6. 交付文件与本地加载

| 产物 | 内容 | 当前 |
| --- | --- | --- |
| `run_manifest.json`、`requirements.lock` | 运行 ID、源代码及配置哈希、模型修订及哈希、数据与审核状态、镜像/依赖、实际 GPU/驱动、UTC 时间与结果产物索引 | 未生成 |
| `updates.jsonl`、`loss.csv` | 实际更新步与索引、每步 completion Loss、监督 token 数、梯度范数、LoRA 最大参数改变量、耗时 | 0/4 步，Loss 未测 |
| `resources.json`、`result.json` | 模型加载、成功/失败、检查点及重载结果、PyTorch peak allocated/reserved、`nvidia-smi` 峰值与利用率、CPU RSS、准备/训练/验证/打包耗时、故障与实际计费时长 | 未测 |
| `validation_metrics.json` | B/C 验证结果和分母，训练 Loss、验证 Loss、生成指标分别报告 | 未测 |
| `adapter-initial/`、`checkpoint-step-2/`、`adapter-final/` | 初始适配器、可重启训练断点、最终 `adapter_config.json` 和 `adapter_model.safetensors`，附模型卡及实际适用的许可信息。优化器/RNG 仅用于训练恢复 | 未生成 |
| `SHA256SUMS` | 可回传文件逐项校验值，包括适配器、日志、清单及报告 | 未生成 |

在隔离实例上生成并复核 `SHA256SUMS` 后，经私有通道下载最终适配器、运行清单、校验值和报告到独立 P5 目录，例如 `D:/Projects/ML/qihu-p51/cloud-runs/<run-id>/`。本机用 `Get-FileHash -Algorithm SHA256` 核对清单及每个文件。将云端使用的同一固定基座另行补齐并重新核对文件哈希后，用独立 PEFT 环境加载本地基座，再通过 `PeftModel.from_pretrained(base, adapter_dir, is_trainable=False, local_files_only=True)` 加载适配器。验证架构、目标层、固定 revision、输出 JSON 及 CPU 运行情况，随后保存本地加载报告。推理仅使用 safetensors 适配器，不执行来源不明的优化器快照。 [PEFT 保存与加载格式](https://huggingface.co/docs/peft/developer_guides/checkpoint)

## 7. 费用停机与待批准事项

- **开机前**确认平台、区域、镜像、实际 GPU 型号、单价、最小计费粒度、盘/快照/公网费用和自动停止或释放语义。建议首轮提交最多 60 分钟的实例生命周期上限，运行器另设最多 30 分钟超时。费用上限按 GPU 实例单价×计费粒度向上取整后的时长，加磁盘、快照及流量估算，平台选定前不填价格。由提供商或外部控制面设置硬截止，运行器退出仅代表进程结束。
- **完成或故障后**保存最后可信步号和日志，回传必要文件并本机校验，核对任务和实例状态。按已批准范围停止或释放实例，确认仍计费的云盘、公网地址、对象存储与快照，按约定保留期清理独立 P5 资源。用平台账单状态与实例/存储列表复核费用停止时间。超时且回传未完成时遵循事先批准的临时产物保留方式。
- **请分别确认**①平台、区域、GPU、总预算和最长计费时限；②可上传的 32 条派生样本、是否另批 120 条验证输入及传输和保留范围；③固定修订的官方下载、依赖及镜像准备、最多 4 步工程实验与结果回传；④实例停止、临时资源回收与是否保留断点。完整训练、扩大预算、启用冻结测试对照和模型接入业务均留待后续决定。

本轮交付仅为本文件。数据文件、原审核记录、P5.1 脚本以及正式 P2、P3、P4 和 qihu-p1 环境保持原样。未租用或启动云 GPU，未上传数据、下载权重、安装依赖、修改参数或调用付费服务。
