/* SPDX-License-Identifier: GPL-3.0-only
 * Experimental FM-1 adapter: LCD CS PC7 -> inverting NPN -> SD CS.
 * PC8 = shared LCD D/C and SD MISO; PC9 clock; PC10 MOSI.
 * Manual test with LCD DMA fully drained; no concurrent LCD transfer. Commands below 84 kHz
 * (6 us minimum in each half), 200 us guard at every CS transition.
 * Guarded LCD HAL restored after probe; 1k external MISO series resistance required.
 */
#pragma once
#include "fm1_gpio.h"
static uint32_t sd_saved_pu, sd_saved_pd, sd_saved_die;
static void sd_bus_start(void)
{
    sd_saved_pu=FM1_PR(FM1_PC,FM1_PU)&FM1_LCD_DC;
    sd_saved_pd=FM1_PR(FM1_PC,FM1_PD)&FM1_LCD_DC;
    sd_saved_die=FM1_PR(FM1_PC,FM1_DIE)&FM1_LCD_DC;
    /* Make D/C high impedance before selecting or driving the shared bus. */
    FM1_PR(FM1_PC,FM1_DIR)|=FM1_LCD_DC;
    FM1_PR(FM1_PC,FM1_DIE)|=FM1_LCD_DC;
    FM1_PR(FM1_PC,FM1_PD)&=~FM1_LCD_DC;
    FM1_PR(FM1_PC,FM1_PU)|=FM1_LCD_DC;
    FM1_LCD_SPI_CON=0;
    FM1_LCD_IOMAP_CON1&=~0x10u;
    FM1_LCD_PC_OUT &= ~(FM1_LCD_CS|FM1_LCD_CLK);
    FM1_LCD_PC_OUT |= FM1_LCD_DO;
    FM1_LCD_PC_DIR &= ~(FM1_LCD_CS|FM1_LCD_CLK|FM1_LCD_DO);
    fm1_delay_ms(30);
}
static void sd_bus_select(unsigned active)
{
    if(active) FM1_LCD_PC_OUT|=FM1_LCD_CS;
    else FM1_LCD_PC_OUT&=~FM1_LCD_CS;
    fm1_delay_us(200);
}
static uint8_t sd_bus_byte(uint8_t v)
{
    uint8_t r=0;
    for(unsigned i=0;i<8;i++) {
        if(v&0x80u) FM1_LCD_PC_OUT|=FM1_LCD_DO;
        else FM1_LCD_PC_OUT&=~FM1_LCD_DO;
        v<<=1;
        fm1_delay_us(6);
        FM1_LCD_PC_OUT|=FM1_LCD_CLK;
        fm1_delay_us(6);
        r=(uint8_t)((r<<1)|((FM1_PR(FM1_PC,FM1_IN)&FM1_LCD_DC)!=0u));
        FM1_LCD_PC_OUT&=~FM1_LCD_CLK;
    }
    return r;
}
/* Only used after receiving CMD17 data token with MOSI already high.
 * Short delay in 24 MHz ticks. CS handoff and commands stay unchanged. */
static uint8_t sd_receive_fast(void)
{
    uint8_t r=0;
    for(unsigned i=0;i<8;i++){
        uint32_t t=fm1_ticks();
        while((uint32_t)(fm1_ticks()-t)<4u){}
        FM1_LCD_PC_OUT|=FM1_LCD_CLK;
        t=fm1_ticks();
        while((uint32_t)(fm1_ticks()-t)<4u){}
        r=(uint8_t)((r<<1)|((FM1_PR(FM1_PC,FM1_IN)&FM1_LCD_DC)!=0u));
        FM1_LCD_PC_OUT&=~FM1_LCD_CLK;
    }
    return r;
}
static uint32_t sd_bus_ticks(void) { return fm1_ticks(); }
static void sd_bus_delay_ms(unsigned ms) { fm1_delay_ms(ms); }
static void sd_bus_feed(void) { fm1_wdt_feed(); }
static void sd_bus_finish(void)
{
    /* Protocol has already clocked a release byte with the card deselected.
     * Keep D/C as input until the LCD HAL takes it back after this delay. */
    FM1_LCD_PC_OUT &= ~(FM1_LCD_CS|FM1_LCD_CLK);
    FM1_LCD_PC_OUT |= FM1_LCD_DC|FM1_LCD_DO;
    fm1_delay_us(200);
    FM1_PR(FM1_PC,FM1_PU)=(FM1_PR(FM1_PC,FM1_PU)&~FM1_LCD_DC)|sd_saved_pu;
    FM1_PR(FM1_PC,FM1_PD)=(FM1_PR(FM1_PC,FM1_PD)&~FM1_LCD_DC)|sd_saved_pd;
    FM1_PR(FM1_PC,FM1_DIE)=(FM1_PR(FM1_PC,FM1_DIE)&~FM1_LCD_DC)|sd_saved_die;
}
