# 栖护 P5.3 影子集成与部署验收

2026-12-14

已核验 P5.2 的真实 T4 输出，并让两组候选通过 P5.1 影子执行器与当前 LangGraph 规则对照。已独立生成并校验正式 LoRA 的 F16 GGUF。本机缺少完整的 4B 基座，无法验收全模型合并、量化加载和推理性能。

## T4 原始结果核验

读取本机已下载的 [p52-t4-comparison.json](<C:/Users/小新/Downloads/p52-t4-comparison.json>)。文件 SHA-256 为 `4685ddb5c3bbda652357f94367306bfee150a95de09bd9a1ef9936fe7858525b`。工具重新校验正式训练 ZIP、LoRA 配置和权重、运行 ID、三分片哈希声明、四个运行模块及七条开发题。从原始输出重算指标，逐项匹配已下载报告。T4 环境声明为 Tesla T4、计算能力 7.5、PyTorch 2.14.1+cu130、NF4 双重量化、FP16 计算。

| 指标 | 4B 基座 | 4B 正式 LoRA |
| --- | ---: | ---: |
| 子任务命中 | 5/8 | 6/8 |
| 严格输出合约 | 7/7 | 7/7 |
| 路由与开发题标准一致 | 4/7 | 6/7 |
| 路由与当前 LangGraph 规则一致 | 2/7 | 2/7 |
| 平均推理 | 4.234 秒 | 4.385 秒 |
| P95 推理 | 7.984 秒 | 7.921 秒 |
| CUDA 峰值 allocated / reserved | 2.587 / 3.859 GiB | 2.630 / 3.900 GiB |

LoRA 修正了 p52-06 的粤语混合意图，专业和计划子任务均命中。p52-01 缺乏前情，仍被误判为照护计划；p52-07 的专业标签正确，但把历史经过也纳入 span，未达到目标任务的匹配标准。p52-05 是本组唯一的紧急正例，两组候选和当前规则均命中。七条题只用于工程对照，安全召回的正式实验仍为 7/8。

## 影子执行

- [P5.3 桥接脚本](../scripts/local-test/p53_shadow_bridge.py) 提供实测归档回放。14 个真实候选均通过 P5.1 严格校验，每条分别保存归档推理耗时和本机回放校验耗时。记录包含请求 ID、规则标签和候选差异；没有原始输入、生成内容或个人数据。
- 同一脚本提供 T4 实时子进程入口。加载时校验固定快照与正式 LoRA；就绪握手检查运行身份与样例版本。父进程只发送白名单化的虚构案例 ID 和关联 ID。单个候选 15 秒截止，超时停止该子进程，迟到或串号结果拒收。此次实测覆盖了归档回放和真实子进程故障注入。实时 T4 模式的 GPU 加载仍待在带 T4 的隔离环境运行。
- [P5.1 执行器](../scripts/local-test/p51_shadow.py) 继续单执行槽。补齐了未知 Provider 异常的降级路径，并确保 Future 交付前释放槽位。CPU 入口可用 `--suite p52` 比较同一套开发题。未接入 FastAPI 请求链，正式 Graph、授权和 P11 的证据追踪保留原路径。

## 本机 CPU 与 GGUF

Core Ultra 5 225H、Intel Arc 130T，物理内存 31.50 GiB，检查时可用 9.68 GiB，D 盘约 394.6 GiB 空闲，当前无 CUDA。可用内存超过探针 8 GiB 启动预算，完整模型实际峰值仍未知。

1. 官方固定 Revision 的元数据已取回。三分片共 8,044,982,000 字节，直接下载均被对端在传输中断开，三个残件共 58,720,256 字节并保留。官方 Hub/Xet 缓存探针约 95 秒，只有一个分片写入 39,501 字节，未得到完整分片。公开 Q4_K_M 文件约 2.50 GB，可作为体积参考。P5.1 正式 CPU 对照要求基座源自同一 Revision。 [官方基座](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c) · [官方 GGUF 文件](https://huggingface.co/Qwen/Qwen3-4B-GGUF/blob/main/Qwen3-4B-Q4_K_M.gguf)
2. 使用与本机运行时匹配的 llama.cpp 提交 `171527522610996f5f0acf12334e185156ca8f44`。从核验过的基座配置建立独立 config-only 目录，避免转换器把分片索引当成可加载权重。dry-run 通过后生成 23,612,832 字节的 F16 LoRA GGUF，SHA-256 为 `d2954b84287f8590710c58209c07f38ecdd85c1de5be62bcbe3cd5ab80f3ddec`。GGUF 标明 `qwen3`、`lora`、alpha 32，288 个张量均与原权重按 F16 舍入后的数据完全一致。 [固定版 LoRA 转换工具](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/convert_lora_to_gguf.py)
3. 从固定官方 URL 读取第 0 层 Q 投影的 BF16 前 16 行，共 81,920 字节，HTTP 206 及区间长度匹配。用正式 LoRA 做实际矩阵切片合并，分开应用更新和合并后前向的最大绝对差约 1.01×10⁻⁶。用本机原生 GGML 对合并切片执行 Q4_K 量化再解码，RMSE 约 0.001143。该切片未经过整分片 SHA-256 验证；Q4_K 单张量试验不能证明全模型 Q4_K_M 合并效果或运行稳定性。
4. 本轮没有完整 4B CPU 加载、端到端时延、峰值内存或压力结果。待搬运或续传获得三个完整分片并验证 SHA-256 后，先用独立 F16 LoRA 配对由同一基座转换的 Q4_K_M。跑基座和 LoRA 各 3 轮，记录冷启动、P95、峰值 RSS、最少内存、错误及恢复。正式演示接入前另测与现有站的共存。单文件合并产物仅在有打包需求时评估。 [P5.1 转换及完整性操作](P5_1_ISOLATED_SHADOW_REPORT.md)

## 复现与比赛演示

```powershell
backend/.venv/Scripts/python.exe scripts/local-test/p53_shadow_bridge.py replay "<p52-t4-comparison.json>" "<原train.zip>" "<新replay.json>"
backend/.venv/Scripts/python.exe scripts/local-test/p51_shadow.py run "<manifest.json>" "<llama-server.exe>" "<新cpu.json>" --suite p52 --rounds 3
```

有继承正式环境和基座缓存的 T4 隔离机器时，可在该环境运行 `python scripts/local-test/p53_shadow_bridge.py t4-live <train.zip> <hf-cache> <新live.json>`，基座对照加 `--model-mode base_nf4`。若免费 Colab 只安装了训练侧依赖，可继续运行 P5.2 Notebook 生成真实 T4 报告，再在 Windows 执行回放，不需要在 Google Colab 配置公开服务。

比赛演示建议把正式路线放在现有隔离站，由规则和 LangGraph 实时处理，单开终端展示 T4 候选。网络或算力不稳定时使用已核验回放，屏幕明确标记归档与实时输出。展示“粤语紧急规则短路”和“粤语专业加计划两个候选”两组，保留安全优先和计划确认边界。

## 测试与改动

- 103 项后端相关测试通过，含 P5.1、P5.2 安全、P5.3 桥接、影子旁路、个人记忆权限与撤销、故障恢复及 P11 会话证据。新增测试覆盖报告篡改、超时后进程回收、错误或迟到请求 ID、无效 span、子进程不可用、满载跳过及槽位恢复。Ruff 与 Git 差异格式检查通过。
- 源码变化集中于 [P5.1 影子执行器](../scripts/local-test/p51_shadow.py)、[P5.3 桥接](../scripts/local-test/p53_shadow_bridge.py) 和 [P5.3 回归](../backend/tests/test_p53_shadow_bridge.py)。未改业务路由、冻结数据和训练归档。冻结材料 SHA-256 复核 4/4。
