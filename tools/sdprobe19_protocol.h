/* SPDX-License-Identifier: GPL-3.0-only
 * Kitten V18 read-only microSD and FAT32 diagnostic with command and R1 tracing.
 * Bus hooks: sd_bus_start, sd_bus_select, sd_bus_byte, sd_bus_delay_ms,
 * sd_bus_feed, sd_bus_finish. Never sends a write or erase command.
 */
enum { SD_PROBE_NO_RESPONSE, SD_PROBE_INIT_FAIL, SD_PROBE_READ_FAIL,
       SD_PROBE_CRC_FAIL, SD_PROBE_OK };

/* Last command, exact R1 and two stage-specific diagnostic bytes. */
static uint8_t sd_trace_cmd, sd_trace_r1, sd_trace_a, sd_trace_b;
static void sd_release(void)
{
    sd_bus_select(0);
    (void)sd_bus_byte(0xff);
}
static uint8_t sd_command(uint8_t command, uint32_t arg, uint8_t crc)
{
    uint8_t r = 0xff;
    sd_trace_cmd=command;
    sd_trace_r1=sd_trace_a=sd_trace_b=0xff;
    sd_bus_select(1);
    (void)sd_bus_byte(0xff);
    (void)sd_bus_byte(0x40u | command);
    for (int i = 24; i >= 0; i -= 8)
        (void)sd_bus_byte((uint8_t)(arg >> i));
    (void)sd_bus_byte(crc);
    for (unsigned i = 0; i < 16; ++i) {
        r = sd_bus_byte(0xff);
        if (!(r & 0x80u)) break;
    }
    sd_trace_r1=r;
    return r;
}
static uint8_t sd_cmd_release(uint8_t cmd, uint32_t arg, uint8_t crc)
{
    uint8_t r = sd_command(cmd,arg,crc);
    sd_release();
    return r;
}
static uint16_t sd_crc16(uint16_t crc, uint8_t v)
{
    crc ^= (uint16_t)v << 8;
    for (unsigned i=0;i<8;i++)
        crc=(uint16_t)((crc << 1) ^ ((crc & 0x8000u) ? 0x1021u : 0));
    return crc;
}
static uint8_t sd_fast;
static uint8_t sd_sector[512], sd_block_address;
static uint8_t sd_read_sector(uint32_t lba)
{
    uint8_t result=SD_PROBE_READ_FAIL, r;
    uint16_t crc=0,got;
    if(!sd_block_address && lba>0x007fffffu)return result;
    if(sd_command(17,sd_block_address?lba:lba*512u,1)!=0)goto out;
    for(unsigned i=0;i<1600;i++){
        r=sd_bus_byte(0xff);
        if(r!=0xff)break;
        if(!(i&255u))sd_bus_feed();
    }
    sd_trace_a=r;
    if(r!=0xfe)goto out;
    for(unsigned i=0;i<512;i++){
        if(!(i&63u))sd_bus_feed();
        sd_sector[i]=sd_fast ? sd_receive_fast() : sd_bus_byte(0xff);
        crc=sd_crc16(crc,sd_sector[i]);
    }
    got=(uint16_t)sd_bus_byte(0xff)<<8;
    got|=sd_bus_byte(0xff);
    result=(crc==got)?SD_PROBE_OK:SD_PROBE_CRC_FAIL;
    sd_trace_b=(uint8_t)(crc==got);
out:
    sd_release();
    return result;
}
#include "sdprobe19_fat.h"
/* Manual after LCD/system init. Bounded retries; read LBA 0 only.
 * DATA bytes: CMD8 R7 tail, CMD41 attempt (16-bit), CMD58 OCR top bytes,
 * CMD17 token and final CRC status. */
static uint8_t sd_probe_boot(void)
{
    uint8_t result = SD_PROBE_NO_RESPONSE, r = 0xff, version2 = 0, ccs=0;
    unsigned i;
    sd_fast=0;
    fat_reset();
    sd_bus_start();
    for (i=0;i<16;i++) (void)sd_bus_byte(0xff); /* 128 clocks, CS inactive */
    for (i=0;i<20;i++) {
        sd_bus_feed();
        r=sd_cmd_release(0,0,0x95);
        if (r==1) break;
        sd_bus_delay_ms(10);
    }
    if (r!=1) goto done;
    result=SD_PROBE_INIT_FAIL;
    for (i=0;i<3;i++) {
        sd_bus_feed();
        r=sd_command(8,0x1aa,0x87);
        if (r==1) {
            (void)sd_bus_byte(0xff);
            (void)sd_bus_byte(0xff);
            sd_trace_a=sd_bus_byte(0xff); sd_trace_b=sd_bus_byte(0xff);
            version2=(sd_trace_a==1 && sd_trace_b==0xaa);
        }
        sd_release();
        if (version2 || r==5) break; /* legacy SDSC accepts illegal CMD8 */
        sd_bus_delay_ms(20);
    }
    if (!version2 && r!=5) goto done;

    for (i=0;i<250;i++) {
        sd_bus_feed();
        r=sd_cmd_release(55,0,1);
        if (r>1) goto done;
        r=sd_cmd_release(41,version2 ? 0x40000000u : 0,1);
        sd_trace_a=(uint8_t)((i+1u)>>8);
        sd_trace_b=(uint8_t)(i+1u);
        if (r==0) break;
        if (r!=1) goto done;
        sd_bus_delay_ms(12);
    }
    if (r!=0) goto done;
    for (i=0;i<5;i++) {
        sd_bus_feed();
        r=sd_command(58,0,1);
        if (r==0) {
            sd_trace_a=sd_bus_byte(0xff);
            sd_trace_b=sd_bus_byte(0xff);
            (void)sd_bus_byte(0xff);
            (void)sd_bus_byte(0xff);
        }
        sd_release();
        if (r!=0) goto done;
        if (sd_trace_a&0x80u) break;
        sd_bus_delay_ms(20);
    }
    if (!(sd_trace_a&0x80u)) goto done;
    ccs=(uint8_t)(sd_trace_a&0x40u);
    if (!ccs && sd_cmd_release(16,512,1)!=0) goto done;
    sd_block_address=ccs!=0;
    result=sd_read_sector(0);
    if(result==SD_PROBE_OK)fat_probe();

done:
    sd_release();
    sd_bus_finish();
    return result;
}
