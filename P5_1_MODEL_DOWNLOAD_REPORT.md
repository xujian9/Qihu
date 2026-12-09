# P5.1 官方模型下载

2026-11-28

固定修订为 `c1899de289a04d12100db370d81485cdf75e47ca`。目标目录为 `D:\Projects\ML\qihu-p51\Qwen3-0.6B-c1899de`。下载前可用空间约 384.21 GiB。Windows 将当前 WLAN 标记为 `Unrestricted`，未报告漫游或限额告警。

使用已有 Hugging Face Hub 1.32.0 客户端，明确指定官方 HTTPS 入口、固定修订、九文件白名单及匿名访问。权重传输曾出现连接提前结束，客户端从同一官方修订续传。

| 文件 | 字节数 | 状态 |
| --- | ---: | --- |
| `LICENSE` | 11,343 | 已校验 |
| `README.md` 模型卡 | 13,965 | 已校验 |
| `config.json` | 726 | 已校验 |
| `generation_config.json` | 239 | 已校验 |
| `merges.txt` | 1,671,853 | 已校验 |
| `model.safetensors` | 1,503,300,328（官方预期） | 续传中 |
| `tokenizer.json` | 11,422,654 | 已校验 |
| `tokenizer_config.json` | 9,732 | 已校验 |
| `vocab.json` | 2,776,833 | 已校验 |

预期文件合计 1,519,207,673 字节。文件大小不含网络协议开销、续传请求及客户端缓存元数据。

[官方固定修订](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) · [官方客户端接口](https://huggingface.co/docs/huggingface_hub/package_reference/file_download)
