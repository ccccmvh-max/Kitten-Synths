#!/usr/bin/env python3
"""V14: original LCD CS timing, explicit SD bus probe with no card inserted."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
tools=Path(__file__).parent
def edit(path, old, new):
    p=root/path
    s=p.read_text()
    assert s.count(old)==1, (path, old, s.count(old))
    p.write_text(s.replace(old,new,1))
splash='firmware/src/splash.c'
# Keep the entire LCD HAL byte-for-byte identical to V13 SAFE / V11.
# This build is ONLY for a no-card diagnostic with the inverted-CS adapter.
# During normal LCD idle, SD CS is asserted, so a present card can contend
# with the display D/C output. A card must NOT be inserted with this build.
lcd_hal=root/'firmware/hal/fm1_lcd_hw.h'
lcd_original=lcd_hal.read_bytes()
(root/'firmware/hal/fm1_sdprobe_hw.h').write_bytes((tools/'sdprobe14_hw.h').read_bytes())
(root/'firmware/src/sdprobe12_protocol.h').write_bytes((tools/'sdprobe12_protocol.h').read_bytes())
p='firmware/src/lcd.c'
edit(p,'static uint8_t lcd_small[64];',
       '#include "fm1_sdprobe_hw.h"\n#include "sdprobe12_protocol.h"\n#define SDPROBE14_TARGET 1\nstatic uint8_t lcd_small[64];')
# LCD initialization stays unchanged: no SD call in lcd_init().
edit(splash,'"V11 POLY"','"V14 SD TEST"')
edit(splash,'"240x320 / NO BT"','"SD: SIN TARJETA"')
edit(splash,'"PULSA UN BOTON"','"OCT+ TEST / OTRO SEGUIR"')
p='firmware/src/main.c'
edit(p,'    {   /* Wait for a fresh panel-button press and release; feed watchdog. */',
       '    {   /* Wait for a fresh panel-button press and release; feed watchdog. */\n        uint32_t sd_press;')
edit(p,'        while (!fm1_input_edges(0) && !fm1_in.buttons) {',
       '        while (!(sd_press = fm1_input_edges(0) | fm1_in.buttons)) {')
# Test only after a deliberate press/release, when all system timers and LCD are initialized.
edit(p,'        fm1_input_note_edges();\n    }\n    lcd_fill(0, 0, 240, 240, C_BLACK);',
       '''        fm1_input_note_edges();
        if (sd_press == (1u << panel.btn[B_OCTUP])) {
            uint8_t sd_result;
            lcd_fill(0, 0, 240, 240, C_BLACK);
            draw_text_box(0,96,240,&FONT_S,"SD: PROBANDO...",C_WHITE,1);
            lcd_sync();
            sd_result = sd_probe_boot();
            /* The shared clocks may have disturbed the LCD command parser.
             * Fully restore the original SPI mapping and perform its existing
             * panel reset/init sequence after the explicitly requested probe. */
            fm1_wdt_feed();
            lcd_init();
            fm1_wdt_feed();
            lcd_fill(0,0,240,240,C_BLACK);
            draw_text_box(0,96,240,&FONT_S,
                sd_result==SD_PROBE_OK ? "SD: READ OK" :
                sd_result==SD_PROBE_CRC_FAIL ? "SD: CRC FAIL" :
                sd_result==SD_PROBE_READ_FAIL ? "SD: READ FAIL" :
                sd_result==SD_PROBE_INIT_FAIL ? "SD: INIT FAIL" : "SD: NO RESPONSE",C_WHITE,1);
            draw_text_box(0,140,240,&FONT_S,"PULSA UN BOTON",C_WHITE,1);
            lcd_sync();
            fm1_input_edges(0);
            while (!fm1_input_edges(0) && !fm1_in.buttons) { fm1_wdt_feed(); fm1_delay_ms(10); }
            while (fm1_in.buttons) { fm1_wdt_feed(); fm1_delay_ms(10); }
            fm1_input_edges(0);
            fm1_input_note_edges();
        }
    }
    lcd_fill(0, 0, 240, 240, C_BLACK);''')
assert lcd_hal.read_bytes()==lcd_original
print('V14: original LCD HAL byte-identical; explicit no-card test only; full LCD reinit after probe')
