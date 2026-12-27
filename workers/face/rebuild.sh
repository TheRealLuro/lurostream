#!/bin/bash
# Rebuilds the live picture of the owner from their own clips and photos. Everything stays on this PC. Takes about ten minutes.
#   data/avatar/real/source/*.mp4    talking clips named after the outfit and a number (grey1.mp4), 1920x1080 at 25 pictures a second, only the owner in the picture (make_clip below)
#   data/avatar/real/stills/*.png    one seated photo for each outfit without a clip (black.png), cut the same way
#   pictures/<expression>/           expression photos, only read
# Needs tools/ditto (github.com/antgroup/ditto-talkinghead, folder core and LICENSE, commit c3e47ee) and models/ditto (digital-avatar/ditto-talkinghead).
# make_clip: ffmpeg -i in.mp4 -vf "crop=3392:1908:448:240,scale=1920:1080:flags=lanczos,fps=25" -c:v libx264 -crf 14 out.mp4      (the crop leaves out whoever sits at the left)
cd "$(dirname "$0")/../.." || exit 1
export PYTHONUTF8=1
here=workers/face code=tools/ditto models=models/ditto real=data/avatar/real
run() { uv run --quiet --script "$here/$1.py" "${@:2}"; }
mkdir -p $real/prep $real/moods $real/live
[ -f "$(find $models -name '*hubert*_half.onnx' | head -1)" ] || run half $models || exit 1
for f in $real/source/*.mp4; do n=$(basename "$f" .mp4); [ -f $real/prep/$n.npz ] || run prep $code $models "$f" $real/prep/$n.npz || exit 1; done
for look in $(ls $real/source | sed 's/[0-9]*\.mp4$//' | sort -u); do
  clips=; for f in $real/source/$look*.mp4; do clips="$clips $f=$real/prep/$(basename "$f" .mp4).npz"; done; run pack $real/live $look $clips || exit 1
done
for f in $real/stills/*.png; do n=$(basename "$f" .png); ls $real/source/$n*.mp4 > /dev/null 2>&1 && continue; [ -f $real/stills/$n.npz ] || run prep $code $models $real/stills/$n.npz "$f" || exit 1; run pack $real/live $n "$f=$real/stills/$n.npz" || exit 1; done
mood() { [ -f "$real/moods/$1.npz" ] || find "pictures/$2" -type f | sort | awk '{a[NR]=$0} END{s=NR/14; if(s<1)s=1; for(i=1;i<=NR;i+=s) print a[int(i)]}' | tr '\n' '\0' | xargs -0 uv run --quiet --script $here/prep.py $code $models "$real/moods/$1.npz"; }
mood neu neu; mood laugh laugh; mood angry angry; mood surprised suprised; mood smirk smirk; mood smile "small smile"
run lips $code $models $real/source $real/prep $real/lips.npz && run fit $real/lips.npz $real/moods $real/you.npz && run live --rest $code $models $real/live $real/you.npz
