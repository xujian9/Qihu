import importlib.metadata
import importlib.util
import json
import hashlib
import math
import os
import random
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4


SYSTEM = ('你是照护意图分类器。只输出JSON对象，键为intents，值为标签数组。'
          '标签为companion、family_memory、care_info、urgent_help、unknown。'
          '同时查询个人记忆和专业照护时依次保留family_memory与care_info。'
          '出现紧急求助时输出urgent_help，其他无法判断的请求输出unknown。')
GIB = 1024**3
CHECKPOINT_FILES = {'adapter_config.json', 'adapter_model.safetensors', 'training_state.pt', 'progress.json'}


def file_sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, data):
    temporary = path.with_name(f'.{path.name}.{uuid4().hex}.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_data_tools():
    config_path = INPUT_DIR / 'P5_4_TRAINING_CONFIG.json'
    tool_path = INPUT_DIR / 'P5_4_VALIDATION.py'
    require(file_sha(config_path) == CONFIG_SHA256, '训练配置与 Notebook 的固定哈希不匹配。')
    require(file_sha(tool_path) == VALIDATION_SHA256, '评估脚本与 Notebook 的固定哈希不匹配。')
    spec = importlib.util.spec_from_file_location('qihu_p54_validation', tool_path)
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    cfg = read_json(config_path)
    require(cfg['data_sha256'] == {k: v[1] for k, v in validator.LOCKED.items()}, '数据锁定配置不一致。')
    data = validator.read_data(INPUT_DIR)
    flags = validator.b_flags(INPUT_DIR / 'P5_3_LABEL_DISAGREEMENTS.csv', data, cfg['disagreements_sha256'])
    return cfg, validator, data, flags


def model_snapshot(cfg):
    manifest = MODEL_MANIFEST
    require((cfg['model'], cfg['revision'], cfg['model_sha256']) == (manifest['model'], manifest['revision'],
            manifest['files']['model.safetensors']['sha256']), '模型锁定配置不一致。')
    paths = manifest['files']
    if ALLOW_OFFICIAL_MODEL_DOWNLOAD and any(not (MODEL_DIR / name).is_file() for name in paths):
        from huggingface_hub import snapshot_download

        snapshot_download(repo_id=cfg['model'], revision=cfg['revision'], allow_patterns=list(paths), local_dir=str(MODEL_DIR), token=False)
    for name, expected in paths.items():
        path = MODEL_DIR / name
        require(path.is_file() and path.stat().st_size == expected['bytes'], f'官方文件缺失或长度不符 {name}')
        if 'sha256' in expected:
            actual, locked = file_sha(path), expected['sha256']
        else:
            prefix = f"blob {expected['bytes']}\0".encode()
            actual = hashlib.sha1(prefix + path.read_bytes(), usedforsecurity=False).hexdigest()
            locked = expected['git_blob']
        require(actual == locked, f'官方文件哈希不符 {name}')
    metadata = read_json(MODEL_DIR / 'config.json')
    require(metadata['model_type'] == 'qwen3' and 'Qwen3ForCausalLM' in metadata['architectures'], '基座架构不符。')


def encode(tokenizer, row, cfg):
    user = {'role': row['role'], 'question': row['input'], 'history': row['history_turns']}
    prompt = tokenizer.apply_chat_template(
        [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': json.dumps(user, ensure_ascii=False)}],
        tokenize=False, add_generation_prompt=True, enable_thinking=False,
    )
    prefix = tokenizer.encode(prompt, add_special_tokens=False)
    target = tokenizer.encode(json.dumps({'intents': row['intents']}, separators=(',', ':')), add_special_tokens=False)
    target.append(tokenizer.eos_token_id)
    require(prefix and target[-1] is not None and len(prefix) + len(target) <= cfg['max_train_tokens'],
            f"样本或监督长度异常 {row['sample_id']}")
    return prefix, target


def preflight():
    cfg, validator, data, flags = load_data_tools()
    actual = {package: importlib.metadata.version(package) for package in cfg['packages']}
    require(actual == cfg['packages'], f'当前依赖与已验证锁定版本不匹配。实际 {actual}')
    try:
        torchao = importlib.metadata.version('torchao')
    except importlib.metadata.PackageNotFoundError:
        torchao = None
    if torchao:
        from packaging.version import Version

        require(Version(torchao) >= Version('0.16.0'), f'torchao {torchao} 与已知 PEFT 路线不兼容。')
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    import torch

    require(torch.cuda.is_available() and torch.version.cuda == cfg['cuda'], '锁定的 CUDA 环境不可用。')
    gpu = torch.cuda.get_device_name(0)
    capability = torch.cuda.get_device_capability(0)
    require('T4' in gpu and capability == (7, 5), '当前配置只接受 Tesla T4。')
    require(torch.cuda.mem_get_info(0)[0] / GIB >= cfg['minimum_free_gpu_gib'], '空闲显存不足。')
    model_snapshot(cfg)
    os.environ['HF_HUB_OFFLINE'] = os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True, trust_remote_code=False)
    tokens = {row['sample_id']: encode(tokenizer, row, cfg) for rows in data.values() for row in rows}
    return dict(cfg=cfg, validator=validator, data=data, flags=flags, torch=torch, tokenizer=tokenizer,
                peft=(LoraConfig, PeftModel, get_peft_model), base_class=AutoModelForCausalLM, tokens=tokens,
                max_tokens=max(len(a)+len(b) for a, b in tokens.values()), gpu=gpu, capability=list(capability),
                packages=actual, torchao=torchao, python='.'.join(map(str, sys.version_info[:3])))


def schedule_factor(current, total, warmup):
    if current < warmup:
        return (current + 1) / max(1, warmup)
    return max(0.0, (total-current) / max(1, total-warmup))


def epoch_order(size, seed, epoch):
    indices = list(range(size))
    random.Random(seed + epoch).shuffle(indices)
    return indices


def batch_indices(step, size, accumulation, seed):
    epoch, batch = divmod(step, size // accumulation)
    offset = batch * accumulation
    return epoch_order(size, seed, epoch)[offset:offset + accumulation]


def verified_checkpoint(path, signature):
    commit = read_json(path / 'commit.json')
    require(commit['signature'] == signature and set(commit['files']) == CHECKPOINT_FILES, '断点运行签名不一致。')
    require(all(file_sha(path / name) == value for name, value in commit['files'].items()), '断点文件哈希不一致。')
    progress = read_json(path / 'progress.json')
    require(path.name == f"step-{progress['step']:04}" and commit['step'] == progress['step'], '断点步号不一致。')
    for name, sha in progress['evaluations'].items():
        step = name.removeprefix('evaluation-').removesuffix('.json')
        require(len(step) == 4 and step.isascii() and step.isdigit() and name == f'evaluation-{step}.json'
                and int(step) <= progress['step'], '非法验证记录文件名。')
        require(file_sha(path.parent / name) == sha, '验证记录与检查点不匹配。')
    return progress


def checkpoints(directory):
    return sorted(path for path in directory.glob('step-[0-9][0-9][0-9][0-9]') if (path / 'commit.json').is_file())


def commit_checkpoint(directory, signature, progress, model, optimizer_state, torch):
    step = progress['step']
    staging = directory / f'.step-{step:04}-{uuid4().hex}.partial'
    staging.mkdir()
    final = directory / f'step-{step:04}'
    if final.exists():
        require(not (final / 'commit.json').exists(), '完整检查点已存在。')
        final.rename(directory / f'.incomplete-{step:04}-{uuid4().hex}')
    model.save_pretrained(staging, safe_serialization=True)
    require((staging / 'adapter_model.safetensors').is_file(), 'LoRA 权重未正确保存。')
    torch.save(optimizer_state, staging / 'training_state.pt')
    write_json(staging / 'progress.json', progress)
    hashes = {name: file_sha(staging / name) for name in CHECKPOINT_FILES}
    staging.rename(final)
    require(all(file_sha(final / name) == sha for name, sha in hashes.items()), '持久化检查点回读失败。')
    write_json(final / 'commit.json', {'step': step, 'signature': signature, 'files': hashes})
    return final


def loss_and_target(model, torch, tokens):
    prefix, target = tokens
    ids = torch.tensor([prefix + target], device='cuda')
    gold = torch.tensor(target, device='cuda')
    with torch.autocast('cuda', dtype=torch.float16):
        logits = model(input_ids=ids, logits_to_keep=len(target)+1, use_cache=False).logits[0, :-1]
    require(logits.shape[0] == len(target), '监督位置和目标长度不一致。')
    return torch.nn.functional.cross_entropy(logits.float(), gold, reduction='sum'), len(target)


def evaluate(model, prepared, rows):
    torch, cfg, tokens = (prepared[key] for key in ('torch', 'cfg', 'tokens'))
    tokenizer = prepared['tokenizer']
    model.eval()
    predictions, summed, token_count = {}, 0.0, 0
    try:
        with torch.inference_mode():
            for row in rows:
                key = row['sample_id']
                loss, count = loss_and_target(model, torch, tokens[key])
                summed += loss.item()
                token_count += count
                ids = torch.tensor([tokens[key][0]], device='cuda')
                with torch.autocast('cuda', dtype=torch.float16):
                    completion = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), do_sample=False,
                                                eos_token_id=tokenizer.eos_token_id, pad_token_id=tokenizer.eos_token_id,
                                                max_new_tokens=cfg['max_new_tokens'], use_cache=True)
                predictions[key] = tokenizer.decode(completion[0, ids.shape[1]:], skip_special_tokens=True).strip()
    finally:
        model.train()
    return {'n': len(rows), 'loss': summed/token_count, 'target_tokens': token_count,
            'metrics': prepared['validator'].assess_partition(rows, predictions, prepared['flags']), 'predictions': predictions}


def export_result(directory, signature, progress, run_spec):
    best = progress['selection']['best']
    files = {'run-spec.json': directory/'run-spec.json'}
    files.update({name: directory/name for name in progress['evaluations']})
    latest = directory / f"step-{progress['step']:04}"
    verified_checkpoint(latest, signature)
    files['final_progress.json'] = latest / 'progress.json'
    for label, step in [('last', progress['step']), ('best_candidate', best['step'] if best else None)]:
        if step is not None:
            folder = directory / f'step-{step:04}'
            verified_checkpoint(folder, signature)
            for name in ('adapter_model.safetensors', 'adapter_config.json'):
                files[f'{label}/{name}'] = folder/name
    result = directory/'result.json'
    write_json(result, {'steps': progress['step'], 'stop_early': progress['selection']['stop'], 'best': best,
                        'scope': 'engineering_experiment', 'human_review': run_spec['human_review'],
                        'frozen_test_used': False, 'finished_at': datetime.now(timezone.utc).isoformat()})
    files['result.json'] = result
    temporary = directory/f'.results-{uuid4().hex}.zip'
    with zipfile.ZipFile(temporary, 'x', zipfile.ZIP_DEFLATED) as z:
        for name, path in sorted(files.items()):
            z.write(path, name)
        z.writestr('SHA256SUMS', ''.join(f'{file_sha(path)}  {name}\n' for name, path in sorted(files.items())))
    with zipfile.ZipFile(temporary) as z:
        require(z.testzip() is None and all(hashlib.sha256(z.read(name)).hexdigest() == file_sha(path)
                for name, path in files.items()), '结果 ZIP 回读失败。')
    temporary.replace(directory/'result.zip')
    print('结果已保存在', directory/'result.zip', 'SHA-256', file_sha(directory/'result.zip'))


def train(prepared):
    require(TRAIN_APPROVED is True, '正式规模训练未确认。')
    require(Path('/content/drive').is_mount(), '未检测到已挂载的 Google Drive。')
    drive_root = Path('/content/drive/MyDrive').resolve()
    require(DRIVE_RUN.resolve().is_relative_to(drive_root) and DRIVE_RUN.resolve() != drive_root,
            '检查点必须位于私有 Drive 子目录。')
    cfg, torch, validator = (prepared[key] for key in ('cfg', 'torch', 'validator'))
    train_rows, val_rows = (prepared['data'][key] for key in ('train', 'validation'))
    probe = validator.train_probe(train_rows, cfg['train_probe_seed'])
    accumulation = cfg['gradient_accumulation']
    require(cfg['micro_batch'] == 1 and len(train_rows) % accumulation == 0, '批次配置不一致。')
    total = cfg['epochs'] * len(train_rows) // accumulation
    warmup = math.ceil(cfg['warmup_ratio'] * total)
    run_spec = {'config_sha256': CONFIG_SHA256, 'validation_sha256': VALIDATION_SHA256, 'revision': cfg['revision'],
                'runtime_code_sha256': RUNTIME_SHA256, 'model_sha256': cfg['model_sha256'], 'data_sha256': cfg['data_sha256'],
                'disagreements_sha256': cfg['disagreements_sha256'], 'human_review': cfg['human_review'],
                'seed': cfg['seed'], 'train_probe_ids': [row['sample_id'] for row in probe],
                'environment': {key: prepared[key] for key in ('gpu','capability','packages','torchao','python')}, 'total_steps': total}
    signature = hashlib.sha256(json.dumps(run_spec, sort_keys=True).encode()).hexdigest()
    spec_path = DRIVE_RUN / 'run-spec.json'
    available = []
    if RESUME:
        require(read_json(spec_path) == run_spec, '恢复配置、运行环境或数据已改变。')
        available = checkpoints(DRIVE_RUN)
        if not available:
            require(not any(DRIVE_RUN.glob('step-*/commit.json')), '无法定位已提交的检查点。')
    else:
        require(not DRIVE_RUN.exists() or not any(DRIVE_RUN.iterdir()), '目录非空，请使用新目录或显式恢复。')
        DRIVE_RUN.mkdir(parents=True, exist_ok=True)
        write_json(spec_path, run_spec)
    lock = Path('/content') / f'.p54-{hashlib.sha256(str(DRIVE_RUN).encode()).hexdigest()[:16]}.lock'
    with lock.open('x', encoding='utf-8') as f:
        f.write(str(os.getpid()))
    try:
        train_run(prepared, run_spec, signature, available[-1] if available else None, train_rows, val_rows, probe, total, warmup)
    except BaseException as exc:
        write_json(DRIVE_RUN / f'failure-{uuid4().hex[:8]}.json', {'error_type': type(exc).__name__, 'message': str(exc)[:1000]})
        raise
    finally:
        lock.unlink(missing_ok=True)


def train_run(p, run_spec, signature, checkpoint, train_rows, val_rows, probe, total, warmup):
    torch, cfg, validator = (p[key] for key in ('torch', 'cfg', 'validator'))
    LoraConfig, PeftModel, get_peft_model = p['peft']
    progress = (verified_checkpoint(checkpoint, signature) if checkpoint else
                {'step': 0, 'selection': None, 'updates': [], 'evaluations': {}})
    if checkpoint and (progress['step'] == total or progress['selection']['stop']):
        export_result(DRIVE_RUN, signature, progress, run_spec)
        return
    torch.manual_seed(cfg['seed'])
    random.seed(cfg['seed'])
    base = p['base_class'].from_pretrained(str(MODEL_DIR), dtype=torch.float16, attn_implementation='eager',
                                          use_safetensors=True, local_files_only=True, trust_remote_code=False).to('cuda')
    base.config.use_cache = False
    base.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})
    new_adapter = LoraConfig(task_type='CAUSAL_LM', bias='none', **cfg['lora'])
    model = (PeftModel.from_pretrained(base, str(checkpoint), local_files_only=True, is_trainable=True)
             if checkpoint else get_peft_model(base, new_adapter)).train()
    params = [parameter for name, parameter in model.named_parameters() if parameter.requires_grad and 'lora_' in name]
    require(len(params) == 112 and all(x.dtype == torch.float32 for x in params)
            and len(params) == sum(x.requires_grad for x in model.parameters()), '可训练张量集合或精度不符。')
    optimizer = torch.optim.AdamW(params, lr=cfg['learning_rate'], fused=False, foreach=False)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda current: schedule_factor(current, total, warmup))
    scaler = torch.amp.GradScaler('cuda', init_scale=cfg['initial_scale'])
    if checkpoint:
        state = torch.load(checkpoint/'training_state.pt', map_location='cpu', weights_only=True)
        require(state['step'] == progress['step'], '训练状态与检查点步号不一致。')
        optimizer.load_state_dict(state['optimizer'])
        scheduler.load_state_dict(state['scheduler'])
        scaler.load_state_dict(state['scaler'])
        torch.set_rng_state(state['torch_rng'])
        torch.cuda.set_rng_state(state['cuda_rng'])
        random.setstate(state['python_rng'])
        require(scheduler.last_epoch == progress['step'], '学习率调度器步号不一致。')
        if progress['step']:
            require(len(optimizer.state) == len(params) and all(
                item['step'].item() == progress['step'] for item in optimizer.state.values()
            ), '优化器状态不完整或步号不一致。')
        print('已验证恢复步号', progress['step'])

    def save():
        state = {'step': progress['step'], 'optimizer': optimizer.state_dict(), 'scheduler': scheduler.state_dict(),
                 'scaler': scaler.state_dict(), 'torch_rng': torch.get_rng_state(), 'cuda_rng': torch.cuda.get_rng_state(),
                 'python_rng': random.getstate()}
        commit_checkpoint(DRIVE_RUN, signature, progress, model, state, torch)

    def validate(step):
        val = evaluate(model, p, val_rows)
        tr = evaluate(model, p, probe)
        metrics = {'step': step, 'validation': val, 'train_probe': tr,
                   'gap_val_minus_train_loss': val['loss']-tr['loss'],
                   'gap_train_minus_val_f1': tr['metrics']['all']['macro_f1']-val['metrics']['all']['macro_f1']}
        progress['selection'] = validator.choose(progress['selection'], step, val, tr, cfg)
        path = DRIVE_RUN / f'evaluation-{step:04}.json'
        write_json(path, metrics)
        progress['evaluations'][path.name] = file_sha(path)
        print('验证步', step, 'Macro-F1', round(val['metrics']['all']['macro_f1'],5), '急症漏标', val['metrics']['all']['urgent_misses'])

    if checkpoint is None:
        with model.disable_adapter():
            validate(0)
        save()
    torch.cuda.reset_peak_memory_stats()
    for step in range(progress['step']+1, total+1):
        batch = batch_indices(step-1, len(train_rows), cfg['gradient_accumulation'], cfg['seed'])
        ids = [train_rows[i]['sample_id'] for i in batch]
        counts = sum(len(p['tokens'][key][1]) for key in ids)
        start, lr, update_loss = perf_counter(), optimizer.param_groups[0]['lr'], 0.0
        optimizer.zero_grad(set_to_none=True)
        for key in ids:
            loss, _ = loss_and_target(model, torch, p['tokens'][key])
            value = loss.item()
            require(math.isfinite(value), '训练 Loss 非有限，已停止。')
            scaler.scale(loss / counts).backward()
            update_loss += value
        scaler.unscale_(optimizer)
        norm = torch.nn.utils.clip_grad_norm_(params, cfg['gradient_clip'], error_if_nonfinite=True).item()
        before = [x.detach().clone() for x in params]
        scale = scaler.get_scale()
        scaler.step(optimizer)
        scaler.update()
        require(scaler.get_scale() >= scale, 'GradScaler 报告跳步，已停止。')
        delta = max((x.detach()-old).abs().max().item() for x, old in zip(params, before))
        require(math.isfinite(delta) and delta > 0, 'LoRA 参数未更新或存在非有限结果。')
        scheduler.step()
        torch.cuda.synchronize()
        progress['step'] = step
        progress['updates'].append({'step': step, 'sample_ids': ids, 'loss': update_loss/counts, 'target_tokens': counts,
                                    'grad_norm': norm, 'lr': lr, 'scale': scale, 'max_lora_delta': delta,
                                    'seconds': perf_counter()-start, 'peak_allocated_bytes': torch.cuda.max_memory_allocated(),
                                    'peak_reserved_bytes': torch.cuda.max_memory_reserved()})
        if step % cfg['validation_every'] == 0 or step == total:
            validate(step)
        if step % cfg['checkpoint_every'] == 0 or step == total or progress['selection']['stop']:
            save()
        if progress['selection']['stop']:
            break
    export_result(DRIVE_RUN, signature, progress, run_spec)
