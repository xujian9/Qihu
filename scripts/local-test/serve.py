import argparse
import json
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("migrate", "api"))
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8024)
    parser.add_argument("--web-port", type=int, default=4324)
    text_mode = parser.add_mutually_exclusive_group()
    text_mode.add_argument("--local-text", action="store_true")
    text_mode.add_argument("--cloud-text", action="store_true")
    text_mode.add_argument("--local-first", action="store_true")
    parser.add_argument("--allow-cloud-choice", action="store_true")
    parser.add_argument("--shadow-config", type=Path)
    parser.add_argument("--no-rag-preload", action="store_true")
    args = parser.parse_args()
    backend = Path(__file__).resolve().parents[2] / "backend"
    sys.path.insert(0, str(backend))
    secrets = dict(
        line.split("=", 1)
        for line in (args.runtime / "settings.env").read_text(encoding="ascii").splitlines()
    )
    os.environ.update({
        "QIHU_RAG_DIR": str((args.runtime / "rag").resolve()),
        "HF_HUB_OFFLINE": "1",
        "LANGSMITH_TRACING": "false",
        "ANONYMIZED_TELEMETRY": "false",
    })

    from app.core.config import Settings

    local_first = args.action == "api" and args.local_first
    local_text = args.action == "api" and (args.local_text or local_first)
    cloud_text = args.action == "api" and args.cloud_text
    enabled_text = local_text or cloud_text
    cloud_enabled = cloud_text or (local_first and args.allow_cloud_choice)
    cloud_key = os.getenv("DASHSCOPE_API_KEY", "").strip() if cloud_enabled else ""
    if cloud_enabled and not cloud_key:
        raise ValueError("Set DASHSCOPE_API_KEY before enabling cloud text.")
    cloud_url = "https://dashscope.aliyuncs.com/compatible-mode/v1" if cloud_enabled else ""
    settings = Settings(
        _env_file=None,
        database_url=None,
        mysql_host="127.0.0.1",
        mysql_port=13324,
        mysql_database="qihu_local_test",
        mysql_user="qihu_local_test",
        mysql_password=secrets["QIHU_TEST_MYSQL_PASSWORD"],
        redis_url="redis://127.0.0.1:16324/0",
        jwt_secret=secrets["QIHU_TEST_JWT_SECRET"],
        session_minutes=120,
        cookie_secure=False,
        care_push_key=(args.runtime / "care-push.pem") if (args.runtime / "care-push.pem").is_file() else None,
        care_push_subject=secrets.get("QIHU_TEST_CARE_PUSH_SUBJECT", "mailto:admin@example.invalid"),
        care_push_use_system_proxy=True,
        personal_memory_dir=args.runtime / "personal-memory",
        cors_origins=[f"http://127.0.0.1:{args.web_port}"],
        companion_llm_backend="llama_cpp" if local_text else "dashscope",
        companion_llm_base_url=("http://127.0.0.1:8075/v1" if local_first else "http://127.0.0.1:8074/v1")
        if local_text else cloud_url,
        companion_llm_model=("qihu-qwen3-4b-base" if local_first else "qihu-qwen3-06b-q8")
        if local_text else "qwen-plus" if cloud_text else "",
        companion_llm_api_key=cloud_key if cloud_text else os.getenv("QIHU_LOCAL_CHAT_KEY", "") if local_first else "",
        companion_local_first=local_first,
        llm_enabled=enabled_text,
        companion_diagnostics=True,
        llm_isolated_test=enabled_text,
        llm_grounded_enabled=enabled_text,
        llm_daily_calls=60 if local_text else 10,
        llm_daily_token_budget=160000 if local_text else 30000,
        llm_output_max_tokens=256 if local_text else 320,
        llm_timeout_seconds=20 if local_first else 12 if local_text else 10,
        vidu_video_enabled=secrets.get("QIHU_TEST_VIDU_VIDEO_ENABLED") == "1",
        vidu_api_key=secrets.get("QIHU_TEST_VIDU_API_KEY", ""),
        vidu_base_url=secrets.get("QIHU_TEST_VIDU_BASE_URL", "https://api.vidu.com"),
        vidu_avatar_image_url=secrets.get("QIHU_TEST_VIDU_AVATAR_IMAGE_URL", ""),
        vidu_test_elder_ids=json.loads(secrets.get("QIHU_TEST_VIDU_ELDER_IDS", "[]")),
        vidu_max_seconds=int(secrets.get("QIHU_TEST_VIDU_MAX_SECONDS", "120")),
    )
    if args.action == "migrate":
        from alembic import command
        from alembic.config import Config

        from app.core import config

        config.get_settings = lambda: settings
        command.upgrade(Config(str(backend / "alembic.ini")), "head")
    else:
        import uvicorn

        from app.main import create_app
        from app.services.local_speech import BreezeSpeech, KokoroSpeech, WindowsSpeech
        from app.services.local_vision import LocalVision

        push_deps = args.runtime / "p86-push-deps"
        if push_deps.is_dir():
            sys.path.append(str(push_deps))
        managed = None
        if args.shadow_config:
            from p54_service import ManagedShadow, ServiceConfig

            config = ServiceConfig.model_validate_json(args.shadow_config.read_bytes())
            settings.intent_shadow_enabled = bool(config.actor_ids)
            settings.intent_shadow_actor_ids = config.actor_ids
            managed = ManagedShadow(config)
        app = create_app(settings, managed_shadow=managed)
        app.state.preload_public_rag = not args.no_rag_preload
        win_speech = WindowsSpeech(Path(__file__).with_name("speech.ps1").resolve())
        fallback = win_speech if win_speech.ready() else None
        breeze_url = os.getenv("QIHU_BREEZE_TTS_URL", "http://127.0.0.1:8080").strip()
        breeze = BreezeSpeech(
            breeze_url,
            voice_id=os.getenv("QIHU_BREEZE_TTS_VOICE_ID", "qihu_family"),
            instruction=os.getenv(
                "QIHU_BREEZE_TTS_INSTRUCTION",
                "一位声音温暖、柔和、吐字清晰的年轻女性，亲切自然地陪伴长辈说话。",
            ),
            fallback=fallback,
        )
        if breeze.ready():
            app.state.local_speech = breeze
        elif fallback is not None:
            app.state.local_speech = fallback
        if (args.runtime / "vision/SmolVLM-256M-Instruct-Q8_0.gguf").is_file():
            app.state.p7_vision_provider = LocalVision()
        model_location = args.runtime / "asr-model-path.txt"
        mandarin = (Path(model_location.read_text(encoding="utf-8").strip()) if model_location.is_file()
                    else args.runtime / "vosk-model-small-cn-0.22")
        deps = args.runtime / "asr-deps"
        if (mandarin / "am/final.mdl").is_file() and deps.is_dir():
            sys.path.append(str(deps))
            try:
                from app.services.local_asr import MandarinASR

                app.state.stream_asr = MandarinASR(mandarin)
            except Exception as error:  # noqa: BLE001 - Vosk raises bare Exception on invalid native model files.
                if type(error) not in (Exception, ImportError, ModuleNotFoundError, OSError, RuntimeError, ValueError):
                    raise
                print(f"Local Mandarin model not loaded: {type(error).__name__}", file=sys.stderr)
        dialect = args.runtime / "p9"
        if (dialect / "model.int8.onnx").is_file() and (dialect / "deps").is_dir():
            sys.path.append(str(dialect / "deps"))
            from app.services.dialect_asr import CantoneseASR, SpeechRouter

            try:
                cantonese = CantoneseASR(dialect)
                standard = getattr(app.state, "stream_asr", None)
                app.state.stream_asr = SpeechRouter(standard, cantonese) if standard else SpeechRouter(cantonese)
            except (ImportError, OSError, ValueError, RuntimeError) as error:
                print(f"Local Cantonese model not loaded: {type(error).__name__}", file=sys.stderr)
        aliases = args.runtime / "demo-aliases.json"
        if aliases.is_file():
            configured = json.loads(aliases.read_bytes())
            if set(configured) != {"elder", "family", "admin"} or not all(isinstance(value, str) for value in configured.values()):
                raise ValueError("Invalid isolated demo aliases.")
            app.state.local_test_login_aliases = configured
        if enabled_text and (not local_first or cloud_enabled):
            from sqlalchemy import select

            from app.models.entities import User
            from app.repositories.ownership import accessible_elders

            if not aliases.is_file():
                raise ValueError("Local text requires the isolated fictional accounts.")
            with app.state.sessions() as db:
                actors = db.scalars(select(User).where(
                    User.enabled.is_(True), User.username.in_([configured["elder"], configured["family"]]),
                )).all()
                if {user.role: user.username for user in actors} != {role: configured[role] for role in ("elder", "family")}:
                    raise ValueError("Local text account allowlist is incomplete.")
                elder_actor = next(actor for actor in actors if actor.role == "elder")
                elder_ids = list(db.scalars(accessible_elders(elder_actor)).all())
                if len(elder_ids) != 1:
                    raise ValueError("Local text requires one fictional elder profile.")
                settings.llm_test_actor_ids = [user.id for user in actors]
                settings.llm_test_elder_ids = [elder_ids[0].id]
            if not app.state.companion_model.configured:
                raise RuntimeError("Isolated text model configuration rejected.")
        elif not enabled_text and app.state.companion_model.configured:
            raise RuntimeError("External models must stay disabled in this test environment.")
        if local_first and cloud_enabled:
            from pydantic import SecretStr

            from app.services.companion_text import OpenAICompatibleText

            cloud_settings = settings.model_copy(update={
                "companion_local_first": False, "companion_llm_backend": "dashscope",
                "companion_llm_model": "qwen-plus", "companion_llm_base_url": cloud_url,
                "companion_llm_api_key": SecretStr(cloud_key), "llm_daily_calls": 10,
                "llm_daily_token_budget": 30000, "llm_timeout_seconds": 10,
            })
            app.state.companion_cloud_model = OpenAICompatibleText(cloud_settings, cache=app.state.cache)
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
