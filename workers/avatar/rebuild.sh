#!/bin/sh
# Rebuilds the live body (data/avatar/live) from the shape and pictures kept in data/avatar/build. Takes about two minutes.
# Steps before this one, only needed for new photos: cut, parts, face -> match2 -> fit2 -> build -> skin (once per shirt) -> pose -> marks.
# scan: photos 116 (front), 143 and 110 (sides) become the skin. shirt: photo 85 becomes the grey shirt. The numbers are those in fit2.npz.
# rebuild.sh [output folder]
cd "$(dirname "$0")/../.." || exit 1
here=workers/avatar model=models/mhr/mhr_model.pt work=data/avatar/build out="${1:-data/avatar/live}"
export PYTHONUTF8=1
uv run --quiet --script $here/dress.py $model $work $work/av/hero_in.npz $work/av/hero.npz &&
uv run --quiet --script $here/dress.py $model $work $work/av/shirt_in.npz $work/av/shirt.npz &&
uv run --quiet --script $here/paint.py $work &&
uv run --quiet --script $here/scan.py $model $work $work/match/match.npz $work/marks.npz $work/av/scan.png 116 143 110 &&
uv run --quiet --script $here/light.py $work/av/hero.npz $work/av/scan.png $work/av/skin.png $work/av/relief.png &&
uv run --quiet --script $here/tone.py $work/av/hero.npz $work/av/skin.png $work/av/skin_tone.png $work/av/irises.json &&
uv run --quiet --script $here/shirt.py $model $work $work/av/shirt.npz 85 greytshirt $work/av/greytshirt.png &&
uv run --quiet --script $here/export.py $model $work "$out"
