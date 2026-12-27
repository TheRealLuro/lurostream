# /// script
# requires-python = "==3.12.*"
# dependencies = ["qwen-tts==0.1.1", "peft>=0.17,<0.23", "torch==2.10.*", "torchaudio==2.10.*", "soundfile", "safetensors", "numpy"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# torchaudio = { index = "pytorch" }
# ///
"""Trains the owner's voice: a LoRA on Qwen3-TTS 1.7B CustomVoice plus one new speaker. Runs only on this PC.

Usage: uv run --script workers/voice_train.py <folder made by voice_clips.py> [epochs] [save every]
Writes one JSON line per step of progress, and <folder>/runs/ep<N>.safetensors with the LoRA and the speaker.

The method is that of github.com/AfroPK/qwen3-tts-voice (Apache-2.0, commit 37c952c): the prompt is built exactly as when
speaking, the speaker starts from the average of the owner's clips, and clips of the model's own speakers are mixed in so
that it does not forget its moods. Changed here: bf16 instead of fp16, the owner's mood tags as instructions, longer clips,
and a check on lines that are never trained on.
"""
import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "models/Qwen3-TTS-12Hz-1.7B-Base"
CUSTOM = ROOT / "models/Qwen3-TTS-12Hz-1.7B-CustomVoice"
ANCHORS = ROOT / "models/voice-anchors"
ME = "me"
RANK, ALPHA, LR, SPEAKER_LR, BATCH = 16, 32, 2.5e-5, 4e-4, 8
LONGEST = 360  # frames, 28.8 seconds
SPEEDS = {"": "", "slow": " Talking slowly.", "fast": " Talking fast."}  # the same words as in voice.py
STOP = 5  # how much more the end of a line counts than any other moment, so the voice learns not to go on after it


def say(**message):
    print(json.dumps(message), flush=True)


def main(folder, epochs=24, save_every=6):
    import soundfile as sf
    import torch
    import torch.nn.functional as F
    from peft import LoraConfig, get_peft_model_state_dict, inject_adapter_in_model
    from qwen_tts import Qwen3TTSModel
    from safetensors.torch import save_file
    from transformers import get_scheduler

    folder, start = Path(folder), time.time()
    random.seed(42)
    torch.manual_seed(42)
    dev, half = torch.device("cuda:0"), torch.bfloat16
    moods = json.loads((ROOT / "workers/moods.json").read_text(encoding="utf-8"))
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))
    rows = [dict(c, speaker=ME, path=folder / c["audio"]) for c in clips if not c.get("skip") and not c["distorted"]]
    for f in sorted(ANCHORS.glob("*.json")):
        rows += [dict(a, path=ANCHORS / a["audio"], test=False) for a in json.loads(f.read_text(encoding="utf-8"))]
    mine = [r for r in rows if r["speaker"] == ME and not r["test"]]

    # Where the owner's voice sits among all voices the model knows.
    base = Qwen3TTSModel.from_pretrained(str(BASE), device_map="cuda:0", dtype=half, attn_implementation="sdpa")
    found = []
    for r in mine:
        wav, rate = sf.read(r["path"], dtype="float32")
        found.append(base.model.extract_speaker_embedding(wav, rate).detach().float().cpu().reshape(-1))
    middle = torch.stack(found).mean(0)
    del base
    torch.cuda.empty_cache()

    tts = Qwen3TTSModel.from_pretrained(str(CUSTOM), device_map="cuda:0", dtype=half, attn_implementation="sdpa")
    for r in rows:
        wav, rate = sf.read(r["path"], dtype="float32")
        r["codes"] = tts.model.speech_tokenizer.encode(wav, sr=rate).audio_codes[0].cpu()
    rows = [r for r in rows if 6 <= len(r["codes"]) <= LONGEST]
    train, test = [r for r in rows if not r["test"]], [r for r in rows if r["test"]]
    processor, model = tts.processor, tts.model
    model.speech_tokenizer = None
    torch.cuda.empty_cache()
    say(stage="prepared", mine=sum(r["speaker"] == ME for r in train), anchors=sum(r["speaker"] != ME for r in train),
        test=len(test), seconds=round(time.time() - start))

    for p in model.parameters():
        p.requires_grad_(False)
    model = inject_adapter_in_model(LoraConfig(
        r=RANK, lora_alpha=ALPHA, lora_dropout=0.05,
        target_modules=r".*talker.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)"), model)
    lora = []
    for name, p in model.named_parameters():
        if "lora_" in name:
            p.requires_grad_(True)
            p.data = p.data.float()
            lora.append(p)
    drops = [m for name, m in model.named_modules() if "lora_dropout" in name and isinstance(m, torch.nn.Dropout)]
    speaker = torch.nn.Parameter((middle * 15 / middle.norm()).to(dev))

    talker, cfg = model.talker, model.config
    t = cfg.talker_config
    sound, words = talker.get_input_embeddings(), talker.get_text_embeddings()
    ids = lambda *n: torch.tensor([list(n)], device=dev)
    tokens = lambda s: processor(text=s, return_tensors="pt")["input_ids"].to(dev)
    write = lambda i: talker.text_projection(words(i))

    def prompt(text, instruct, who):
        """The same start the model gets when it speaks."""
        said = tokens(f"<|im_start|>assistant\n{text}<|im_end|>\n<|im_start|>assistant\n")
        bos, eos, pad = write(ids(cfg.tts_bos_token_id, cfg.tts_eos_token_id, cfg.tts_pad_token_id)).chunk(3, dim=1)
        think = sound(ids(t.codec_think_id, t.codec_think_bos_id, t.codec_language_id["english"], t.codec_think_eos_id))
        voice = speaker.to(think.dtype).view(1, 1, -1) if who == ME else sound(ids(t.spk_id[who]))
        quiet = sound(ids(t.codec_pad_id))
        tag = torch.cat([pad.expand(-1, 5, -1), bos], 1) + torch.cat([think, voice, quiet], 1)
        body = torch.cat([write(said[:, 3:-5]), eos], 1)
        parts = [write(tokens(f"<|im_start|>user\n{instruct}<|im_end|>\n"))] if instruct else []
        return torch.cat(parts + [write(said[:, :3]), tag, body + quiet, pad + sound(ids(t.codec_bos_id))], 1), pad

    def loss_of(r, instruct):
        codes = r["codes"].to(dev).long()
        n = len(codes)
        with torch.amp.autocast("cuda", dtype=half):
            before, pad = prompt(r.get("said") or r["text"], instruct, r["speaker"])
            p = before.shape[1]
            heard = pad.expand(-1, n, -1) + sound(codes[:, 0]).unsqueeze(0)
            finer = talker.code_predictor.get_input_embeddings()
            for q in range(1, 16):
                heard = heard + finer[q - 1](codes[:, q]).unsqueeze(0)
            out = talker(inputs_embeds=torch.cat([before, heard], 1), output_hidden_states=True,
                         attention_mask=torch.ones((1, p + n), device=dev, dtype=torch.long))
            goal = torch.cat([codes[:, 0], torch.tensor([t.codec_eos_token_id], device=dev)])
            each = F.cross_entropy(out.logits[0, p - 1:p + n].float(), goal, reduction="none")
            coarse, stop = each.mean(), each[-1]
            state, fine = out.hidden_states[0][-1][0, p - 1:p + n - 1], 0
            for a in range(0, n, 24):
                guess, _ = talker.forward_sub_talker_finetune(codes[a:a + 24], state[a:a + 24])
                fine = fine + F.cross_entropy(guess.float().reshape(-1, guess.shape[-1]), codes[a:a + 24, 1:].reshape(-1), reduction="sum")
        return coarse, fine / (n * 15), stop, n

    @torch.no_grad()
    def check():
        for d in drops:
            d.eval()
        both = [loss_of(r, moods[r["mood"]] + SPEEDS[r.get("speed", "")]) for r in test]
        for d in drops:
            d.train()
        # The third number is how sure the voice is that the line is over when it is over, from 0 to 1.
        return [round(sum(x[i].item() for x in both) / max(1, len(both)), 3) for i in (0, 1)] + [
            round(sum(math.exp(-x[2].item()) for x in both) / max(1, len(both)), 3)]

    steps = math.ceil(len(train) / BATCH) * epochs
    opt = torch.optim.AdamW([{"params": lora, "lr": LR, "weight_decay": 0.01}, {"params": [speaker], "lr": SPEAKER_LR, "weight_decay": 0.0}])
    plan = get_scheduler("cosine", opt, num_warmup_steps=max(5, steps // 10), num_training_steps=steps)
    (folder / "runs").mkdir(exist_ok=True)
    say(stage="training", steps=steps, test=check())
    for epoch in range(1, epochs + 1):
        random.shuffle(train)
        seen, stock = [], []
        for i, r in enumerate(train, 1):
            # Sometimes without the instruction, so the voice also holds when there is none.
            bare = r["speaker"] == ME and random.random() < 0.10  # and sometimes without the speed: then it is the usual one
            coarse, fine, stop, n = loss_of(r, "" if bare else moods[r["mood"]] + (SPEEDS[r.get("speed", "")] if random.random() < 0.8 else ""))
            ((coarse + (STOP - 1) * stop / (n + 1) + 0.5 * fine) / BATCH).backward()
            (seen if r["speaker"] == ME else stock).append((coarse.item(), fine.item()))
            if i % BATCH == 0 or i == len(train):
                torch.nn.utils.clip_grad_norm_(lora + [speaker], 1.0)
                opt.step()
                plan.step()
                opt.zero_grad(set_to_none=True)
        average = lambda both: [round(sum(x[i] for x in both) / max(1, len(both)), 3) for i in (0, 1)]
        say(epoch=epoch, of=epochs, mine=average(seen), stock=average(stock), test=check(),
            seconds=round(time.time() - start), memory_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2))
        if epoch % save_every == 0 or epoch == epochs:
            state = {k: v.detach().half().cpu().contiguous() for k, v in get_peft_model_state_dict(model).items()}
            save_file({**state, "speaker": speaker.detach().float().cpu()}, str(folder / f"runs/ep{epoch}.safetensors"),
                      metadata={"rank": str(RANK), "alpha": str(ALPHA)})
    say(stage="done", seconds=round(time.time() - start))


if __name__ == "__main__":
    main(sys.argv[1], *map(int, sys.argv[2:]))
