#!/bin/bash
cd /downloads/anas-lap/effects-lab || exit 1
gen () {
  local name="$1" song="$2" sections="$3" order="$4" plan="$5" end="$6"
  echo "=== $name"
  local extra=""
  [ -n "$end" ] && extra="--end $end"
  python3 ../tools/make_clip.py --song "$song" --sections "$sections" \
    --photos "tools/orders/$order.txt" --plan "tools/plans/$plan.json" \
    --name "$name" $extra 2>&1 | tail -12
}
gen mdhsh-verse1   songs/mdhsh.json  verse1     mdhsh-verse1   neon     36.2
gen aash-chorus1   songs/aash.json   chorus1    aash-chorus1   triptych ""
gen hnamasr-verse  songs/hnamasr.json verse     hnamasr-verse  stone    ""
gen mdhsh-outro    songs/mdhsh.json  outro      mdhsh-outro    gold     ""
gen aash-verse2    songs/aash.json   verse2,chorus2 aash-verse2 pip     ""
gen hnamasr-chorus songs/hnamasr.json chorus    hnamasr-chorus crown    ""
gen hnamasr-bridge songs/hnamasr.json bridge    hnamasr-bridge bridge   ""
