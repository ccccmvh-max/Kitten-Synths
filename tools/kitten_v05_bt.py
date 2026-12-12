#!/usr/bin/env python3
"""V05: isolate the flash-write path from active native Bluetooth.

Diagnostic candidate, not a proven root-cause repair. Retain the V04 audio,
SBC encoder, sample banks, track lengths and RF calibration protections.
"""
from pathlib import Path
import sys
import re

src = Path(sys.argv[1]) / "firmware/src"
hal = Path(sys.argv[1]) / "firmware/hal"

def edit(p, old, new):
    s = p.read_text()
    if s.count(old) != 1:
        raise RuntimeError(f"{p}: expected one {old!r}, found {s.count(old)}")
    p.write_text(s.replace(old, new))

# Header is included before the UI and storage code, but the radio's
# bti_busy() implementation is included later in the translation unit.
p = src / "bt/bt_audio.h"
edit(p, "static void bta_stop(void);",
     "static void bta_stop(void);\nstatic int kitten_bt_flash_blocked(void);")
p = src / "felucca.c"
edit(p, '#include "bt/bt_inq.c"', '''#include "bt/bt_inq.c"
/* Also hold writes during an asynchronous disconnect/scan shutdown. */
static int kitten_bt_flash_blocked(void)
{
    return bta.mode != BTA_OFF || bti_busy();
}''')

# Stop automatic capture/flush work while Bluetooth is enabled, so dirty
# live sections are retained in RAM and retried after Bluetooth is OFF.
p = src / "main.c"
for fn in ("autosave_tick", "sections_flush"):
    s = p.read_text()
    pattern = r"(?m)^(\s*)" + fn + r"\(\);"
    s, count = re.subn(pattern, lambda m: m.group(1) +
        "if (!kitten_bt_flash_blocked()) " + fn + "();", s)
    if count != 1:
        raise RuntimeError(f"{p}: unexpected {fn} call count {count}")
    p.write_text(s)

# Reject manual/project/editor storage before any erase or staging.
# Return an error rather than acknowledge a save that did not occur.
p = src / "storage.c"
edit(p, "    uint32_t seq, base, off;\n    int cur, rc;",
     """    uint32_t seq, base, off;
    int cur, rc;
#ifdef KITTEN_NATIVE_BT
    if (kitten_bt_flash_blocked()) return -8;
#endif""")

# Defense in depth: also protect direct app flash writers (sample banks,
# presets, OTA staging). The loader does not define KITTEN_NATIVE_BT.
p = hal / "fm1_flash.h"
edit(p, """static int fl_erase4k(uint32_t off, uint32_t *took_us)
{
    uint32_t f = irq_save();""",
     """static int fl_erase4k(uint32_t off, uint32_t *took_us)
{
#ifdef KITTEN_NATIVE_BT
    if (kitten_bt_flash_blocked()) return -8;
#endif
    uint32_t f = irq_save();""")
edit(p, """static int fl_write(uint32_t off, const uint8_t *src_ram, uint32_t n)
{
    uint32_t took;""",
     """static int fl_write(uint32_t off, const uint8_t *src_ram, uint32_t n)
{
    uint32_t took;
#ifdef KITTEN_NATIVE_BT
    if (kitten_bt_flash_blocked()) return -8;
#endif""")

# Add the runtime stage, BT mode and branch trace to the crash report.
# Use the existing 240-coordinate UI (scaled by Kitten to the 320 display).
p = src / "main.c"
edit(p, """        draw_text_box(10, 162, 220, &FONT_S, t, C_WHITE, 0);
    }
    t0 = fm1_ticks();""",
     """        draw_text_box(10, 162, 220, &FONT_S, t, C_WHITE, 0);
        str_cpy(t, "STG ", sizeof t);
        hexs(t + 4, felucca_dbg.stage);
        draw_text_box(10, 181, 220, &FONT_S, t, C_WHITE, 0);
        str_cpy(t, "BT ", sizeof t);
        hexs(t + 3, bta.mode);
        draw_text_box(10, 200, 220, &FONT_S, t, C_WHITE, 0);
        str_cpy(t, "ETM ", sizeof t);
        hexs(t + 4, c->etm[0]);
        draw_text_box(10, 219, 220, &FONT_S, t, C_WHITE, 0);
    }
    t0 = fm1_ticks();""")
print("V05: active Bluetooth defers autosave and live-section flush; flash writes fail closed; crash adds stage, BT mode, ETM0.")
