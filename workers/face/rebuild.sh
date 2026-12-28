#!/bin/bash
# Rebuilds the live picture of the owner from their own clips and photos. Everything stays on this PC. Takes about ten minutes, and about eight more for every 15 minutes of new video.
#   data/sessions/*.mkv              what the hub's Collect tab filmed. session.py makes the next two from each one, once
#   data/avatar/real/heard/          sound and face of every recording, named so that clips filmed the same way differ only in the last number. The mouth learns from these
#   data/avatar/real/source/*.mp4    clips to draw over, named after the outfit and a number (grey1.mp4), 1920x1080 at 25 pictures a second, only the owner in the picture (make_clip below)
#   data/avatar/real/stills/*.png    one seated photo for each outfit without a clip (black.png), cut the same way
#   pictures/<expression>/           expression photos, only read
#   data/avatar/real/mesh/*.npz      where the 478 face points sit on the mesh (match), and the owner's body fit (body), from workers/avatar
# Needs models/mhr, tools/ditto (github.com/antgroup/ditto-talkinghead, folder core and LICENSE, commit c3e47ee) and models/ditto (digital-avatar/ditto-talkinghead).
# make_clip: uv run --script workers/face/smooth.py <recording> data/avatar/real/source/grey4.mp4 iw*.8833:ih*.8833:iw*.1167:ih*.1111
#            (evens out the webcam's timing; the crop is the bright frame in the hub's Collect tab. session.py does this by itself for what Collect films)
cd "$(dirname "$0")/../.." || exit 1
export PYTHONUTF8=1
here=workers/face code=tools/ditto models=models/ditto real=data/avatar/real
run() { uv run --quiet --script "$here/$1.py" "${@:2}"; }
mkdir -p $real/prep $real/moods $real/live $real/heard
run session $code $models data || exit 1
[ -f "$(find $models -name '*hubert*_half.onnx' | head -1)" ] || run half $models || exit 1
for f in $real/source/*.mp4; do n=$(basename "$f" .mp4); [ -f $real/prep/$n.npz ] || run prep $code $models "$f" $real/prep/$n.npz || exit 1; done
for f in $real/stills/*.png; do n=$(basename "$f" .png); [ -f $real/stills/$n.npz ] || run prep $code $models $real/stills/$n.npz "$f" || exit 1; done
mood() { [ -f "$real/moods/$1.npz" ] || find "pictures/$2" -type f | sort | awk '{a[NR]=$0} END{s=NR/14; if(s<1)s=1; for(i=1;i<=NR;i+=s) print a[int(i)]}' | tr '\n' '\0' | xargs -0 uv run --quiet --script $here/prep.py $code $models "$real/moods/$1.npz"; }
mood neu neu; mood laugh laugh; mood angry angry; mood surprised suprised; mood smirk smirk; mood smile "small smile"
known=; for f in $real/heard/*.npz $real/prep/*.npz $real/stills/*.npz; do known="$known $(basename "$f" .npz)=$f"; done; for f in $real/moods/*.npz; do known="$known photo-$(basename "$f" .npz)=$f"; done
run mesh models/mhr/mhr_model.pt $real/mesh/match.npz $real/mesh/body.npz $real/mesh.npz $known || exit 1
for look in $(ls $real/source | sed 's/[0-9]*\.mp4$//' | sort -u); do
  clips=; for f in $real/source/$look*.mp4; do clips="$clips $f=$real/prep/$(basename "$f" .mp4).npz"; done; run pack $real/live $real/mesh.npz $look $clips || exit 1
done
for f in $real/stills/*.png; do n=$(basename "$f" .png); ls $real/source/$n*.mp4 > /dev/null 2>&1 && continue; run pack $real/live $real/mesh.npz $n "$f=$real/stills/$n.npz" || exit 1; done
pairs=; for f in $real/heard/*.npz; do pairs="$pairs ${f%.npz}.m4a=$f"; done
run lips $code $models $real/lips.npz $pairs && run fit $real/lips.npz $real/mesh.npz $real/you.npz && run live --rest $code $models $real/live $real/you.npz
