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
static void sd_bus_finish(void);
#include "sdprobe12_protocol.h"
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
    switch(c) {
    case 0: assert(!arg && cmd[5]==0x95); reply(1);break;
    case 8: assert(arg==0x1aa&&cmd[5]==0x87);if(mode==3){reply(5);break;}
      reply(1);reply(0);reply(0);reply(1);reply(0xaa);break;
    case 55: app=1;reply(1);break;
    case 41: assert(app);app=0;assert(arg==(mode==3?0u:0x40000000u));
      reply(mode==4||acmd++==0?1:0);break;
    case 58: reply(0);reply(mode==3?0x80:0xc0);reply(0xff);reply(0x80);reply(0);break;
    case 16: assert(mode==3&&arg==512);reply(0);break;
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
    const unsigned expect[]={SD_PROBE_OK,SD_PROBE_NO_RESPONSE,SD_PROBE_CRC_FAIL,SD_PROBE_OK,SD_PROBE_INIT_FAIL,SD_PROBE_READ_FAIL};
    for(mode=0;mode<6;mode++){uint8_t got=sd_probe_boot();assert(got==expect[mode]);assert(done);assert(reads==(mode==0||mode==2||mode==3||mode==5));printf("SD mock case %u: status %u PASS\n",mode,got);}
}
