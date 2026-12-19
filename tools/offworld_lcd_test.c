/* SPDX-License-Identifier: MPL-2.0 */
/* The actual patched device/lcd.c, with a DMA/ST7789 and the logical USB mirror modeled on host. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define FM1B_MIRROR 1
#define FM1B_SD 0
#define FM1B_LCD_PANEL 0
static uint16_t screen[320*240], mirror[240*240], source[240*240];
static uint8_t cmd;
static uint32_t x0,x1,y0,y1,at,limit;
static const uint8_t *pending;
static uint32_t bytes;
static void fm1_lcd_send_cmd(uint8_t c) {
    assert(!pending);
    if(cmd==0x2c) assert(at==limit);
    cmd=c;
    if(cmd==0x2c) {assert(x0<=x1 && x1<240 && y0<=y1 && y1<320);at=0;limit=(x1-x0+1)*(y1-y0+1);}
}
static void fm1_lcd_send_data(const void *p,uint32_t n) { assert(!pending && n);pending=p;bytes=n; }
static void fm1_lcd_wait(void) {
    if(!pending) return;
    const uint8_t *p=pending;
    if(cmd==0x2a || cmd==0x2b) {
        assert(bytes==4);uint32_t a=(p[0]<<8)|p[1],b=(p[2]<<8)|p[3];
        if(cmd==0x2a){x0=a;x1=b;}else{y0=a;y1=b;}
    } else if(cmd==0x2c) {
        assert(bytes%2==0);uint32_t w=x1-x0+1;
        for(uint32_t i=0;i<bytes;i+=2){
            assert(at<limit);uint16_t v;memcpy(&v,p+i,2);screen[(y0+at/w)*240+x0+at%w]=v;at++;
        }
    }
    pending=0;bytes=0;
}
static void fm1_lcd_deselect(void) {assert(!pending);}
static void fm1_lcd_hw_init(void) {}
static void fm1_lcd_baud(uint32_t x) {(void)x;}
#include "fm1-base/device/lcd.c"
static void mirror_blit(uint32_t x,uint32_t y,uint32_t w,uint32_t h,const uint16_t *p){
    assert(x+w<=240 && y+h<=240);
    for(uint32_t i=0;i<h;i++) memcpy(&mirror[(y+i)*240+x],p+i*w,2*w);
}
static void mirror_fill(uint32_t x,uint32_t y,uint32_t w,uint32_t h,uint16_t c){
    assert(x+w<=240 && y+h<=240);uint16_t sw=(uint16_t)((c>>8)|(c<<8));
    for(uint32_t j=0;j<h;j++) for(uint32_t i=0;i<w;i++) mirror[(y+j)*240+x+i]=sw;
}
static uint32_t scale(uint32_t y){return y+y/3;}
static void verify(uint32_t x,uint32_t y,uint32_t w,uint32_t h){
    lcd_sync();assert(at==limit);
    assert(x0==x && x1==x+w-1 && y0==scale(y) && y1==scale(y+h)-1);
    for(uint32_t j=y;j<y+h;j++) for(uint32_t py=scale(j);py<scale(j+1);py++)
        for(uint32_t i=x;i<x+w;i++) assert(screen[py*240+i]==mirror[j*240+i]);
}
int main(void){
    mirror_on=1;
    for(uint32_t y=0;y<240;y++) for(uint32_t x=0;x<240;x++) source[y*240+x]=(uint16_t)(y*257+x+1);
    /* The same 144+96 intro bands, and 24+120+96 running UI regions. */
    memset(screen,0xCC,sizeof screen);lcd_fill(0,0,240,240,0);verify(0,0,240,240);
    lcd_blit(0,0,240,144,source);verify(0,0,240,144);
    lcd_blit(0,144,240,96,source+144*240);verify(0,144,240,96);
    for(uint32_t i=0;i<240;i++) assert(mirror[239*240+i]==source[239*240+i] && screen[319*240+i]==source[239*240+i]);
    lcd_blit(0,24,240,120,source+24*240);verify(0,24,240,120);
    /* Every possible vertical partial rectangle, all group offsets and final row. */
    for(uint32_t y=0;y<240;y++) for(uint32_t h=1;h<=240-y;h++){
        lcd_blit(123,y,1,h,source);verify(123,y,1,h);
        lcd_fill(123,y,1,h,(uint16_t)(0x2367+y+h));verify(123,y,1,h);
    }
    lcd_fill(238,237,10,10,0xF800);verify(238,237,2,3);
    lcd_blit(0,239,240,1,source);verify(0,239,240,1);
    /* Physical screen extends to row 319; mirror protocol remains exactly 240 rows. */
    printf("ST7789 240x320: all %u vertical intervals, intro bands, city, edits, clipped fills, deferred DMA and 240x240 mirror PASS\n",240*241/2);
    return 0;
}
