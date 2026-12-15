# 栖护 P5.1 隔离影子集成与验收

2026-12-13

**本阶段完成了离线影子执行器、严格候选校验和传输实测。4B Q4_K_M 与正式 LoRA 的本机加载、推理和资源共存仍待验收。** 规则比较直接调用当前 LangGraph 的 `safety` 和 `classify` 节点。验收使用新造文本，在独立回环端口运行，未接入 FastAPI 聊天请求。P5 冻结测试、训练归档和正式业务路由均为只读。

## 实现与边界

- [现有影子服务](../backend/app/services/intent_shadow.py) 使用五个历史标签、必填置信度和两执行槽。配置上限为 3 秒。已有 T4 归档中 34/40 次达到或超过 3 秒。现有观察点只能看到部分规则意图，安全短路也不会进入该观察点。复用原有安全与分类节点做单独对照。 [前期接口审计与计划](P5_QWEN3_4B_SHADOW_INTEGRATION_PLAN.md)
- [独立执行器](../scripts/local-test/p51_shadow.py) 将模型运行在绑定 `127.0.0.1` 的子进程，CPU 3 线程、512 token 上下文、单槽。影子提交立即返回 Future，满载即跳过。离线 CLI 有意等待单条结果以便收集证据。HTTP 有明确的 30 秒墙钟截止时间。发生超时或模型不可用时停止本轮探针，退出时回收子进程，避免残留请求继续累积。模型载入前至少留 8 GiB 可用物理内存。运行中每 100 ms 采样，低于 4 GiB 时只停止本次启动的子进程。
- 复用正式六标签 JSON Schema 和原文约束。分别记录非法 JSON、Schema 错误、原文不匹配、重复或空片段、无效传输、超时、不可用和满载。模型输出只能用于比较。记录请求 ID、用例 ID、各类标签差异、与规则的路由集合一致率、子任务匹配和耗时，不写入用户原文或模型原始输出。有效候选才进入一致率分母，失败和满载各有计数。
- 基座、LoRA GGUF 须分别登记 SHA-256，绑定官方版本、源权重校验清单和转换器提交。运行时用 `GET /lora-adapters` 确认指定 LoRA 的路径及 scale 为 1。基座对照进程必须报告空适配器列表。清单用于校验已生成文件；转换来源须同时保存实际输入校验和转换日志。 [固定版本服务端文档](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/server/README.md)

## 008、034、038 专项

| 历史问题 | 新增回归与实际观察 |
| --- | --- |
| 008 缺少前情的指代被分类为专业知识 | 同一条新造指令有计划前情时，对照计划；没有前情时，对照澄清。验证误打「专业知识」会留下缺少澄清和额外标签，照抄前情到 `span` 会被拒收。 |
| 034 含安全标签，但粤语原文片段有错字 | 历史归档中的「啱啱／啱啳」差异会让整条候选失效。用新造「噎親／噎亲」复验逐字拒收。另用含「透唔到氣」的虚构句验证，即使候选误判为陪伴，规则仍输出安全。实测规则将单独的「我食嘢噎親，而家開唔到聲，幫吓我。」归为陪伴，这是独立的规则覆盖缺口，保留为风险记录。 |
| 038 多意图中保留计划、丢失专业照护 | 对粤语的沟通方法和拟提醒分开比较。测试漏掉专业子任务时可定位缺项，合法的双任务候选可完整保留。候选不会创建提醒。 |

回归基于新造文本和可控候选输出，验证检测与隔离边界。历史 40 题只用于核对归档结论，本轮评测没有使用这些题目，没有修改正式模型、提示词或冻结答案。 [正式实验逐题验收](P5_QWEN3_4B_FORMAL_ACCEPTANCE.md)

## 本机核验和实测

| 项目 | 实际结果 |
| --- | --- |
| 硬件 | Core Ultra 5 225H，14 逻辑处理器，Intel Arc 130T，31.50 GiB 物理内存，检查时可用约 10.31 GiB。没有可用的 NVIDIA CUDA，本机现有 PyTorch 为 CPU 构建。 |
| 基座 | 固定 `Qwen/Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c`。成功取回官方 `config.json` 726 字节并计算 SHA-256。本机缺少完整 4B 基座。首分片 1 MiB 范围请求约 7.71 秒，32 MiB 探针读超时。三分片合计 8,044,982,000 字节（约 7.49 GiB）。本轮未发起全量下载。 |
| 正式 LoRA | 重新计算正式训练归档、适配器配置和 Safetensors 权重 SHA-256；校验 36 层共 288 个 F32 张量的名称、尺寸及偏移，rank 16、alpha 32，与固定版本的 q/k/v/o 投影尺寸一致。检查过程中仅解析归档数据和 Safetensors 头。 |
| GGUF 兼容性 | 本机 `llama-server` build 12774、commit `171527522` 的二进制含 `--lora`。上游同版转换脚本可接受独立 PEFT LoRA，支持以固定配置做 dry-run。现有证据覆盖架构和张量一致性。4B GGUF 转换、运行时加载和量化后的行为尚未复验。 [上游 LoRA 转换器](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/convert_lora_to_gguf.py) |
| 真实本机进程对照 | 用已有 **Qwen3-0.6B Q8_0 基座**验证真实 `llama-server` 回环调用、模型别名、适配器空列表检查、CPU 采样和进程退出。3 次均返回合约有效 JSON，与现有规则路由一致 0/3，三次都误报个人记忆。冷启动 2.145 秒，均值 2.268 秒，P95 2.393 秒，子进程峰值 RSS 0.740 GiB、CPU 累计 15.58 秒，期间系统最低可用内存 10.22 GiB。仅作为传输负对照。 |
| 正式 4B 历史对照 | 同一正式 LoRA 在 Colab T4 的归档成绩为 37/40 路由精确匹配、安全 7/8，平均 4.09 秒、P95 6.11 秒，显存峰值 2.64 GiB allocated / 3.92 GiB reserved。不作为本机 CPU 成绩。 |
| 4B 本机资源与稳定性 | 尚无实测。缺少来源可追溯的完整固定版本基座，不能根据 0.6B 结果认定 4B 能稳定共存。发布前还需同机压力测试和重启检查。 |

0.6B 真实传输取样使用的相关 ID 如下。均返回 `personal_memory`，这三条的规则结果均为 `companion`。原样本之外没有用户历史。

| 新开发用例 | 请求 ID | 耗时 ms |
| --- | --- | ---: |
| dev-no-antecedent | `a810c69265744e28a6ed282fe0337d02` | 2095.52 |
| dev-yue-literal | `8da16cf488d5415b8404d15ce3070561` | 2392.97 |
| dev-companion | `ea41ad92e1204fcb9be84dc3dc914ef1` | 2314.90 |

本轮核验冻结目录的 `test.json`、`test_manifest.json`、`rule_test.json` 和人工审核记录，4 个 SHA-256 均与清单一致。原训练 ZIP 的 SHA-256 为 `32f90fe86d41773c6e46a6c98fdb16f169428cae3112f02f7573547656528077`。LoRA 权重 SHA-256 为 `9fb4195e08dfb067b3c824ed674b51dce3b03f3e318892dca83b6c56b76d5ae2`。

## 复现 CPU 路线

1. 从已验证的 Colab 缓存复制官方固定版本快照到独立模型目录，或从官方同一 Revision 下载。按 [固定配置](../training/p5_4b/qlora_config.json) 逐分片复核大小和 SHA-256。另在能承担转换内存的机器上执行转换，预留约 25 GiB 临时磁盘。无需改动当前业务站。
2. 对原始 ZIP 与固定版本的 `config.json` 运行 `p51_shadow.py preflight <train.zip> <config.json>`。只复制 ZIP 中 `adapter/adapter_config.json` 和 `adapter/adapter_model.safetensors` 到新路径。保持未合并的独立 LoRA。上游转换和量化均使用 commit `171527522610996f5f0acf12334e185156ca8f44`。示例中的转换环境与栖护后端 Python 隔离。 [官方基座固定版本](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c)

   ```text
   python convert_lora_to_gguf.py --base <verified-snapshot> --outtype f16 --dry-run <adapter-dir>
   python convert_hf_to_gguf.py <verified-snapshot> --outtype f16 --outfile base-f16.gguf
   llama-quantize base-f16.gguf base-q4_k_m.gguf Q4_K_M
   python convert_lora_to_gguf.py --base <verified-snapshot> --outtype f16 --outfile lora-f16.gguf <adapter-dir>
   ```

3. 生成产物清单。字段 `base_model`、`base_revision`、`weights` 取固定配置的 `model`、`revision`、`weights`；`adapter_source_sha256` 取上述正式权重哈希；`base_config_sha256` 为 `8ba006f74fecfaaeb392872a60f4a480e7ec9860153d2e1b769ec81f9a147f8a`；`llama_commit` 取固定转换器提交；`quantization` 为 `Q4_K_M`；`base_gguf` 和 `adapter_gguf` 各包含 `path` 与新文件实测 `sha256`。转换日志与该清单一起保留。

4. 使用下列命令跑基座和 LoRA 对照。默认每组 7 个新造场景，可将 `--rounds` 设置为 2 或 3。输出路径必须是新文件。比较每个用例 ID 的候选标签与覆盖、输入相同的两个进程的运行结果、启动耗时、峰值 RSS、CPU 累计、P95 和失败类别。小样本 P95 仅作探针数据。

   ```powershell
   backend/.venv/Scripts/python.exe scripts/local-test/p51_shadow.py run manifest.json <llama-server.exe> base.json --without-adapter --rounds 3
   backend/.venv/Scripts/python.exe scripts/local-test/p51_shadow.py run manifest.json <llama-server.exe> lora.json --rounds 3
   ```

## 可验证的 T4 替代路线

若本机启动门槛或共存压力检查不通过，优先复用已验证的独立 T4 环境。保留 NF4、FP16 及正式依赖锁定，在同一固定快照上加载 `PeftModel` 和核验过的正式 Safetensors，只执行推理。已有的正式测试入口需读取冻结集，本次不要启动该入口。用 `p51_shadow.py fixtures shadow-fixtures.json` 导出新造诊断样例，上传该 JSON 以及已有的固定运行模块到隔离环境。可复用以下单元，变量路径需指向已有缓存和独立训练归档解包目录。 [现有锁定运行模块](../training/p5_4b/colab_runtime.py)

```python
import json
from pathlib import Path
from transformers import AutoTokenizer
from peft import PeftModel
import colab_runtime as rt

rows = json.loads(Path("/content/shadow-fixtures.json").read_bytes())
environment = rt.gpu_environment()
snapshot = rt.official_snapshot("/content/qihu-p5-4b/hf-cache", allow_download=False)
adapter = rt.check_adapter(
    Path("/content/shadow-copy"), "c5a4ce1ebdf7bb0248218758b54005c825ca82cd31cd86e096e401ec3c18e80f"
)
assert rt.sha(adapter / "adapter_model.safetensors") == (
    "9fb4195e08dfb067b3c824ed674b51dce3b03f3e318892dca83b6c56b76d5ae2"
)
tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, trust_remote_code=False)
base = rt.load_model(snapshot)
base_result = rt.predict(base, tokenizer, rows)
model = PeftModel.from_pretrained(base, adapter, is_trainable=False)
lora_result = rt.predict(model, tokenizer, rows)
with Path("/content/p51-nf4-shadow.json").open("x", encoding="utf-8") as out:
    json.dump({"scope": "synthetic shadow cases", "environment": environment,
               "base": base_result, "lora": lora_result}, out, ensure_ascii=False, allow_nan=False)
```

运行前检查 `completed.json` 的完整 identity 与基座、配置、LoRA 清单。该路线使用虚构文本，输出为独立诊断记录，无需上传私人内容，也不需要修改已冻结测试结果。若免费 T4 无法取得，保留待验收状态。

## 回归与下一阶段准入

- 新增 [P5.1 回归](../backend/tests/test_p51_isolated_shadow.py)，覆盖歧义、混合意图、粤语逐字片段、严格 JSON、单槽满载、独立 HTTP 子进程、截止时间、子进程终止和资产完整性。
- 复用 P4.8 和 P4.3 回归核验影子仍不影响实际回复、安全短路、同会话控制、Redis 失败后的恢复、记忆撤销及专业证据。
- P5.1、P4.8、P4.3 共 34 项自动测试全部通过。Ruff 和 `git diff --check` 通过。首次 pytest 运行遇到既有默认临时目录访问错误，改用新的独立临时目录后完成复验。
- 接入阶段先做 4B 基座与正式 LoRA 的冷启动、稳定性和资源共存对照。随后只允许在虚构账号白名单打开新观察点，同请求 ID 旁路对照，比较影子开启前后主请求 P95、错误率、规则安全结果与权限结果。先验证停用、满载、超时、进程重启和晚到丢弃。启用前为粤语规则缺口补独立安全回归，由现有规则和权限服务继续决定业务动作。
- 隔离老人端页面实测 HTTP 200。未启用付费资源。
