"""Resume the three official Qwen3-4B shards using checked byte ranges."""

import argparse
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic

import httpx

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "training/p5_4b/qlora_config.json").read_bytes())
CHUNK_BYTES = 8 * 1024 * 1024
MODELSCOPE_REVISION = "8cd0101f70cac4f1efcebc979faf483558e39297"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def probe(directory, weights=None):
    weights = CONFIG["weights"] if weights is None else weights
    result = {}
    for name, (size, expected_sha) in weights.items():
        target = directory / name
        partial = directory / f"{name}.part"
        if target.is_file():
            length = target.stat().st_size
            valid = length == size and digest(target) == expected_sha
            state = "verified" if valid else "invalid_existing"
        else:
            length = partial.stat().st_size if partial.is_file() else 0
            state = "oversize_partial" if length > size else "partial" if length else "missing"
        result[name] = {"status": state, "bytes": length, "expected_bytes": size, "expected_sha256": expected_sha}
    return result


def weight_url(name, upstream):
    if upstream == "modelscope":
        return f"https://modelscope.cn/models/{CONFIG['model']}/resolve/{MODELSCOPE_REVISION}/{name}"
    return f"https://huggingface.co/{CONFIG['model']}/resolve/{CONFIG['revision']}/{name}?download=true"


def verify_modelscope(client):
    response = client.get(f"https://modelscope.cn/api/v1/models/{CONFIG['model']}/repo/files",
                          params={"Revision": MODELSCOPE_REVISION, "Recursive": "true"})
    response.raise_for_status()
    rows = response.json()["Data"]["Files"]
    expected = CONFIG["weights"]
    observed = {row["Name"]: [row["Size"], row["Sha256"]] for row in rows if row["Name"] in expected}
    if observed != expected:
        raise ValueError("ModelScope 固定提交的权重清单与 Hugging Face 的锁定摘要不匹配")


def resume_shard(client, directory, name, item, deadline, chunk_bytes=CHUNK_BYTES, upstream="huggingface"):
    target, partial = directory / name, directory / f"{name}.part"
    if item["status"] == "verified":
        return
    if item["status"] not in {"partial", "missing"}:
        raise ValueError("已存在的文件不符合清单，原文件已保留")
    size = item["expected_bytes"]
    start = item["bytes"]
    url = weight_url(name, upstream)
    while start < size:
        if monotonic() >= deadline:
            raise TimeoutError("本轮续传预算结束")
        end = min(size, start + chunk_bytes) - 1
        with client.stream("GET", url, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}) as r:
            r.raise_for_status()
            if (r.status_code != 206 or r.headers.get("Content-Range") != f"bytes {start}-{end}/{size}"
                    or r.headers.get("Content-Encoding", "identity") != "identity"):
                raise ValueError("服务器返回的范围或编码不匹配")
            data = bytearray()
            for chunk in r.iter_raw(65536):
                if monotonic() >= deadline:
                    raise TimeoutError("本轮续传预算结束")
                data.extend(chunk)
                if len(data) > end - start + 1:
                    raise ValueError("分段响应超过预期")
            if len(data) != end - start + 1:
                raise ValueError("分段响应不完整")
        with partial.open("ab") as handle:
            if handle.tell() != start:
                raise ValueError("残件在运行期间被修改")
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        start = end + 1
    if digest(partial) != item["expected_sha256"]:
        raise ValueError("完整分片的 SHA-256 不符，残件已保留")
    os.link(partial, target)
    partial.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--upstream", choices=("huggingface", "modelscope"), default="huggingface")
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--chunk-mib", type=int, choices=(4, 8, 16, 32), default=8)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds 必须大于零")
    statuses = probe(args.directory)
    if args.resume:
        args.directory.mkdir(parents=True, exist_ok=True)
        lock = args.directory / ".p532-download.lock"
        with lock.open("x") as lease:
            lease.write(f"{os.getpid()}\n")
        interrupted = {}
        deadline = monotonic() + args.seconds
        try:
            with httpx.Client(follow_redirects=True, timeout=18, headers={"User-Agent": "qihu-p532"}) as c:
                if args.upstream == "modelscope":
                    verify_modelscope(c)

                def transfer(name, item):
                    try:
                        resume_shard(c, args.directory, name, item, deadline, args.chunk_mib * 2**20, args.upstream)
                    except (httpx.HTTPError, TimeoutError, ValueError, OSError) as exc:
                        return name, type(exc).__name__
                    return name, None

                with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                    pending = [pool.submit(transfer, name, item) for name, item in statuses.items()]
                    interrupted = {name: error for name, error in (work.result() for work in pending) if error}
        finally:
            lock.unlink()
        statuses = probe(args.directory)
        if interrupted:
            print(json.dumps({"interruptions": interrupted}, ensure_ascii=False))
    print(json.dumps({"revision": CONFIG["revision"], "files": statuses}, ensure_ascii=False, indent=2))
    if any(item["status"] != "verified" for item in statuses.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
