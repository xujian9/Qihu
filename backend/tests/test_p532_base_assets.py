from hashlib import sha256
from time import monotonic

import httpx
import pytest
from test_p51_isolated_shadow import shadow

# isort: split
import p532_base_assets as assets

# The shadow test establishes the local-test import path for the isolated tools.
assert shadow.CONFIG["revision"] == assets.CONFIG["revision"]


def test_resumes_at_exact_offset_and_promotes_only_verified_shard(tmp_path):
    content = b"the-checksummed-model"
    name = "fixture.safetensors"
    weights = {name: (len(content), sha256(content).hexdigest())}
    partial = tmp_path / f"{name}.part"
    partial.write_bytes(content[:4])
    offsets = []

    def respond(request):
        assert assets.CONFIG["revision"] in request.url.path
        start, end = map(int, request.headers["Range"].removeprefix("bytes=").split("-"))
        offsets.append(start)
        return httpx.Response(206, headers={"Content-Range": f"bytes {start}-{end}/{len(content)}"},
                              stream=httpx.ByteStream(content[start:end + 1]))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        item = assets.probe(tmp_path, weights)[name]
        assets.resume_shard(client, tmp_path, name, item, monotonic() + 5, chunk_bytes=8)
    assert offsets == list(range(4, len(content), 8))
    assert assets.probe(tmp_path, weights)[name]["status"] == "verified"
    assert not partial.exists()


@pytest.mark.parametrize(("wrong_range", "payload"), [
    (True, b"valid-segment"),
    (False, b"short"),
])
def test_bad_http_segment_keeps_existing_prefix(tmp_path, wrong_range, payload):
    name = "fixture.safetensors"
    partial = tmp_path / f"{name}.part"
    partial.write_bytes(b"x")
    size = 14
    item = {"status": "partial", "bytes": 1, "expected_bytes": size, "expected_sha256": "0" * 64}

    def respond(_):
        ranges = "bytes 0-12/14" if wrong_range else "bytes 1-13/14"
        return httpx.Response(206, headers={"Content-Range": ranges}, stream=httpx.ByteStream(payload))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client, pytest.raises(ValueError):
        assets.resume_shard(client, tmp_path, name, item, monotonic() + 5)
    assert partial.read_bytes() == b"x"
    assert not (tmp_path / name).exists()


def test_full_size_wrong_hash_is_preserved_without_promotion(tmp_path):
    name = "fixture.safetensors"
    partial = tmp_path / f"{name}.part"
    partial.write_bytes(b"bad")
    item = {"status": "partial", "bytes": 3, "expected_bytes": 3, "expected_sha256": sha256(b"yes").hexdigest()}
    with pytest.raises(ValueError, match="SHA-256"):
        assets.resume_shard(None, tmp_path, name, item, monotonic() + 5)
    assert partial.read_bytes() == b"bad"
    assert not (tmp_path / name).exists()


def test_modelscope_preflight_rejects_a_single_digest_mismatch():
    rows = [{"Name": name, "Size": size, "Sha256": digest}
            for name, (size, digest) in assets.CONFIG["weights"].items()]

    def respond(request):
        assert request.url.host == "modelscope.cn"
        assert request.url.params["Revision"] == assets.MODELSCOPE_REVISION
        return httpx.Response(200, json={"Data": {"Files": rows}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assets.verify_modelscope(client)
        rows[0]["Sha256"] = "0" * 64
        with pytest.raises(ValueError, match="权重清单"):
            assets.verify_modelscope(client)
