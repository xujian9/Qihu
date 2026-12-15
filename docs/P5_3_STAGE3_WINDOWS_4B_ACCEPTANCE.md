# 栖护 P5.3 第三阶段 · Windows 4B 部署验收

日期为 2026-12-14。部署试验使用独立模型目录、虚构用例和回环端口，正式 FastAPI/LangGraph、授权、RAG、安全规则与 P11 证据链未编辑。未重新训练，冻结测试材料 4/4 项 SHA-256 重新核验通过。

## T4 原始报告复核

原始报告 SHA-256 为 `10a0e95a99c728ba327c3f68f599506b96850aa1a94ec5d78e1bc9f73b7b6bb6`。两组均为同一固定基础 revision，各完成 7 个真实请求，严格 JSON 和 span 均为 6/7。裸基座和 LoRA 的任务命中分别为 4/8、5/8，模型平均延迟分别为 3.678、5.061 秒，桥接 P95 分别为 5.770、7.962 秒。Windows 测试采用相同七条开发样例，并增加两条粤语回归。新增用例单独统计。 [原始 T4 JSON](<C:/Users/小新/Downloads/p532-t4-live-evidence.json>) · [第二阶段报告](P5_3_STAGE2_LIVE_SHADOW_ACCEPTANCE.md)

在已报告的 p52-05 输入中，原话开头为「啱啱飲湯」。枚举一处字符替换并校验原候选的 SHA-256，两个原始输出均得到完全相同的哈希。两组候选都包含 safety 标签，同时将「啱啱」复制为「啱啳」。基座保留末尾句号，LoRA 省略句号。错误的「啳」才使该片段无法在原文中匹配。严格校验继续拒收。合成回归证明 SSE 桥接在收送时保留字符，规则仍独立判定紧急。 [新增回归用例](../backend/tests/test_p533_cpu_deploy.py)

## 资产与硬件

- 机器实际报告 Intel Core Ultra 5 225H、31.50 GiB 可见物理内存、Intel Arc 130T 核显和驱动 32.0.101.8243。检测到 Windows Vulkan Loader 1.4.313.0。
- Hugging Face 完整固定版本为 `Qwen/Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c`，三个分片合计 8,044,982,000 字节。Qwen 官方 ModelScope 提交 `8cd0101f70cac4f1efcebc979faf483558e39297` 的三个文件长度、SHA-256 均与正式清单一致，实际续传使用该提交。每次先验证 HTTP 区间和长度，再写入原残件，整片哈希合格后发布。 [Qwen 官方下载说明](https://github.com/QwenLM/Qwen3/blob/main/docs/source/getting_started/quickstart.md) · [Qwen 在 ModelScope 的仓库](https://modelscope.cn/models/Qwen/Qwen3-4B)
- 正式训练 ZIP、LoRA 身份和基座配置通过复核。LoRA 权重 SHA-256 为 `9fb4195e08dfb067b3c824ed674b51dce3b03f3e318892dca83b6c56b76d5ae2`。前一阶段确认 288 个原适配器张量可转换为 F16 GGUF，本轮合并按 144 个投影计算 `W + (alpha/rank) × B × A`，数学和尺寸检查在任何完整运行前执行。
- 正式训练 ZIP SHA-256 为 `32f90fe86d41773c6e46a6c98fdb16f169428cae3112f02f7573547656528077`。冻结目录的 `test.json`、`test_manifest.json`、`rule_test.json` 和审核记录均与清单匹配。

| 官方分片 | 字节数 | SHA-256 实测匹配 |
|---|---:|---|
| 00001 | 3,957,900,840 | `328a91d3122359d5547f9d79521205bc0a46e1f79a792dfe650e99fc2d651223` |
| 00002 | 3,987,450,520 | `6cd087b316306a68c562436b5492edbcf6e16c6dba3a1308279caa5a58e21ca5` |
| 00003 | 99,630,640 | `e4bf436957184f4eeb86a80e9db394503f1f56446b2e6b7edeac5b81470f4ca1` |

## 命令

```powershell
$root = Join-Path $env:LOCALAPPDATA 'Qihu/P51Shadow'
$base = Join-Path $root 'p53-exact-base'
$llama = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest/vision/b12774'
$source = Join-Path $root 'llama.cpp-171527522610996f5f0acf12334e185156ca8f44'
$archive = Join-Path $env:USERPROFILE 'Downloads/c5a4ce1ebdf7bb02-train.zip'
$result = 'D:/Projects/ML/qihu-p533-full-4b-replay'
$convert = 'D:/Projects/ML/qihu-p533-convert-venv/Scripts/python.exe'
backend/.venv/Scripts/python.exe scripts/local-test/p532_base_assets.py $base --resume --upstream modelscope --jobs 3 --chunk-mib 32 --seconds 900
& $convert scripts/local-test/p533_cpu_deploy.py build $base $archive $result $source (Join-Path $llama 'llama-quantize.exe')
backend/.venv/Scripts/python.exe scripts/local-test/p533_cpu_deploy.py benchmark (Join-Path $result 'manifest.json') (Join-Path $llama 'llama-server.exe') (Join-Path $result 'q4-cpu.json') --modes q4 --rounds 3
backend/.venv/Scripts/python.exe scripts/local-test/p533_cpu_deploy.py benchmark (Join-Path $result 'manifest.json') (Join-Path $llama 'llama-server.exe') (Join-Path $result 'f16-cpu.json') --modes f16 --rounds 1
```

构建先检查三个原始哈希和适配器形状，再合并到独立目录，转换 F16 后核对 Qwen3 元数据和全部张量形状，最后量化 Q4_K_M 并核对量化前后张量表。基准通过 Windows llama.cpp 的 CPU 流式接口测量首个可见 token 片段、生成 tokens/s、P50/P95、加载和采样峰值。首个可见内容包含 CPU 推理和本地桥接开销。llama.cpp 本版命令中的 Q4_K 是 Q4_K_M 的别名。 [固定版 llama.cpp 量化说明](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/quantize/README.md)

## 已完成的工程回归

全量后端 242 项通过、18 项依赖隔离索引或临时服务而跳过。重跑默认 Pytest 临时目录曾触发读取失败，改用新建隔离目录后完成。前端 51 项、ESLint、TypeScript、Vite 构建通过，包体提示仍在。0.6B 的本地流式协议探针用于单独验证指标采集，不计入 4B 数据。

最后复跑影子执行器、桥接、下载完整性及 CPU 部署专项，32 项通过。用例覆盖严格解析和原文定位、进程异常、超时、满载跳过、部分分片拒绝和安全规则独立保留。Ruff 检查本阶段新增脚本及测试通过，`git diff --check` 通过。

| 路径 | 变更 |
|---|---|
| `scripts/local-test/p532_base_assets.py` | 官方固定来源预检、分片断点续传及完整哈希 |
| `scripts/local-test/p533_cpu_deploy.py` | 完整合并、GGUF 核验、量化和流式影子性能运行器 |
| `scripts/local-test/p51_shadow.py` | 隔离模型进程增加指定设备和捕获原生日志的可选参数 |
| `backend/tests/test_p532_base_assets.py`、`backend/tests/test_p533_cpu_deploy.py` | 官方摘要约束、流式 JSON/span 回归及 T4 候选哈希复核 |

第一轮完整合并的 144/144 个投影均发生权重变化；其后转换器在词表导出阶段报缺少 SentencePiece。保留了首轮目录和日志。重跑使用隔离虚拟环境，依赖为 SentencePiece 0.2.1、PyTorch 2.14.0+cpu、Safetensors 0.8.0、Transformers 5.19.0。

## 完整构建通过

重跑再次确认 144/144 个投影发生变化。F16 和 Q4_K_M 均为 `qwen3`、36 层、嵌入维度 2560，398 个张量名称及形状全部一致，文件类型分别为 1 和 15。

| 产物 | 文件大小 | SHA-256 |
|---|---:|---|
| 合并后 F16 GGUF | 8,051,284,928 字节 | `75a84e4cac8d77e6951328a1e342f8ea0d5fe1bc7eb994dfc5be233d2ace9d7c` |
| 合并后 Q4_K_M GGUF | 2,497,280,448 字节 | `7dd94f9d9cad4733f339bafaa5134bac8d7a548d8baee07afd5cee4624fd77f8` |

合并耗时 46.35 秒，F16 转换 76.82 秒，Q4_K_M 量化 69.11 秒。量化进程实测峰值 RSS 9.27 GiB，系统最低可用内存 5.83 GiB。构建清单里合并及转换的 RSS 只采到了 Windows Python 启动器，本报告不采用这两个 RSS 数值。后续复现脚本会采样构建进程树。 [构建清单](D:/Projects/ML/qihu-p533-full-4b-verified/manifest.json) · [转换原始日志](D:/Projects/ML/qihu-p533-full-4b-verified/conversion.log)

## 比赛预案

规则、授权与证据链现场继续独立运行。全流程演示优先预启动 Vulkan 影子进程并做一轮健康检查，CPU Q4_K_M 是同一台 Windows 机器的替代路径。回复先由正式链路正常返回，影子候选随后显示。候选超时、满载、JSON 或原文校验失败时跳过显示。现场保留 T4 实时影子及已经核验的 14 条历史回放，回放标明来源。CPU 演示需允许约 9 秒 P95 的候选等待时间，既有 3 秒超时配置不适合本轮 4B 的候选延迟。正式请求的超时和路由保持原样。

## Windows 真推理与准确性

同一台 Windows 电脑，llama.cpp `b12774`，单槽位、3 个 CPU 线程、512 token 上下文。Q4 两组各在单独进程中串行完成 3 轮，每轮 7 条 T4 开发对照题加 2 条新粤语回归。F16 补跑同样顺序的 1 轮。首段指客户端收到第一个非空模型内容片段，包含本地流式传输开销。启动指进程拉起到模型 API 就绪，属于单次观测，未清空 Windows 文件缓存。RSS 为进程采样值，核显共享内存没有单独实测。P95 用近邻秩法。

| 设备及模型 | 请求数 | 启动 | 首段 P50 / P95 | 响应 P50 / P95 | 生成均速 | 进程峰值 RSS | 持续运行 |
|---|---:|---:|---:|---:|---:|---:|---:|
| CPU Q4_K_M | 27/27 | 3.87 秒 | 3.85 / 4.06 秒 | 6.38 / 8.43 秒 | 12.06 tokens/s | 4.16 GiB | 176.29 秒 |
| CPU F16 | 9/9 | 3.88 秒 | 9.36 / 9.85 秒 | 15.31 / 20.83 秒 | 4.85 tokens/s | 7.68 GiB | 148.22 秒 |
| Arc 130T Vulkan Q4_K_M | 27/27 | 13.20 秒 | 1.52 / 1.64 秒 | 2.81 / 4.03 秒 | 22.14 tokens/s | 3.02 GiB | 95.63 秒 |
| Arc 130T OpenVINO Q4_K_M | 27/27 | 31.66 秒 | 1.40 / 2.58 秒 | 4.90 / 7.49 秒 | 9.80 tokens/s | 9.14 GiB | 161.20 秒 |

四组成功试验均无请求级超时、异常退出或内存保护停止。Vulkan 的 P95 比 CPU Q4_K_M 低约 52%，首轮的模型启动多 9.33 秒。OpenVINO 初次启动选择了插件默认 CPU，指定 OpenVINO1 后报设备不匹配。只为独立测试进程设置 `GGML_OPENVINO_DEVICE=GPU` 后，运行时列出的选中设备为 Arc 130T，随后完成 27 次真实推理。OpenVINO 实测的系统最低可用内存为 5.33 GiB。进程 RSS 与核显共享内存的计量范围不同。 [OpenVINO 首次失败日志](D:/Projects/ML/qihu-p533-full-4b-verified/arc-openvino-q4-server.log) · [成功设备枚举](D:/Projects/ML/qihu-p533-full-4b-verified/arc-openvino-gpu-devices.txt)

- **七条共同题**。CPU F16、CPU Q4_K_M、Arc Vulkan Q4_K_M 首轮均严格通过 7/7，命中 6/8 个任务。Arc OpenVINO 严格通过 7/7，命中 5/8，`p52-06` 漏掉专业知识子任务。T4 原始基座和 LoRA 为 6/7 严格通过、分别命中 4/8 和 5/8。T4 使用 NF4 与不同推理运行时，差异不能归因到某一项或泛化到独立测试。
- **九条含新增粤语题**。CPU Q4_K_M 首轮命中 7/11，3 轮合计 21/33。CPU F16 为 8/11。Arc Vulkan 首轮为 9/11，3 轮合计 27/33。OpenVINO 首轮为 6/11，合计 18/33。四组所有真实输出都通过 JSON 和严格原文 span，三组 Q4 均与规则路由一致 9/27，F16 一致 3/9。该一致率只比较规则返回的路由，准确性单独看任务标注。
- **安全差异**。本机四组均通过历史 `p52-05` 原文对齐，通过新增独立粤语急症 `p533-yue-acute`。在复合用例 `p533-yue-mixed`，CPU Q4_K_M 与 OpenVINO 只建议照护计划，CPU F16 建议照护计划和澄清，都漏掉紧急子任务。Arc Vulkan 三轮均给出安全和照护计划。独立规则在所有轮次保持安全判定。通过格式校验的候选仍可能漏报。
- **其他错误**。四组运行均将 `p52-01` 从应澄清预测为照护计划，`p52-07` 虽预测专业知识却未通过任务片段评分。真实运行仅覆盖这些短时开发样例，未评估长时间连续值守、实体粤语录音或生产接管。

原始证据 [CPU Q4_K_M](D:/Projects/ML/qihu-p533-full-4b-verified/q4-cpu.json) · [CPU F16](D:/Projects/ML/qihu-p533-full-4b-verified/f16-cpu.json) · [Arc Vulkan](D:/Projects/ML/qihu-p533-full-4b-verified/arc-vulkan.json) · [Vulkan 原始日志](D:/Projects/ML/qihu-p533-full-4b-verified/arc-vulkan-q4-server.log) · [Arc OpenVINO](D:/Projects/ML/qihu-p533-full-4b-verified/arc-openvino-gpu.json)。[llama.cpp b12774 官方发布包](https://github.com/ggml-org/llama.cpp/releases/tag/b12774)

复现 Vulkan 使用官方 b12774 Windows 包，`--list-devices` 实测名称 `Vulkan0`。准备同一构建清单与 CPU 证据后运行下方命令，所有输出路径需使用新的文件名。

```powershell
$server = 'D:/Projects/ML/qihu-llama-b12774-vulkan-x64-ranged/llama-server.exe'
backend/.venv/Scripts/python.exe scripts/local-test/p533_cpu_deploy.py benchmark "$result/manifest.json" $server "$result/arc-vulkan.json" --modes q4 --rounds 3 --port 18054 --device Vulkan0 --cpu-evidence "$result/q4-cpu.json"
```

复现 OpenVINO，在独立 PowerShell 进程内执行：

```powershell
$env:GGML_OPENVINO_DEVICE = 'GPU'
$server = 'D:/Projects/ML/qihu-llama-b12774-openvino-2026.4.1-x64-ranged/llama-server.exe'
& $server --list-devices
backend/.venv/Scripts/python.exe scripts/local-test/p533_cpu_deploy.py benchmark "$result/manifest.json" $server "$result/arc-openvino-gpu.json" --modes q4 --rounds 3 --port 18055 --device OPENVINO1 --cpu-evidence "$result/q4-cpu.json"
```
