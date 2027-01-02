#!/usr/bin/env python3
"""V18: same guarded bus, benchmark FAT32 WAV."""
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
# The inverter couples SD CS to LCD CS. Keep LCD chip-select edges but
# switch the shared PC8 to input BEFORE SD select, and only drive D/C
# after SD deselect and a conservative guard. A 1k series MISO resistor is
# required for the experimental hardware in case release needs a clock.
(root/'firmware/hal/fm1_sdprobe_hw.h').write_bytes((tools/'sdprobe18_hw.h').read_bytes())
(root/'firmware/src/sdprobe18_protocol.h').write_bytes((tools/'sdprobe18_protocol.h').read_bytes())
(root/'firmware/src/sdprobe18_fat.h').write_bytes((tools/'sdprobe18_fat.h').read_bytes())
p='firmware/hal/fm1_lcd_hw.h'
edit(p,'#include "fm1_cc.h"','#include "fm1_cc.h"\n#include "fm1_time.h"')
edit(p,'    fm1_lcd_backlight_on();\n    FM1_LCD_IOMAP_CON1 |= 0x10u;\n    FM1_LCD_PC_OUT |= FM1_LCD_CS;\n    FM1_LCD_PC_OUT &= ~(FM1_LCD_DC | FM1_LCD_CLK | FM1_LCD_DO);\n    FM1_LCD_PC_DIR &= ~(FM1_LCD_CS | FM1_LCD_DC | FM1_LCD_CLK | FM1_LCD_DO);',
     """    /* Release the shared D/C pin before selecting the SD. */
    FM1_LCD_PC_DIR |= FM1_LCD_DC;
    fm1_lcd_backlight_on();
    FM1_LCD_IOMAP_CON1 |= 0x10u;
    FM1_LCD_PC_OUT |= FM1_LCD_CS;
    FM1_LCD_PC_OUT &= ~(FM1_LCD_DC | FM1_LCD_CLK | FM1_LCD_DO);
    FM1_LCD_PC_DIR &= ~(FM1_LCD_CS | FM1_LCD_CLK | FM1_LCD_DO);""")
edit(p,'FM1_INLINE void fm1_lcd_deselect(void) { FM1_LCD_PC_OUT |= FM1_LCD_CS; }',
     """FM1_INLINE void fm1_lcd_deselect(void)
{
    /* DMA is already complete at every call. No clocks during handoff. */
    FM1_LCD_PC_DIR |= FM1_LCD_DC;
    fm1_delay_us(1u);
    FM1_LCD_PC_OUT |= FM1_LCD_CS;
}
/* CS transitions still delimit LCD commands/data, as in V11/V14.
 * First deselect SD via the transistor, then wait before driving D/C.
 * The external MISO series resistor limits overlap if a card needs a
 * clock to release DO; this guard alone cannot guarantee isolation. */
FM1_INLINE void fm1_lcd_select_dc(unsigned data)
{
    FM1_LCD_PC_DIR |= FM1_LCD_DC;
    FM1_LCD_PC_OUT &= ~FM1_LCD_CS;
    if (data) FM1_LCD_PC_OUT |= FM1_LCD_DC;
    else FM1_LCD_PC_OUT &= ~FM1_LCD_DC;
    fm1_delay_us(20u);
    FM1_LCD_PC_DIR &= ~FM1_LCD_DC;
    fm1_delay_us(1u);
}""")
edit(p,'    FM1_LCD_PC_OUT &= ~FM1_LCD_DC;\n    FM1_LCD_PC_OUT &= ~FM1_LCD_CS;',
     '    fm1_lcd_select_dc(0u);')
edit(p,'    FM1_LCD_PC_OUT |= FM1_LCD_DC;\n    FM1_LCD_PC_OUT &= ~FM1_LCD_CS;',
     '    fm1_lcd_select_dc(1u);')
p='firmware/src/lcd.c'
edit(p,'static uint8_t lcd_small[64];',
       '#include "fm1_sdprobe_hw.h"\n#include "sdprobe18_protocol.h"\n#define SDPROBE18_TARGET 1\nstatic uint8_t lcd_small[64];')
# LCD initialization stays unchanged: no SD call in lcd_init().
edit(splash,'"V11 POLY"','"V18 FAST"')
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
            char sd_cmdline[]="CMD00 R1=00";
            char sd_dataline[]="DATA: 00 00";
            const char *sd_hex="0123456789ABCDEF";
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
            if(sd_result==SD_PROBE_OK) {
                char rate[24]="HZ: ", count[24]="BYTES: ", elapsed[24]="MS: ", speed[24]="B/S: ";
                draw_text_box(0,12,240,&FONT_S,"SD: READ OK",C_WHITE,1);
                draw_text_box(0,36,240,&FONT_S,
                    fat_state==FAT_OK ? "FAT32 OK" :
                    fat_state==FAT_EXFAT ? "EXFAT - NO SOPORTADO" :
                    fat_state==FAT_IO ? "FAT: READ FAIL" : "FAT32 NO DETECTADO",C_WHITE,1);
                if(fat_state==FAT_OK){
                    draw_text_box(0,60,240,&FONT_S,"TEST.WAV FAST",C_WHITE,1);
                    draw_text_box(0,82,240,&FONT_S,
                        wav_state==WAV_OK?"WAV READ OK":
                        wav_state==WAV_IO?"WAV READ FAIL":
                        wav_state==WAV_FORMAT?"WAV FORMATO INVALIDO":
                        wav_state==WAV_CHAIN?"FAT CHAIN FAIL":
                        wav_state==WAV_LIMIT?"LIMITE DE BUSQUEDA":"NO TEST.WAV",C_WHITE,1);
                    if(wav_rate){
                        fmt_int(rate+4,(int32_t)wav_rate);
                        fmt_int(count+7,(int32_t)wav_bytes);
                        fmt_int(elapsed+4,(int32_t)wav_ms);
                        draw_text_box(0,108,240,&FONT_S,rate,C_WHITE,1);
                        draw_text_box(0,128,240,&FONT_S,count,C_WHITE,1);
                        draw_text_box(0,148,240,&FONT_S,elapsed,C_WHITE,1);
                        if(wav_state==WAV_OK && wav_ms){
                            fmt_int(speed+5,(int32_t)(wav_bytes*1000u/wav_ms));
                            draw_text_box(0,168,240,&FONT_S,speed,C_WHITE,1);
                        }
                    }
                }
                draw_text_box(0,220,240,&FONT_S,"PULSA UN BOTON",C_WHITE,1);
            } else {
            draw_text_box(0,96,240,&FONT_S,
                sd_result==SD_PROBE_OK ? "SD: READ OK" :
                sd_result==SD_PROBE_CRC_FAIL ? "SD: CRC FAIL" :
                sd_result==SD_PROBE_READ_FAIL ? "SD: READ FAIL" :
                sd_result==SD_PROBE_INIT_FAIL ? "SD: INIT FAIL" : "SD: NO RESPONSE",C_WHITE,1);
            sd_cmdline[3]=(char)('0'+sd_trace_cmd/10u);
            sd_cmdline[4]=(char)('0'+sd_trace_cmd%10u);
            sd_cmdline[9]=sd_hex[sd_trace_r1>>4];
            sd_cmdline[10]=sd_hex[sd_trace_r1&15u];
            sd_dataline[6]=sd_hex[sd_trace_a>>4];
            sd_dataline[7]=sd_hex[sd_trace_a&15u];
            sd_dataline[9]=sd_hex[sd_trace_b>>4];
            sd_dataline[10]=sd_hex[sd_trace_b&15u];
            draw_text_box(0,119,240,&FONT_S,sd_cmdline,C_WHITE,1);
            draw_text_box(0,143,240,&FONT_S,sd_dataline,C_WHITE,1);
            draw_text_box(0,174,240,&FONT_S,"PULSA UN BOTON",C_WHITE,1);
            }
            lcd_sync();
            fm1_input_edges(0);
            while (!fm1_input_edges(0) && !fm1_in.buttons) { fm1_wdt_feed(); fm1_delay_ms(10); }
            while (fm1_in.buttons) { fm1_wdt_feed(); fm1_delay_ms(10); }
            fm1_input_edges(0);
            fm1_input_note_edges();
        }
    }
    lcd_fill(0, 0, 240, 240, C_BLACK);''')
print('V18: verified V17 bus, read-only canonical WAV benchmark')
