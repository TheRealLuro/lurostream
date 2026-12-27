# /// script
# requires-python = "==3.12.*"
# dependencies = ["gguf>=0.17", "safetensors", "torch==2.10.*", "numpy>=2"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu128"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# ///
"""Turns a trained voice into a file the fast voice engine can speak with.

Usage: uv run --script workers/voice_pack.py <runs/epN.safetensors> <out.gguf>
Starts from the stock 8 bit file and replaces only what training changed: the layers under the LoRA and one speaker. Those
layers are merged in full precision first and then packed the same way as the stock file. The stock voices stay in.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STOCK = ROOT / "models/qwen3-tts-gguf/qwen-talker-1.7b-customvoice-Q8_0.gguf"
CUSTOM = ROOT / "models/Qwen3-TTS-12Hz-1.7B-CustomVoice/model.safetensors"
ME, ROW = "me", 3000
PARTS = {"self_attn.q_proj": "attn_q", "self_attn.k_proj": "attn_k", "self_attn.v_proj": "attn_v", "self_attn.o_proj": "attn_output",
         "mlp.gate_proj": "ffn_gate", "mlp.up_proj": "ffn_up", "mlp.down_proj": "ffn_down"}
SPEAKERS = "talker.codec_embd.weight"


def gguf_name(name):
    """talker.model.layers.3.mlp.up_proj -> talker.blk.3.ffn_up.weight"""
    for start, new in (("talker.code_predictor.model.layers.", "code_pred.blk."), ("talker.model.layers.", "talker.blk.")):
        if name.startswith(start):
            layer, part = name[len(start):].split(".", 1)
            return f"{new}{layer}.{PARTS[part]}.weight"
    raise ValueError(name)


def main(trained, out):
    import gguf
    import numpy as np
    from safetensors import safe_open

    changed = {}
    with safe_open(trained, "pt") as lora, safe_open(str(CUSTOM), "pt") as full:
        scale = float(lora.metadata()["alpha"]) / float(lora.metadata()["rank"])
        names = [k[: -len(".lora_A.weight")] for k in lora.keys() if k.endswith(".lora_A.weight")]
        for n in names:
            up, down = lora.get_tensor(n + ".lora_B.weight").float(), lora.get_tensor(n + ".lora_A.weight").float()
            plain = n.removeprefix("base_model.model.")
            changed[gguf_name(plain)] = (full.get_tensor(plain + ".weight").float() + scale * (up @ down)).numpy()
        speakers = full.get_tensor("talker.model.codec_embedding.weight").float()
        speakers[ROW] = lora.get_tensor("speaker").float()
        changed[SPEAKERS] = speakers.numpy()

    stock = gguf.GGUFReader(str(STOCK))
    w = gguf.GGUFWriter(out, "qwen3-tts")
    extra = {"qwen3-tts.codec.speaker_names": ME, "qwen3-tts.codec.speaker_ids": ROW, "qwen3-tts.codec.speaker_dialects": ""}
    for f in stock.fields.values():
        if f.name.startswith("GGUF.") or f.name == "general.architecture":
            continue
        value, kind = f.contents(), f.types[0]
        if f.name in extra:
            value = list(value) + [extra.pop(f.name)]
        w.add_key_value(f.name, value, kind, sub_type=f.types[-1] if kind == gguf.GGUFValueType.ARRAY else None)
    assert not extra, extra
    for t in stock.tensors:
        data = t.data
        if t.name in changed:
            data = gguf.quants.quantize(changed.pop(t.name), t.tensor_type)
            assert data.shape == t.data.shape, (t.name, data.shape, t.data.shape)
        w.add_tensor(t.name, np.asarray(data), raw_dtype=t.tensor_type)
    assert not changed, list(changed)[:3]
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()
    print(len(names), "layers and 1 speaker packed into", out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
