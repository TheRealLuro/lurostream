# Models and tools

None of these are in git. `uv run --script workers/get_models.py --list` shows what is there, and `speak`, `train` or `brain` downloads it.

| For | What | Size | Goes in | From | Licence |
|---|---|---|---|---|---|
| speak | Qwen3-TTS 1.7B CustomVoice, 8 bit, and its tokenizer | 2.3 GB | `models/qwen3-tts-gguf` | [Serveurperso/Qwen3-TTS-GGUF](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF) | Apache-2.0 |
| train | Qwen3-TTS 1.7B CustomVoice | 4.5 GB | `models/Qwen3-TTS-12Hz-1.7B-CustomVoice` | [Qwen](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) | Apache-2.0 |
| train | Qwen3-TTS 1.7B Base, which measures a voice | 4.5 GB | `models/Qwen3-TTS-12Hz-1.7B-Base` | [Qwen](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) | Apache-2.0 |
| train | Clips of the stock voices in every mood | 5 MB | `models/voice-anchors` | made on your PC by `workers/voice_anchors.py` | |
| brain | Qwen3.5 9B Heretic, 4 bit, which writes the lines | 5.6 GB | `models/qwen` | [llmfan46](https://huggingface.co/llmfan46/Qwen3.5-9B-Ultra-Uncensored-Heretic-GGUF) | Apache-2.0 |
| brain | Luro Nemotron Bolt E4B, 4 bit, used when Qwen is not there | 5.3 GB | `models/luro` | [therealluro](https://huggingface.co/therealluro/Luro-Nemotron-3.5-Bolt-E4B-Heretic-GGUF) | see its page |
| brain | all-MiniLM-L6-v2, which finds similar moments | 90 MB | `models/all-MiniLM-L6-v2` | [sentence-transformers](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Apache-2.0 |
| brain | llama.cpp build 13725, CUDA 13.5 | 0.8 GB | `tools/llama.cpp` | [releases](https://github.com/ggml-org/llama.cpp/releases/tag/b13725) | MIT |
| games | Dropper, Strimmer and Leaf Blower | 94 MB | `tools/hms-games` | `node games/get.mjs` | code MIT, artwork its owners' terms |
| TikTok | tiktok-live-connector 2.4.0, which reads comments and gifts | 10 MB | `tools/tiktok` | `npm install --ignore-scripts --prefix tools/tiktok tiktok-live-connector@2.4.0` | MIT |
| OBS | VB-CABLE, which makes the voice a microphone | | installed | [vb-audio.com](https://vb-audio.com/Cable/) | donationware |

Both language models are uncensored. They do what the instructions and examples say and have no filter of their own. `workers/limits.py` is
the filter, and it runs before anything is spoken.

The TikTok connector needs no login. It asks Euler Stream, another company, to sign the connection, and that service gets the TikTok name.

Fetched by the programs themselves the first time: Whisper (text of the recordings), NVIDIA Parakeet CTC (checks that text, CC-BY-4.0) and
WeSpeaker ResNet34 (compares voices, CC-BY-4.0).

What you make yourself, and where it ends up: voices in `data/voices/*.gguf` (2 GB each), game players in `games/players/*.json` (1 MB each).
