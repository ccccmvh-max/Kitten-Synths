#!/usr/bin/env python3
"""V08 diagnostic: hold CPU1 DSP job gate for the entire BT session.
CPU1 remains physically running; do not halt/reset it. Preserve V07 IRQ
workaround, flash protection, audio format and project layout.
"""
from pathlib import Path
import sys
src=Path(sys.argv[1])/"firmware/src"

def edit(p,old,new):
    s=p.read_text()
    if s.count(old)!=1:
        raise RuntimeError(f"{p}: expected one {old!r}, found {s.count(old)}")
    p.write_text(s.replace(old,new))

p=src/"bt/bt_audio.c"
# V06 could reopen the DSP gate during a momentarily idle radio, even
# before AVDTP setup completed. Never reopen it with BT enabled in V08.
edit(p,"    if (bti_busy() && bta_state() != BTA_S_STREAMING) {",
       "    if (bta.mode != BTA_OFF || bti_busy()) {")
# Apply the gate before enabling BT or queueing a page (not after).
edit(p,"    bta.mode = (uint8_t)m;",
       "    if (m != BTA_OFF) kitten_bt_quiet_begin();\n    bta.mode = (uint8_t)m;")
edit(p,"    ble_cpy(kitten_bt_pair_addr, a, 6);",
       "    kitten_bt_quiet_begin();\n    ble_cpy(kitten_bt_pair_addr, a, 6);")
# The existing V06 400ms idle delay applies only after BT OFF now.
# CPU1 remains alive and reports BT WAIT until the gate reopens.
print("V08: CPU1 DSP gated before BT ON and until BT OFF + 400ms radio idle; physical CPU1 unchanged.")
