# P5.0 Qwen 模型选型

2026-11-27

**首选官方后训练版 `Qwen/Qwen3-0.6B`。** 它采用纯文本接口、支持中文，可关闭思考模式。中文照护路由只需输出短标签，先验证小模型能否在规则缺口上提供收益。固定初选修订为 `c1899de289a04d12100db370d81485cdf75e47ca`。

## 候选比较

官方卡标称规模采用仓库口径，权重元数据采用 Hugging Face API 发布的 safetensors 统计，两者分开列出。文件大小是官方仓库权重文件合计，单位十进制 GB。调研仅访问模型卡和文件元数据。

| 模型 | 标称规模 / 权重元数据 | BF16 类权重文件 | 中文与任务适配 | LoRA / QLoRA 与本机部署 |
| --- | --- | ---: | --- | --- |
| Qwen3-0.6B | 0.6B / 0.752B | 1.50 GB | 中文文本、短标签输出，项目专用能力待基线评测 | 纯文本 LoRA 路径最简单。首选 CPU FP32，CUDA 4-bit 方案需其他已验证设备。CPU 短上下文推理规划余量 2–4 GiB |
| Qwen3-1.7B | 1.7B / 2.032B | 4.06 GB | 同一文本架构，中文能力的下一档对照 | 用同一 LoRA 方案较容易比较。推荐在借用的 12 GiB 级 CUDA GPU 上验证 QLoRA，CPU 仅作慢速推理候选。低比特短上下文推理规划余量 3–6 GiB |
| Qwen3-4B-Instruct-2507 | 4B / 4.022B | 8.04 GB | 官方非思考指令版，官方公开中文通识成绩更强，本项目尚无实测 | 文本 LoRA 可用，有条件再做 QLoRA，建议 16 GiB 级训练环境。低比特短上下文推理规划余量 4–8 GiB |
| Qwen3.5-0.8B | 语言部分 0.8B / 全仓 0.873B | 1.75 GB | 官方支持中文，含视觉编码器。可作为下一轮文本对照 | LoRA/QLoRA 要验证混合架构的目标层与量化后端。部署需验证图文模板以纯文本工作。低比特短上下文推理规划余量 3–5 GiB |
| Qwen3.5-2B | 语言部分 2B / 全仓 2.274B | 4.55 GB | 官方通识及中文公开成绩高于同系列 0.8B，需另测项目路由 | 模型加载、适配器和推理栈验证工作较多。低比特短上下文推理规划余量 4–7 GiB |

内存是少量并发、短上下文的**规划范围**，包括运行时余量，未作实测。发布方通用基准无法替代照护路由评测。四种更大的候选为对照选项，首轮只需要一个基座。 [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) · [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B/tree/70d244cc86ccca08cf5af4e1e306ecf908b1ad5e) · [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554) · [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B/tree/2fc06364715b967f1860aea9cf38778875588b17) · [Qwen3.5-2B 与发布方基准](https://huggingface.co/Qwen/Qwen3.5-2B)

五个仓库的模型卡及 API 元数据均标示 Apache-2.0，允许遵守许可条款的修改和本地微调。分发时保留许可证、版权与适用的 NOTICE，标注修改。模型许可与训练语料许可分别审核。 [Apache-2.0 正文](https://www.apache.org/licenses/LICENSE-2.0)

## FastAPI 兼容性

现有 `OpenAICompatibleText` 访问 `{base_url}/chat/completions`，接受 HTTPS，或同网络命名空间下的 loopback HTTP。无证据时返回普通文本，有证据时解析 `{"evidence_ids":[...]}`，并拒绝未知 ID。文本模型与本地 OpenAI 兼容服务在传输层相接，需实际核对聊天模板、关闭思考模式、JSON 模式、超时和错误返回。当 FastAPI 运行在容器内，容器的 `127.0.0.1` 指向其自身。

首批路由模型输出短标签，不改现有聊天和选证输出契约。先做离线评测。若后续部署，可共享现有 OpenAI 兼容 HTTP 客户端，并在隔离分支用独立标签解析器处理建议。后端安全分流及实际工具调用继续由原代码控制。候选本地服务可用 llama.cpp；PEFT 适配器可先在 Transformers 中实测，再按兼容性选择合并或转换 GGUF。部署切换前要用同一冻结集复验转换结果。 [现有 Provider 源码](backend/app/services/companion_text.py) · [llama.cpp 本地服务契约](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
