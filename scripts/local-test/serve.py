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
    parser.add_argument("--local-text", action="store_true")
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

    local_text = args.action == "api" and args.local_text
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
        companion_llm_base_url="http://127.0.0.1:8074/v1" if local_text else "",
        companion_llm_model="qihu-qwen3-06b-q8" if local_text else "",
        companion_llm_api_key="",
        llm_enabled=local_text,
        companion_diagnostics=True,
        llm_isolated_test=local_text,
        llm_grounded_enabled=local_text,
        llm_daily_calls=60 if local_text else 10,
        llm_daily_token_budget=160000 if local_text else 30000,
        llm_output_max_tokens=256 if local_text else 320,
        llm_timeout_seconds=12 if local_text else 10,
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
        from app.services.local_speech import WindowsSpeech
        from app.services.local_vision import LocalVision

        push_deps = args.runtime / "p86-push-deps"
        if push_deps.is_dir():
            sys.path.append(str(push_deps))
        app = create_app(settings)
        app.state.preload_public_rag = not args.no_rag_preload
        speech = WindowsSpeech(Path(__file__).with_name("speech.ps1").resolve())
        if speech.ready():
            app.state.local_speech = speech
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
        if local_text:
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
                raise RuntimeError("Isolated loopback model configuration rejected.")
        elif app.state.companion_model.configured:
            raise RuntimeError("External models must stay disabled in this test environment.")
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
