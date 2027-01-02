#!/usr/bin/env python3
"""Apply only the read-only, boot-time microSD test to reconstructed V11."""
from pathlib import Path
import sys
root=Path(sys.argv[1] if len(sys.argv)>1 else 'sloop')
tools=Path(__file__).parent
def edit(path, old, new):
    p=root/path
    s=p.read_text()
    assert s.count(old)==1, (path, old, s.count(old))
    p.write_text(s.replace(old,new,1))
(root/'firmware/hal/fm1_sdprobe_hw.h').write_bytes((tools/'sdprobe12_hw.h').read_bytes())
(root/'firmware/src/sdprobe12_protocol.h').write_bytes((tools/'sdprobe12_protocol.h').read_bytes())
p='firmware/hal/fm1_lcd_hw.h'
edit(p,'FM1_LCD_PC_OUT |= FM1_LCD_CS;\n    FM1_LCD_PC_OUT &= ~(FM1_LCD_DC | FM1_LCD_CLK | FM1_LCD_DO);',
       'FM1_LCD_PC_OUT &= ~(FM1_LCD_CS | FM1_LCD_CLK);\n    FM1_LCD_PC_OUT |= FM1_LCD_DC | FM1_LCD_DO;')
edit(p,'FM1_INLINE void fm1_lcd_deselect(void) { FM1_LCD_PC_OUT |= FM1_LCD_CS; }',
       '/* SD CS must remain high after the test: LCD selected even when idle. */\nFM1_INLINE void fm1_lcd_deselect(void) { FM1_LCD_PC_OUT &= ~FM1_LCD_CS; }')
p='firmware/src/lcd.c'
edit(p,'static uint8_t lcd_small[64];',
       '#include "fm1_sdprobe_hw.h"\n#include "sdprobe12_protocol.h"\n#define SDPROBE12_TARGET 1\nstatic uint8_t sdprobe_result;\nstatic uint8_t lcd_small[64];')
edit(p,'    fm1_lcd_hw_init();','    sdprobe_result=sd_probe_boot();\n    fm1_lcd_hw_init();')
p='firmware/src/splash.c'
edit(p,'"V11 POLY"','"V12 SD TEST"')
# Host UI tests do not include the LCD HAL. Keep the text fallback there.
edit(p,'    draw_text_box(0,141,240,&FONT_S,"240x320 / NO BT",C_WHITE,1);',
     '''#ifdef SDPROBE12_TARGET
    draw_text_box(0,141,240,&FONT_S,
        sdprobe_result==SD_PROBE_OK ? "SD: READ OK" :
        sdprobe_result==SD_PROBE_CRC_FAIL ? "SD: CRC FAIL" :
        sdprobe_result==SD_PROBE_READ_FAIL ? "SD: READ FAIL" :
        sdprobe_result==SD_PROBE_INIT_FAIL ? "SD: INIT FAIL" : "SD: NO RESPONSE",C_WHITE,1);
#else
    draw_text_box(0,141,240,&FONT_S,"240x320 / NO BT",C_WHITE,1);
#endif''')
print('V12: SD initialisation before LCD, low-speed read-only sector CRC, LCD keeps card deselected')
