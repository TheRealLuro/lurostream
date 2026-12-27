#!/bin/sh
# Rebuilds the live body (data/avatar/live) from the shape and pictures kept in data/avatar/build. Takes about half a minute.
# Steps before this one, only needed for new photos: cut, parts, face -> match2 -> fit2 -> build -> skin (once per shirt) -> pose.
# rebuild.sh [output folder]
cd "$(dirname "$0")/../.." || exit 1
here=workers/avatar model=models/mhr/mhr_model.pt work=data/avatar/build out="${1:-data/avatar/live}"
export PYTHONUTF8=1
uv run --quiet --script $here/dress.py $model $work $work/av/hero_in.npz $work/av/hero.npz &&
uv run --quiet --script $here/paint.py $work &&
uv run --quiet --script $here/export.py $model $work "$out"
