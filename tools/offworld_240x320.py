#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""OFFWORLD 0.7.0: physical 240x320 ST7789 output, logical UI/mirror 240x240.
Patch only LCD transfer coordinates/row repetition and the boot version label.
Upstream original app and DSP remain otherwise unchanged.
"""
from pathlib import Path
import hashlib
import sys

root = Path(sys.argv[1])

def replace(s, old, new):
    if s.count(old) != 1:
        raise SystemExit(f'Unexpected upstream LCD/app source: {old[:100]!r}')
    return s.replace(old, new, 1)

lcd = root / 'fm1-base/device/lcd.c'
s = lcd.read_text()
s = replace(s, '/* ST7789-class 240x240 panel on SPI1:',
'''/* Modified for a physical 240x320 ST7789 (2-inch FM-1 display), 2026-12-19.
 * Logical app and USB mirror remain 240x240. No extra full-frame buffer. */
/* ST7789-class 240x320 panel on SPI1:''')
s = replace(s, '''    lcd_sync();
    k = 240u / w * w;                       /* whole rows per transfer (narrow fills: one DMA) */''', '''    /* Mirror above receives LOGICAL coordinates. Only the real LCD uses physical rows. */
    {
        uint32_t end = y + h;
        y += y / 3u;
        h = end + end / 3u - y;
    }
    lcd_sync();
    k = 240u / w * w;                       /* whole rows per transfer (narrow fills: one DMA) */''')
s = replace(s, '''    if (!w || !h)
        return;
    lcd_window(x, y, x + w - 1u, y + h - 1u);
    lcd_data(px, w * h * 2u);
#if FM1B_MIRROR
    if (mirror_on)
        mirror_blit(x, y, w, h, px);              /* (while the DMA sends it: both only read px) */
#endif''', '''    uint32_t r = 0u, group = 3u - (y % 3u), end;
    if (!w || !h)
        return;
    end = y + h;
    lcd_window(x, y + y / 3u, x + w - 1u, end + end / 3u - 1u);
    /* Duplicate the third row of each group of 3: 240 logical -> 320 physical rows.
     * Anchor the group to the global y coordinate so the intro's two bands, the
     * animated city and partial redraws agree at every boundary. Each transfer
     * uses the ORIGINAL RAM canvas; lcd_data synchronizes the previous DMA. */
    while (r < h) {
        uint32_t n = h - r < group ? h - r : group;
        lcd_data(px + r * w, n * w * 2u);
        r += n;
        if (n == group)
            lcd_data(px + (r - 1u) * w, w * 2u);
        group = 3u;
    }
#if FM1B_MIRROR
    if (mirror_on)
        mirror_blit(x, y, w, h, px);              /* original logical buffer; no mirror protocol change */
#endif''')
lcd.write_text(s)

app = root / 'app.c'
s = app.read_text()
s = replace(s, '''            cv_text(120 - text_w(&FONT_XS, by) / 2, 108, &FONT_XS, t, RGB(170, 170, 190));''', '''            cv_text(120 - text_w(&FONT_XS, by) / 2, 108, &FONT_XS, t, RGB(170, 170, 190));
            /* Mark the unofficial display adaptation, retaining the original author and intro. */
            if (ms > 3500u) {
                const char *v = "0.7.0 MOD / 240x320";
                cv_text(120 - text_w(&FONT_XS, v) / 2, 122, &FONT_XS, v, C_CYAN);
            }''')
app.write_text(s)
