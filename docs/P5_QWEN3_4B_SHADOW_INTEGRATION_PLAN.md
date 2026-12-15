# 栖护 P5 Qwen3-4B LoRA 影子集成实施与验收计划

本计划基于 P5 v2 冻结集归档和当前工作区源码。建议先离线核验本机推理，再用虚构账号启用影子记录。现有安全规则和 LangGraph 继续决定实际路由、工具调用、记忆权限与照护计划确认。 [正式实验验收](P5_QWEN3_4B_FORMAL_ACCEPTANCE.md)

## 现有接口与差距

| 位置 | 只读审查结果 |
| --- | --- |
| [care_graph.py](../backend/app/agents/care_graph.py:226) | Graph 从 `safety` 开始，高风险或隐私拦截可提前结束。`classify` 完成规则分类后调用可选 observer。现有 observer 比较标签只包含命中的记忆、专业类别或陪伴默认值。它没有完整表达计划、澄清和被安全短路的轮次。 |
| [companion.py](../backend/app/api/companion.py:288)、[main.py](../backend/app/main.py:91) | 已有按账号允许名单注册影子观察的入口。现有文本接口仍独立执行会话校验、授权复核及结果交付。仅启用设置还需要显式提供 `IntentProvider` 实例。 |
| [intent_shadow.py](../backend/app/services/intent_shadow.py:27) | 异步、两执行槽，满载立即返回 `busy`。只输出请求 ID、固定标签、版本、延迟、差异、分数等。现有合约是五个旧标签和必填置信度，输入只有当前文字、角色、是否存在前情。 |
| [config.py](../backend/app/core/config.py:33) | 影子模式默认关闭，默认超时 0.5 秒，上限 3 秒。按这条上限计算，T4 归档中 C 有 34/40 次达到或超过 3 秒。现有线程超时由 Provider 实施，调用结束后的计时只决定如何记录，无法中断挂起的 Provider。 |
| [train scorer](../training/p5_4b/contract.py)、[评测推理](../training/p5_4b/colab_runtime.py:214) | 正式模型产物是六类意图的 `tasks[{label, span}]`，允许同标签多任务。输入使用 `role`、`locale`、`history` 和 `text`。模型未输出概率或校准分数。严格匹配原文的约束覆盖粤语字形等错误。 |

本机只有 Intel Core Ultra 5 225H 和 Intel Arc 130T，未检测到 NVIDIA CUDA 设备。Windows 报告可用总物理内存约 31.50 GiB，本次读取空闲约 10.14 GiB。核显的共享内存与系统争用。现有后端虚拟环境缺少 PyTorch、Transformers、PEFT 和 bitsandbytes。现有本机 CPU `llama-server` build 12774 的帮助已确认支持 `--lora`，当前启动脚本只配置了 Qwen3-0.6B Q8_0，8074 端口未监听。未找到可直接加载的本机 4B 基座。 [现有文字推理启动脚本](../scripts/local-test/start-text.ps1)

## 推理路径、资源及耗时

| 路线 | 适用范围、资源与验收要点 |
| --- | --- |
| NVIDIA NF4＋PEFT | 最接近 Colab 基准。在有授权的独立 NVIDIA 设备上复用固定快照、Transformers 4.57.6、PEFT 0.18.1、bitsandbytes 0.49.2、FP16。T4 的 C 推理归档峰值为 2.64 GiB allocated、3.92 GiB reserved、进程峰值 RSS 6.26 GiB，RSS 含评测所在进程生命周期。平均 4.09 秒、P50 3.95 秒、P95 6.11 秒，40 条、batch 1。独立 NVIDIA 服务初步可预留 8 GiB 显存和 8–10 GiB 系统内存空间，先压力验证。官方基座文件合计约 8.05 GB，另计缓存空间。 [固定 Revision](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c) · [bitsandbytes 0.49.2](https://huggingface.co/docs/bitsandbytes/v0.49.2/en/installation) |
| CPU GGUF＋独立 LoRA | 本机优先候选。首选从已验证的官方固定 Revision 生成 4-bit GGUF，用同版本转换器将 LoRA 转换成单独的 GGUF，运行时以显式 `--lora` 加载。官方 Q4_K_M 文件约 2.50 GB，可作为空间参照。若改用官方预转换权重，先确认来源 Revision 和 tokenizer 等价。单槽短上下文初步预留 3.5–6 GiB 进程空间，另保留至少 4 GiB 给系统和其他服务。以 1,024 token、36 层、8 个 KV 头、128 维以及 K/V 各 2 字节估算，FP16 KV 约 144 MiB。内存区间属于容量估算，需采样冷加载峰值及共存 RSS。转换和量化建议分开环境进行，临时磁盘预留约 20–25 GiB，正式训练归档作为只读输入。 [官方 GGUF 文件](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/main) · [基座配置](https://huggingface.co/Qwen/Qwen3-4B/blob/1cfa9a7208912126459214e8b04321603b3df60c/config.json) · [LoRA 转换器](https://github.com/ggml-org/llama.cpp/blob/master/convert_lora_to_gguf.py) · [服务端文档](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) |
| Intel XPU 或 Vulkan | 二期选项。bitsandbytes 发布包有 Windows Intel XPU 路线，需要匹配的 PyTorch XPU 和驱动。也可评估单独构建支持 Vulkan 或 SYCL 的 llama.cpp。资源和兼容性需在本机验证，系统共享内存计入总预算。 [Intel XPU 依赖说明](https://huggingface.co/docs/bitsandbytes/v0.49.2/en/installation#intel-xpu) · [llama.cpp 硬件后端](https://github.com/ggml-org/llama.cpp) |

本地 4B 延迟待实测。以归档上限 192 个生成 token 作预算示例，若实际解码达到 8、16 或 24 token/s，等量解码约 24、12 或 8 秒，另计预填充及 RPC。实际输出长度及机器速度需实测。记录冷启动时间、首 token、P50/P95、输出 token 数、超时、跳过率和 CPU/RSS。GGUF 的量化、模板与推理内核变化需要独立验收，NF4 成绩仍作为原实验基准。若使用语法约束生成，单独登记版本，保留原文校验。

## 影子实施步骤

1. **固定推理产物。** 在独立目录记录基座 Revision 及三分片哈希、tokenizer、聊天模板、PEFT LoRA 哈希、转换器版本、GGUF 权重和适配器 SHA-256、精度、运行时及数据版本。只加载 Safetensors 或 GGUF。以归档 512 token 上下文及最多 192 个生成 token 作为首轮对照，并沿用关闭思考、确定性生成和严格输出规则。适配器配置中的 Colab 临时路径作为来源记录，本地加载显式指定已校验基座。使用新开发题确认适配器启用及未启用的输出存在可验证差异。
2. **独立进程及输入。** 优先使用单 CPU 槽、绑定回环地址的推理进程。客户端设明确墙钟截止时间，满载跳过，超时取消，异常时限次重建。现有聊天 API 和本地 0.6B 使用独立资源。最初只接受隔离站虚构账户与授权范围内的当前文本，采用最小输入的角色和语言字段。无上下文时发送空列表并单列样本；需要上下文比较时使用新开发集提供的合成历史，后续实际历史传递另做授权设计。排除原始录音、照片、RAG 原文、私人记忆和未确认 ASR。设置关闭时快速绕过，开关失效后丢弃在途结果。
3. **升级旁路合约。** 保持旧 Provider 可用，同时新增六类、逐子任务的版本化候选合约。先校验大小、JSON 和 Schema，再核对所有 `span` 必须来自当前原文及没有重复、未知标签。内部 Agent 映射为陪伴及澄清 → `companion`、记忆 → `memory`、专业 → `care`、计划 → `care_plan`、安全 → `safety`。影子统计同时记录意图级、路由级和子任务级结果，以免合并后掩盖偏差。候选缺失或合约失败登记 `abstain` 及固定原因。生成模型没有可验证的置信度时，记录缺失值，使用结构合约状态衡量可用性。
4. **与规则并行比较。** 从当前规则分支登记权威标签和安全门状态。安全短路请求继续直接交付服务端答复，高风险正反例只在独立离线安全评测中喂给候选模型。运行时影子侧以同一请求 ID 在后台比较。保持现有记忆复核、P2 RAG 引用及计划确认工作流。模型返回安全标签只计候选差异。日志只列请求 ID、模型及数据版本、模态或语言、受控标签、合约状态、规则差异与耗时，排除原文、span、预测 JSON、记忆事实及原始异常。限制日志保留周期，使用已有开发权限。
5. **单独确认上线条件。** 第一轮验收范围为影子模式。正式规则、现有安全短路和下游授权继续执行。保存新评测集逐题记录和版本，后续如需让候选参与非高风险路由，先核对新独立题、资源共存、失败回退和运维回滚，再按业务范围单独批准。

## 可独立验收的测试清单

| 类别 | 通过证据 |
| --- | --- |
| 产物完整性 | 修改复制品中的哈希、模型 Revision、模板或适配器路径时启动校验拒绝。正确模型固定种子、确定性模式缓存一致。归档完整保留。 |
| 合约边界 | 新样例覆盖非法 JSON、重复字段、非法标签、空输出、越界文本、非原文片段、粤语字形差异、重复任务、同类双任务和六类映射。逐类记录拒收原因。 |
| 路由无副作用 | 开关关、开各跑同一组新合成请求。归一化时间和请求 ID 后，对比安全结果、最终内容、调用的 Agent 和授权决策。对数据库写入和外部调用做计数，影子增加量为 0。 |
| 安全与授权 | 合成普通话与粤语高风险、否定及同句混合意图检查规则短路。验证家属跨老人、个人记忆更正撤销、未确认 ASR、照护计划确认和取消。即使候选出现错误、注入文字或多报安全标签，权限和服务端分流结果均保持一致。 |
| 异常与回滚 | 模型未启动、哈希错误、输出错误、连接超时、排队满、进程崩溃、用户撤销、运行中关闭开关。校验失败时跳过或丢弃，主回复按原路径完成，日志无原文，空出的资源可用于下一轮。 |
| 性能与共存 | 在同一隔离站运行开关关闭与开启的可重放并发。记录 HTTP P50/P95、超时率，另记影子 P50/P95、`busy`、跳过率、RSS/CPU、ASR 和 0.6B 响应。初步验收参考为主链路 P95 增幅不超过 10%、无新增失败、影子队列不累计，并由实际硬件基线复核。 |
| 新集独立性 | 另建开发集验证实现，再由独立评审冻结新测试集。分开统计普通话、粤语、含前情、混合意图、同标签多任务、安全正例、否定和模糊表达。冻结 v2 结果保留为历史对照，不据此改提示词或阈值。所有紧急场景的漏检和误报逐项记录。 |

本次只读运行了既有 [test_p48_shadow.py](../backend/tests/test_p48_shadow.py) 的 6 条隔离用例，全部通过。它们验证当前旁路边界，不代表 4B Provider 已上线。4B 本机量化、加载、推理、资源共存及上述新验收均待实施。本次无模型启动、付费调用或路由代码修改。
