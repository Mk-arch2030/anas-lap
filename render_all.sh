#!/bin/bash
# Render every clip in the set that is not finished yet, one after another.
# Safe to stop at any time: finished clips are skipped and half-rendered shots
# are reused by the engine, so the next call carries on from here.
cd /downloads/anas-lap/effects-lab || exit 1
run () {
  local name="$1" song="$2" sections="$3" order="$4" plan="$5" end="$6"
  if [ -f "out/$name-720-final.mp4" ]; then echo "done $name"; return; fi
  local extra=""
  [ -n "$end" ] && extra="--end $end"
  echo "=== $name"
  python3 ../tools/make_clip.py --song "$song" --sections "$sections" \
    --photos "tools/orders/$order.txt" --plan "tools/plans/$plan.json" \
    --name "$name" $extra --render 2>&1 | tail -4
}
run mdhsh-verse1    songs/mdhsh.json        verse1     mdhsh-verse1    neon     36.2
run aash-verse2     songs/aash.json         verse2     aash-verse2     pip      ""
run aash-verse1     songs/aash.json         verse1     aash-verse1     triptych ""
run hnamasr-verse   songs/hnamasr-verse.json verse_trend hnamasr-verse  stone    ""
run hnamasr-chorus  songs/hnamasr.json      chorus     hnamasr-chorus  crown    ""
run mdhsh-outro     songs/mdhsh.json        outro      mdhsh-outro     gold     ""
run hnamasr-bridge  songs/hnamasr.json      bridge     hnamasr-bridge  bridge   81.5
run hnamasr-open    songs/hnamasr.json      open       hnamasr-open    night    ""
