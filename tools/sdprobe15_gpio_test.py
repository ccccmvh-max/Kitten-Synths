#!/usr/bin/env python3
"""Exercise the actual patched LCD HAL against mocked registers and timer."""
from pathlib import Path
import re,sys,subprocess,tempfile
p=Path(sys.argv[1])/'firmware/hal/fm1_lcd_hw.h'
s=p.read_text()
s=s.replace('#include "fm1_cc.h"','#define FM1_INLINE static inline')
s=s.replace('#include "fm1_time.h"','static void fm1_delay_us(uint32_t us);')
s,n=re.subn(r'^#define (FM1_LCD_[A-Z0-9_]+) \(\*\(volatile uint32_t \*\)0x[0-9A-Fa-f]+u\)$',r'static volatile uint32_t \1;',s,flags=re.M)
assert n>=10,n
s+="""\n#include <assert.h>
#include <stdio.h>
static unsigned guards, mode;
static void fm1_delay_us(uint32_t us)
{
    if (us==20u) {
        assert(!(FM1_LCD_PC_OUT&FM1_LCD_CS));
        assert(FM1_LCD_PC_DIR&FM1_LCD_DC);
        ++guards;
    } else {
        assert(us==1u);
        assert(!(FM1_LCD_PC_OUT&FM1_LCD_CS));
        if (mode==1) assert(!(FM1_LCD_PC_DIR&FM1_LCD_DC));
        else assert(FM1_LCD_PC_DIR&FM1_LCD_DC);
    }
}
int main(void)
{
    FM1_LCD_PC_DIR=0xffffffffu;
    fm1_lcd_hw_init();
    assert(FM1_LCD_PC_OUT&FM1_LCD_CS);
    assert(FM1_LCD_PC_DIR&FM1_LCD_DC);
    assert(!(FM1_LCD_PC_DIR&(FM1_LCD_CS|FM1_LCD_CLK|FM1_LCD_DO)));
    mode=1; fm1_lcd_send_cmd(0x2a);
    assert(!(FM1_LCD_PC_OUT&(FM1_LCD_CS|FM1_LCD_DC)));
    assert(!(FM1_LCD_PC_DIR&FM1_LCD_DC));
    assert(FM1_LCD_SPI_BUF==0x2a);
    mode=0; fm1_lcd_deselect();
    assert(FM1_LCD_PC_OUT&FM1_LCD_CS);
    assert(FM1_LCD_PC_DIR&FM1_LCD_DC);
    unsigned char data[4]={1,2,3,4};
    mode=1; fm1_lcd_send_data(data,4);
    assert(!(FM1_LCD_PC_OUT&FM1_LCD_CS));
    assert(FM1_LCD_PC_OUT&FM1_LCD_DC);
    assert(!(FM1_LCD_PC_DIR&FM1_LCD_DC));
    assert(FM1_LCD_SPI_CNT==4);
    mode=0; fm1_lcd_deselect();
    assert(FM1_LCD_PC_OUT&FM1_LCD_CS);
    assert(FM1_LCD_PC_DIR&FM1_LCD_DC);
    assert(guards==2);
    puts("V15 GPIO MOCK: CS transitions, input at idle, 20 us select guard, command and data PASS");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as d:
    f=Path(d)/'gpio_test.c';f.write_text(s)
    exe=Path(d)/'gpio_test'
    subprocess.run(['cc','-std=c99','-O2','-Wall','-Wextra','-Wno-unused-function','-Wno-unused-variable',str(f),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
