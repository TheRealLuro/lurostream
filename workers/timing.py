"""Finds in the sound where the owner pauses and how fast they talk, and writes that into the text.

"Turn right. One moment, there is a door." becomes "Turn right... One moment, there is a door." when there is a real pause after "right".
Other punctuation then means no pause or a short one, so the voice and Luro both know what to do with it.
"""
import re

import numpy as np

PAUSE = 0.35  # seconds; shorter ones belong to normal speech
SLOW, FAST = 3.5, 4.55  # syllables a second without the pauses; about a quarter of the owner's answers lie on either side


def syllables(text):
    words = re.findall(r"[a-z']+", text.lower())
    return sum(max(1, len(re.findall(r"[aeiouy]+", re.sub(r"e$", "", w)))) for w in words)


def silences(x, least=0.12):
    """First and last sound of a 16 kHz clip, and the silent stretches between them, in seconds."""
    level = 20 * np.log10(np.sqrt((x[:len(x) // 160 * 160].reshape(-1, 160) ** 2).mean(1)) + 1e-6)
    level = np.convolve(level, np.ones(3) / 3, "same")
    loud = np.flatnonzero(level > np.percentile(level, 95) - 24)
    gaps = [(a + 1, b) for a, b in zip(loud, loud[1:]) if (b - a - 1) / 100 >= least]
    return loud[0] / 100, (loud[-1] + 1) / 100, [(a / 100, b / 100) for a, b in gaps]


def place(scores, tokens, blank):
    """The frames each token is said in: the best way (Viterbi) to lay the tokens over CTC log scores [frames, tokens]."""
    states = np.full(2 * len(tokens) + 1, blank)
    states[1::2] = tokens
    best = np.full(len(states), -1e9)
    best[:2] = scores[0, states[:2]]
    back = np.zeros((len(scores), len(states)), int)
    skip = np.zeros(len(states), bool)
    skip[3::2] = states[3::2] != states[1:-2:2]  # a blank must stay between two equal tokens
    for t in range(1, len(scores)):
        stay, step, jump = best, np.r_[-1e9, best[:-1]], np.where(skip, np.r_[-1e9, -1e9, best[:-2]], -1e9)
        choice = np.stack([stay, step, jump])
        back[t] = choice.argmax(0)
        best = choice.max(0) + scores[t, states]
    s, frames = len(states) - 1 if best[-1] > best[-2] else len(states) - 2, {}
    for t in range(len(scores) - 1, -1, -1):
        if s % 2:
            frames.setdefault(s // 2, []).append(t)
        s -= back[t, s]
    return [(min(frames[i]), max(frames[i]) + 1) if i in frames else None for i in range(len(tokens))]


def pauses(x, text, scores, encode, blank):
    """Seconds of silence after each word of the text, and the seconds from the first to the last sound."""
    words, tokens, owner = text.split(), [], []
    for i, word in enumerate(words):
        if plain := re.sub(r"[^a-z' ]", "", word.lower().replace("-", " ")).strip():
            found = encode(plain)
            tokens += found
            owner += [i] * len(found)
    if not tokens or len(tokens) + 2 > len(scores):
        return None
    step, middle = len(x) / 16000 / len(scores), {}
    for i, frames in zip(owner, place(scores, tokens, blank)):
        if frames:
            a, b = middle.get(i, frames)
            middle[i] = (min(a, frames[0]), max(b, frames[1]))
    first, last, gaps = silences(x)
    after = [0.0] * len(words)
    for a, b in gaps:
        if before := [i for i, (s, e) in middle.items() if (s + e) / 2 * step < (a + b) / 2]:
            after[max(before)] += b - a
    return after, last - first


def halves(x, text, after, longest, least=5):
    """Where to cut a clip that is too long: at its longest pause that leaves two good parts. Gives (seconds, first text, second text) or None."""
    words, whole = text.split(), len(x) / 16000
    cuts = [(b - a, (a + b) / 2, i) for a, b in silences(x)[2] for i, gap in enumerate(after[:-1])
            if gap >= PAUSE and abs(gap - (b - a)) < 1e-6 and max((a + b) / 2, whole - (a + b) / 2) <= longest
            and min((a + b) / 2, whole - (a + b) / 2) >= least]
    if not cuts:
        return None
    _, at, i = max(cuts)
    return at, " ".join(words[:i + 1]), " ".join(words[i + 1:])


def mark(text, after):
    """The text with "..." wherever there is a real pause, and nowhere else."""
    out = []
    for word, gap in zip(text.split(), [*after[:-1], 0]):
        ends = word.endswith("...")
        bare = word.rstrip(".,;:") if ends or gap >= PAUSE else word
        out.append(bare + "..." if gap >= PAUSE else bare + "," if ends else word)
    if out and out[-1].endswith(","):
        out[-1] = out[-1][:-1] + "."
    return " ".join(out)


def talking(text, after, seconds):
    """Syllables a second while talking, without the pauses."""
    return syllables(text) / max(0.3, seconds - sum(after[:-1]))


def speed(rate):
    return "slow" if rate < SLOW else "fast" if rate > FAST else ""


def listener():
    """A literal speech model (NVIDIA Parakeet CTC, CC-BY-4.0). Gives a function: 16 kHz sound, text -> what it heard, pauses."""
    import torch
    from transformers import AutoModelForCTC, AutoProcessor

    name, device = "nvidia/parakeet-ctc-0.6b", "cuda:0" if torch.cuda.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained(name)
    model = AutoModelForCTC.from_pretrained(name, dtype=torch.float32).to(device).eval()
    encode = lambda word: processor.tokenizer(word, add_special_tokens=False)["input_ids"]

    @torch.no_grad()
    def listen(x, text):
        scores = model(**processor(x, sampling_rate=16000, return_tensors="pt").to(device)).logits[0].float().log_softmax(-1)
        heard = processor.batch_decode(scores.argmax(-1)[None], skip_special_tokens=True)[0]
        return heard, pauses(x, text, scores.cpu().numpy(), encode, model.config.pad_token_id)

    return listen
