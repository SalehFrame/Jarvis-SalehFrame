"""Downloads or checks the offline voices and the speech model.
Usage: python fetch_models.py voices|speech [check]   (exit code 0 = everything is present)"""
import json, sys
from pathlib import Path

BASE = Path(__file__).parent
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))


def voice_files(name):
    locale, speaker, quality = name.split("-")
    sub = f"{locale[:2]}/{locale}/{speaker}/{quality}/{name}.onnx"
    return [sub + ".json", sub]


def voices(check):
    for name in (CFG["voice_fa"], CFG["voice_en"]):
        for f in voice_files(name):
            if (BASE / "voices" / f).exists():
                continue
            if check:
                raise SystemExit(1)
            from huggingface_hub import hf_hub_download
            hf_hub_download("rhasspy/piper-voices", f, local_dir=BASE / "voices")


def speech(check):
    from huggingface_hub import snapshot_download
    name = CFG["whisper_model"]
    try:
        from faster_whisper.utils import _MODELS
        repo = _MODELS[name]
    except Exception:
        repo = "Systran/faster-whisper-" + name
    snapshot_download(repo, local_files_only=check,
                      allow_patterns=["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"])


if __name__ == "__main__":
    try:
        {"voices": voices, "speech": speech}[sys.argv[1]](len(sys.argv) > 2 and sys.argv[2] == "check")
    except SystemExit:
        raise
    except Exception as ex:
        print(f"{sys.argv[1]}: {ex}")
        sys.exit(1)
