#!/usr/bin/env python3
"""V13: two separate builds isolate LCD/SD faults; no automatic SD probe."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
mode=sys.argv[2]
assert mode in ('safe','manual')
tools=Path(__file__).parent
def edit(path, old, new):
    p=root/path
    s=p.read_text()
    assert s.count(old)==1, (path, old, s.count(old))
    p.write_text(s.replace(old,new,1))
splash='firmware/src/splash.c'
if mode=='safe':
    edit(splash,'"V11 POLY"','"V13 SAFE BOOT"')
    edit(splash,'"240x320 / NO BT"','"SD DESACTIVADA"')
    print('V13 SAFE: unmodified V11 LCD + no SD code; boot control only')
    sys.exit(0)
# The inverter couples SD CS to the LCD select: keep SD CS inactive
# except during the explicit SD operation. Do not select or clock SD on boot.
(root/'firmware/hal/fm1_sdprobe_hw.h').write_bytes((tools/'sdprobe13_hw.h').read_bytes())
(root/'firmware/src/sdprobe12_protocol.h').write_bytes((tools/'sdprobe12_protocol.h').read_bytes())
p='firmware/hal/fm1_lcd_hw.h'
edit(p,'FM1_LCD_PC_OUT |= FM1_LCD_CS;\n    FM1_LCD_PC_OUT &= ~(FM1_LCD_DC | FM1_LCD_CLK | FM1_LCD_DO);',
       'FM1_LCD_PC_OUT &= ~(FM1_LCD_CS | FM1_LCD_CLK);\n    FM1_LCD_PC_OUT |= FM1_LCD_DC | FM1_LCD_DO;')
edit(p,'FM1_INLINE void fm1_lcd_deselect(void) { FM1_LCD_PC_OUT |= FM1_LCD_CS; }',
       '/* Inverting adapter: SD CS high during UI, LCD CS low. */\nFM1_INLINE void fm1_lcd_deselect(void) { FM1_LCD_PC_OUT &= ~FM1_LCD_CS; }')
p='firmware/src/lcd.c'
edit(p,'static uint8_t lcd_small[64];',
       '#include "fm1_sdprobe_hw.h"\n#include "sdprobe12_protocol.h"\n#define SDPROBE13_TARGET 1\nstatic uint8_t lcd_small[64];')
# LCD initialization stays unchanged: no SD call in lcd_init().
edit(splash,'"V11 POLY"','"V13 SD MANUAL"')
edit(splash,'"240x320 / NO BT"','"SD: SIN PROBAR"')
edit(splash,'"PULSA UN BOTON"','"OCT+ SD / OTRO SEGUIR"')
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
            /* Restore the SPI peripheral, mapping, direction and original LCD baud. */
            fm1_lcd_hw_init();
            fm1_lcd_baud(LCD_BAUD);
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
print('V13 MANUAL: SD probe only after splash and OCT+ press; restore SPI after test')
