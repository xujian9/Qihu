# P5.0 Qwen 训练硬件检查

2026-11-27 · 本机只读检查

**本机可尝试 Qwen3-0.6B 的小规模 CPU LoRA。尚未验证完整训练。** 当前已安装的 PyTorch 只能使用 CPU。机器没有检测到 NVIDIA CUDA GPU，Intel 核显的 XPU 训练路径需要另行验证。

| 项目 | 实测 |
| --- | --- |
| CPU | Intel Core Ultra 5 225H，14 核、14 线程 |
| GPU 与驱动 | Intel Arc 130T 集成显卡，驱动 32.0.101.8243，WDDM 3.2 |
| GPU 内存 | DXDiag 报告专用 128 MB、共享 18,384 MB。WMI 报告 AdapterRAM 2,048 MiB，驱动名称带有「16GB」。三项口径不同，CUDA 预算按无独立 GPU 计算 |
| Windows 内存 | 系统可见 31.50 GiB，检查时可用 14.29 GiB |
| Windows | Windows 11 家庭版中文，Build 26200 |
| Windows 磁盘 | C 盘剩余 193.58 GiB，D 盘剩余 384.21 GiB |
| WSL | WSL 2.7.3.0，Ubuntu 26.04 LTS，Linux 6.6.114.1。WSL 可见 15 GiB 内存，可用约 14 GiB，交换空间 4 GiB |
| WSL 磁盘 | 根文件系统显示可用 938 GiB，为虚拟文件系统内的空间读数。实际可写容量还取决于 VHD 所在宿主盘。项目 D 盘通过 `/mnt/d` 可见 |
| CUDA | Windows 无 `nvidia-smi`、`nvcc` 或标准 CUDA Toolkit 目录。WSL 无 `nvcc`、`/usr/lib/wsl/lib/nvidia-smi`，未发现标准 CUDA 安装目录。`/dev/dxg` 存在 |

Intel 官方规格确认 225H 集成 Arc 130T。共享内存和系统 RAM 共用，能用于训练的容量取决于驱动、其他进程及运行时。WSL 中的 `/dev/dxg` 表示设备虚拟化接口可见，当前没有 PyTorch XPU 构建可验证训练。 [Intel 225H 规格](https://www.intel.com/content/www/us/en/products/sku/241749/intel-core-ultra-5-processor-225h-18m-cache-up-to-4-90-ghz/specifications.html) · [PyTorch Intel GPU 指南](https://docs.pytorch.org/docs/stable/notes/get_start_xpu.html)

## 实际 Python 环境

| 环境 | 已有组件 | 缺失或未验证 |
| --- | --- | --- |
| Windows 全局 Python 3.13.12 | PyTorch 2.14.0、torchvision 0.29.0、Transformers 5.19.0、Accelerate 1.15.0、safetensors 0.8.0 | PEFT、TRL、Datasets、bitsandbytes 缺失。`torch.cuda.is_available()` 和 `torch.xpu.is_available()` 均为 `False`，`torch.version.cuda` 为 `None` |
| 项目 FastAPI `backend/.venv`，Python 3.13.12 | ONNX Runtime 1.32.0，供现有检索使用 | 未安装 PyTorch、Transformers、PEFT、TRL、Accelerate、Datasets、bitsandbytes、safetensors |
| WSL 系统 Python 3.14.4 | Python 运行环境 | 被检查的 PyTorch 和训练依赖均未安装 |

## 可行性

- **CPU LoRA 优先。** P5.1 获批后在独立 Python 3.13 环境验证 Qwen3-0.6B，目标自由内存至少 12 GiB，D 盘预留 15 GiB。先测少步前反向、峰值内存、checkpoint 保存和恢复，再决定是否跑完整小样本。
- **Intel XPU 可作为加速候选。** 官方文档覆盖 Arrow Lake-H 系列并提供 XPU 构建，bitsandbytes 也提供 XPU 后端。本机需逐项验证 PyTorch XPU 枚举、FP32/BF16 前反向、PEFT 保存恢复，再评估 4-bit 内核。GPU 共享内存无法作为申报 16 GiB CUDA 显存的依据。 [PyTorch Intel GPU 指南](https://docs.pytorch.org/docs/stable/notes/get_start_xpu.html) · [bitsandbytes 设备支持](https://huggingface.co/docs/bitsandbytes/v0.50.2/en/installation)
- **CUDA QLoRA 在本机当前配置不可用。** 本轮没有安装依赖、下载权重、运行前反向或购买资源。CPU 试验先行，只有实测吞吐不适合项目进度，且规则基线确有可改善缺口时，才考虑借用 12–16 GiB 的 NVIDIA 显卡。
