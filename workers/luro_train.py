# /// script
# requires-python = "==3.12.*"
# dependencies = ["torch==2.10.*", "transformers==5.27.1", "peft>=0.18", "bitsandbytes>=0.49", "accelerate>=1.12", "safetensors", "numpy"]
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
# [tool.uv.sources]
# torch = { index = "pytorch" }
# ///
"""Teaches Luro to talk like the owner, from the lines in lines_events.txt and lines_talk.txt and the owner's own answers that are easy to follow. It writes a small add-on, Luro itself stays as it is.

Every practice conversation is a stream made of these in a new order, in the shape that brain.py uses, with other viewers in every round. Some lines
are kept back, and the add-on of the round that guesses those best is the one that is kept.

Usage: uv run --script workers/luro_train.py <data folder> <Luro's trainable files> <output folder> [--rounds 5] [--all] [--limit 6.5] [--breaks 0.3]
--limit is the most graphics memory in GB. --breaks is the share of the time it rests, so that the PC stays usable.
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
AT_ONCE, TOGETHER, RANK, SPEED = 5, 3, 16, 1.5e-4  # answers in a conversation, conversations per step, size of the add-on, learning rate


def pieces(tok, rules, answers, situation):
    """A conversation as (numbers, which of them Luro should learn): only what the owner said, not the rules or the scenes."""
    messages, ids, learn = [{"role": "system", "content": rules}], [], []
    for a in answers:
        messages.append({"role": "user", "content": situation(a["kind"], a["user"], a["message"])})
        ask = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        messages.append({"role": "assistant", "content": f"({a['mood']}, {a['speed']}) {a['said']}"})
        full = tok.apply_chat_template(messages, tokenize=False, enable_thinking=False)
        # The words before an answer look a little different once the answer is there, so the answer is found from its own start.
        start = full.rindex(messages[-1]["content"])
        for text, yes in ((full[len(done(ids)):start], False), (full[start:], True)):
            new = tok(text, add_special_tokens=False)["input_ids"]
            ids.append((text, new)), learn.append(yes)
    return [i for _, new in ids for i in new], [y for (_, new), y in zip(ids, learn) for _ in new]


def done(ids):
    return "".join(text for text, _ in ids)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("data", type=Path), p.add_argument("model", type=Path), p.add_argument("out", type=Path)
    p.add_argument("--rounds", type=int, default=5), p.add_argument("--all", action="store_true"), p.add_argument("--seed", type=int, default=1)
    p.add_argument("--limit", type=float, default=6.5), p.add_argument("--breaks", type=float, default=0.0)
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import torch
    import torch.utils.checkpoint
    from accelerate.hooks import remove_hook_from_module
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForImageTextToText, AutoTokenizer, BitsAndBytesConfig

    from brain import CHAT, LIVE
    from corpus import situation
    from demos import LINES, every, own
    from situations import called

    dice = random.Random(a.seed)
    torch.manual_seed(a.seed)
    names = [called(n) for n in CHAT.read_text(encoding="utf-8").split("[names]")[1].split("[")[0].split("\n") if n.strip() and not n.startswith("#")]
    mine = lambda: [{**x, "user": dice.choice(names) if dice.random() < 0.5 else "", "speed": "fast"} for x in own(a.data)]
    back = set(random.Random(7).sample(range(len(LINES)), 24))
    fresh = lambda: [{**x, "speed": "fast"} for i, x in enumerate(every(lambda: dice.choice(names))) if a.all or i not in back] + mine()
    rest = fresh()
    test, learn = [{**LINES[i], "speed": "fast"} for i in sorted(back)], rest
    tok = AutoTokenizer.from_pretrained(a.model)
    big = "model.language_model.embed_tokens_per_layer"  # 5.6 GB that would not fit next to everything else
    model = AutoModelForImageTextToText.from_pretrained(a.model, dtype=torch.bfloat16, device_map={"": 0, big: "cpu", "model.vision_tower": "cpu", "model.audio_tower": "cpu", "model.embed_vision": "cpu", "model.embed_audio": "cpu"},
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True, llm_int8_enable_fp32_cpu_offload=True))
    table = model.get_submodule(big)
    remove_hook_from_module(table)
    table.to("cpu")
    torch.cuda.empty_cache()
    torch.cuda.set_per_process_memory_fraction(min(1.0, a.limit * 1e9 / torch.cuda.get_device_properties(0).total_memory))
    look = table.forward
    table.forward = lambda ids: look(ids.cpu()).to("cuda")
    model.requires_grad_(False)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(r=RANK, lora_alpha=RANK, lora_dropout=0.05, target_modules=r".*language_model\.layers\.\d+\.(self_attn\.(q|k|v|o)_proj|mlp\.(gate|up|down)_proj)"))
    model.enable_input_require_grads()
    ours = [x for x in model.parameters() if x.requires_grad]
    print(json.dumps({"learning from": len(learn), "kept back": len(test), "add-on": f"{sum(x.numel() for x in ours) / 1e6:.1f}M", "memory": round(torch.cuda.memory_allocated() / 1e9, 1)}), flush=True)

    def loss(ids, yes):
        ids = torch.tensor([ids], device="cuda")
        at = torch.tensor(yes, device="cuda")[1:].nonzero()[:, 0]
        hidden = model.base_model.model.model(input_ids=ids, attention_mask=torch.ones_like(ids)).last_hidden_state[0, at]
        cap = getattr(model.config.get_text_config(), "final_logit_softcapping", None)

        def part(hidden, want):  # every word is a choice out of 262144, so only a few at a time fit
            logits = model.base_model.model.lm_head(hidden).float()
            logits = torch.tanh(logits / cap) * cap if cap else logits
            return torch.nn.functional.cross_entropy(logits, want, reduction="sum")

        pairs = zip(hidden.split(48), ids[0, 1:][at].split(48))
        return sum(torch.utils.checkpoint.checkpoint(part, h, w, use_reentrant=False) for h, w in pairs) / len(at), len(at)

    def breather(since):
        torch.cuda.synchronize()
        time.sleep((time.time() - since) * a.breaks / max(0.05, 1 - a.breaks))

    shots = random.Random(3).sample(rest, 8)

    def practising(on):
        # model.train() would fetch faster building blocks from the internet. They are not needed, and it is code from strangers.
        for part in model.modules():
            part.training = on

    @torch.no_grad()
    def exam():
        """How surprised Luro is by the owner's real answers to things it never saw, after eight examples."""
        practising(False)
        total = n = 0
        for x in test:
            before, _ = pieces(tok, LIVE, shots, situation)
            ids, yes = pieces(tok, LIVE, [*shots, x], situation)
            t = time.time()
            one, k = loss(ids, [False] * len(before) + yes[len(before):])
            breather(t)
            total, n = total + one.item() * k, n + k
        practising(True)
        return total / n

    best = exam()
    print(json.dumps({"round": 0, "surprise": round(best, 3)}), flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    steps = a.rounds * math.ceil(len(learn) / AT_ONCE / TOGETHER)
    opt = torch.optim.AdamW(ours, lr=SPEED, weight_decay=0.01)
    rate = torch.optim.lr_scheduler.LambdaLR(opt, lambda k: min(1, (k + 1) / 5) * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1, k / steps)))))
    began = time.time()
    for r in range(1, a.rounds + 1):
        learn = fresh()
        order = dice.sample(learn, len(learn))
        talks = [order[i:i + AT_ONCE] for i in range(0, len(order), AT_ONCE)]
        heard = 0.0
        for i in range(0, len(talks), TOGETHER):
            for talk in talks[i:i + TOGETHER]:
                t = time.time()
                one, _ = loss(*pieces(tok, LIVE, talk, situation))
                (one / TOGETHER).backward()
                breather(t)
                heard += one.item() / len(talks)
            torch.nn.utils.clip_grad_norm_(ours, 1.0)
            opt.step(), rate.step(), opt.zero_grad()
            if i == 0 and r == 1:
                print(json.dumps({"a step takes": round(time.time() - began, 1), "memory": round(torch.cuda.max_memory_allocated() / 1e9, 1)}), flush=True)
        now = exam()
        print(json.dumps({"round": r, "practice": round(heard, 3), "surprise": round(now, 3), "seconds": round(time.time() - began), "memory": round(torch.cuda.max_memory_allocated() / 1e9, 1)}), flush=True)
        if now < best or a.all:
            best = now
            model.save_pretrained(a.out)
    print(json.dumps({"done": True, "surprise": round(best, 3)}), flush=True)


if __name__ == "__main__":
    main()
