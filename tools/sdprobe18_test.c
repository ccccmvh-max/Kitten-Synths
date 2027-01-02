/* SPDX-License-Identifier: GPL-3.0-only */
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
static void sd_bus_start(void);
static void sd_bus_select(unsigned active);
static uint8_t sd_bus_byte(uint8_t v);
static void sd_bus_delay_ms(unsigned ms) {(void)ms;}
static void sd_bus_feed(void) {}
static uint32_t sd_bus_ticks(void) {return 0;}
static void sd_bus_finish(void);
static unsigned fast_calls;
static uint8_t sd_receive_fast(void){fast_calls++;return sd_bus_byte(0xff);}
#include "sdprobe18_protocol.h"
static unsigned sel, initial, n, pos, len, mode, acmd, app, done, reads;
static uint8_t cmd[6], buf[520];
static void sd_bus_start(void) {sel=initial=n=pos=len=acmd=app=done=reads=0;}
static void sd_bus_select(unsigned active) {
    if(active) assert(initial>=10);
    else assert(pos==len || mode==4);
    sel=active; n=pos=len=0;
}
static void sd_bus_finish(void) {assert(!sel);done=1;}
static void reply(uint8_t b) {buf[len++]=b;}
static void respond(void) {
    unsigned c=cmd[0]&63; uint32_t arg=((uint32_t)cmd[1]<<24)|((uint32_t)cmd[2]<<16)|((uint32_t)cmd[3]<<8)|cmd[4];
    assert(c==0||c==8||c==55||c==41||c==58||c==16||c==17);
    if(mode==1)return; /* absent */
    if(mode==6 && c==8){reply(1);reply(0);reply(0);reply(1);reply(0xbb);return;}
    if(mode==7 && c==55){reply(5);return;}
    if(mode==8 && c==58){reply(0);reply(0);reply(0xff);reply(0);reply(0);return;}
    if(mode==9 && c==16){reply(4);return;}
    if(mode==10 && c==41){assert(app);app=0;reply(acmd++<150?1:0);return;}
    if(mode==11 && c==8)return;
    switch(c) {
    case 0: assert(!arg && cmd[5]==0x95); reply(1);break;
    case 8: assert(arg==0x1aa&&cmd[5]==0x87);if((mode==3||mode==9)){reply(5);break;}
      reply(1);reply(0);reply(0);reply(1);reply(0xaa);break;
    case 55: app=1;reply(1);break;
    case 41: assert(app);app=0;assert(arg==((mode==3||mode==9)?0u:0x40000000u));
      reply(mode==4||acmd++==0?1:0);break;
    case 58: reply(0);reply((mode==3||mode==9)?0x80:0xc0);reply(0xff);reply(0x80);reply(0);break;
    case 16: assert((mode==3||mode==9)&&arg==512);reply(0);break;
    case 17: {
      assert(!arg);reads++;reply(0);
      if(mode==5)break; /* timeout, no data token */
      reply(0xff);reply(0xfe);uint16_t crc=0;
      for(unsigned j=0;j<512;j++){uint8_t v=(uint8_t)(j*31u+7u);reply(v);crc=sd_crc16(crc,v);}
      reply((uint8_t)(crc>>8));reply((uint8_t)(crc^(mode==2?1:0)));break;
    }
    }
}
static uint8_t sd_bus_byte(uint8_t v) {
    if(!sel) {assert(v==0xff);initial++;return 0xff;}
    if(pos<len){assert(v==0xff);return buf[pos++];}
    if(n==0){if(v==0xff)return 0xff;assert((v&0xc0)==0x40);}
    if(n<6){cmd[n++]=v;if(n==6)respond();}
    else assert(v==0xff);
    return 0xff;
}
int main(void) {
    const char *check="123456789";uint16_t crc=0;for(unsigned i=0;i<9;i++)crc=sd_crc16(crc,check[i]);assert(crc==0x31c3);
    const unsigned expect[]={4,0,3,4,1,2,1,1,1,1,4,1};
    const unsigned command[]={17,0,17,17,41,17,8,55,58,16,17,8};
    const unsigned r1[]={0,255,0,0,1,0,1,5,0,4,0,255};
    for(mode=0;mode<12;mode++){
        uint8_t got=sd_probe_boot();
        assert(!sd_fast);
        assert(got==expect[mode] && done);
        assert(reads==(mode==0||mode==2||mode==3||mode==5||mode==10));
        assert(sd_trace_cmd==command[mode] && sd_trace_r1==r1[mode]);
        if(mode==4)assert(sd_trace_b==250);
        if(mode==6)assert(sd_trace_b==0xbb);
        printf("case %u status %u CMD%02u R1=%02X DATA %02X %02X PASS\n",mode,got,sd_trace_cmd,sd_trace_r1,sd_trace_a,sd_trace_b);
    }

    mode=0;sd_bus_start();initial=16;sd_fast=1;
    assert(sd_read_sector(0)==SD_PROBE_OK && fast_calls==512);
    mode=2;
    assert(sd_read_sector(0)==SD_PROBE_CRC_FAIL && fast_calls==1024);
    puts("Fast payload and CRC rejection PASS");
}
