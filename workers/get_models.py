# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["huggingface_hub"]
# ///
"""Downloads the models, which are not in git, to where the programs look for them. What is there already is kept.

    uv run --script workers/get_models.py --list         what there is, how big it is, and what is missing
    uv run --script workers/get_models.py speak          2.3 GB: say lines with a stock or trained voice
    uv run --script workers/get_models.py train          8.9 GB more: train a voice of your own
    uv run --script workers/get_models.py brain          6 GB: the language model that writes the replies, and the program that runs it

All of them are public, so no account is needed. The programs that listen (Whisper and others) fetch their own small models."""
import io
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LLAMA = "https://github.com/ggml-org/llama.cpp/releases/download/b13725/"
#        part, Hugging Face address, files (None: all of them), folder, a file that shows it is there, GB, licence
MODELS = [
    ("speak", "Serveurperso/Qwen3-TTS-GGUF", ["qwen-talker-1.7b-customvoice-Q8_0.gguf", "qwen-tokenizer-12hz-Q8_0.gguf"], "qwen3-tts-gguf",
     "qwen-talker-1.7b-customvoice-Q8_0.gguf", 2.3, "Apache-2.0"),
    ("speak", "Xenova/wav2vec2-base-960h", ["onnx/model.onnx", "vocab.json"], "wav2vec2", "model.onnx", 0.4, "Apache-2.0"),
    ("train", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", None, "Qwen3-TTS-12Hz-1.7B-CustomVoice", "model.safetensors", 4.5, "Apache-2.0"),
    ("train", "Qwen/Qwen3-TTS-12Hz-1.7B-Base", None, "Qwen3-TTS-12Hz-1.7B-Base", "model.safetensors", 4.5, "Apache-2.0"),
    ("brain", "llmfan46/Qwen3.5-9B-Ultra-Uncensored-Heretic-GGUF", ["Qwen3.5-9B-Ultra-Uncensored-Heretic-Q4_K_M.gguf"], "qwen",
     "Qwen3.5-9B-Ultra-Uncensored-Heretic-Q4_K_M.gguf", 5.6, "Apache-2.0"),  # writes the lines. Without it the smaller one below does
    ("brain", "therealluro/Luro-Nemotron-3.5-Bolt-E4B-Heretic-GGUF", ["luro-nemotron-bolt-e4b-Q4_K_M.gguf"], "luro",
     "luro-nemotron-bolt-e4b-Q4_K_M.gguf", 5.3, "see its page"),
    ("brain", "sentence-transformers/all-MiniLM-L6-v2", ["onnx/model.onnx", "tokenizer.json"], "all-MiniLM-L6-v2", "model.onnx", 0.1, "Apache-2.0"),
]
PARTS = ("speak", "train", "brain")


def there(model):
    return (ROOT / "models" / model[3] / model[4]).exists()


def show():
    for m in MODELS:
        print(f"{m[0]:6} {'here' if there(m) else 'MISSING':8} {m[5]:4} GB  models/{m[3]}   https://huggingface.co/{m[1]}   {m[6]}")
    print(f"train  {'here' if anchors() else 'MISSING':8}  0.0 GB  models/voice-anchors   made on this PC by workers/voice_anchors.py")
    print(f"brain  {'here' if llama().exists() else 'MISSING':8}  0.8 GB  tools/llama.cpp   {LLAMA}   MIT")


def anchors():
    return len(list((ROOT / "models/voice-anchors").glob("*.json"))) >= 2


def llama():
    return ROOT / "tools/llama.cpp" / ("llama-server.exe" if sys.platform == "win32" else "llama-server")


def fetch(model):
    from huggingface_hub import snapshot_download

    folder = ROOT / "models" / model[3]
    print(f"Downloading {model[1]}, {model[5]} GB", flush=True)
    snapshot_download(model[1], local_dir=folder, allow_patterns=model[2])
    if (inner := folder / "onnx/model.onnx").exists():
        inner.replace(folder / "model.onnx")
    if not there(model):
        raise SystemExit(f"{model[1]} was downloaded, but {model[4]} is not in it")


def fetch_llama():
    if sys.platform != "win32":
        raise SystemExit("Put llama-server for this system in tools/llama.cpp: https://github.com/ggml-org/llama.cpp/releases")
    for name in ("llama-b13725-bin-win-cuda-13.5-x64.zip", "cudart-llama-bin-win-cuda-13.5-x64.zip"):
        print("Downloading", name, flush=True)
        with urllib.request.urlopen(LLAMA + name) as r:
            zipfile.ZipFile(io.BytesIO(r.read())).extractall(llama().parent)


def main(*wanted):
    if not wanted or "--list" in wanted:
        return show()
    if unknown := set(wanted) - set(PARTS):
        raise SystemExit(f"I do not know {', '.join(unknown)}. Use {', '.join(PARTS)} or --list")
    if "train" in wanted and "speak" not in wanted:
        wanted = ("speak", *wanted)
    for m in MODELS:
        if m[0] in wanted and not there(m):
            fetch(m)
    if "brain" in wanted and not llama().exists():
        fetch_llama()
    if "train" in wanted and not anchors():
        subprocess.run([sys.executable, str(ROOT / "workers/voice_anchors.py")], check=True)
    show()


if __name__ == "__main__":
    main(*sys.argv[1:])
