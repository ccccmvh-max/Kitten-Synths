/* SPDX-License-Identifier: GPL-3.0-only
 * Kitten V12 experimental read-only microSD boot diagnostic.
 * Bus hooks: sd_bus_start, sd_bus_select, sd_bus_byte, sd_bus_delay_ms,
 * sd_bus_feed, sd_bus_finish. Never sends a write or erase command.
 */
enum { SD_PROBE_NO_RESPONSE, SD_PROBE_INIT_FAIL, SD_PROBE_READ_FAIL,
       SD_PROBE_CRC_FAIL, SD_PROBE_OK };

static void sd_release(void)
{
    sd_bus_select(0);
    (void)sd_bus_byte(0xff);
}
static uint8_t sd_command(uint8_t command, uint32_t arg, uint8_t crc)
{
    uint8_t r = 0xff;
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
/* Initialise before the first LCD command (card otherwise sees LCD traffic
 * in native SD mode). At most ~2 seconds of retrying at sub-100 kHz.
 * Read LBA 0 once, check data CRC; no FAT mount, no writes. */
static uint8_t sd_probe_boot(void)
{
    uint8_t result = SD_PROBE_NO_RESPONSE, r = 0xff, version2 = 0, ccs;
    unsigned i;
    uint16_t crc = 0, got;
    sd_bus_start();
    for (i=0;i<10;i++) (void)sd_bus_byte(0xff); /* 80 clocks, CS inactive */
    for (i=0;i<10;i++) {
        r=sd_cmd_release(0,0,0x95);
        if (r==1) break;
        sd_bus_delay_ms(10);
    }
    if (r!=1) goto done;
    result=SD_PROBE_INIT_FAIL;
    r=sd_command(8,0x1aa,0x87);
    if (r==1) {
        uint8_t a,b;
        (void)sd_bus_byte(0xff);
        (void)sd_bus_byte(0xff);
        a=sd_bus_byte(0xff); b=sd_bus_byte(0xff);
        version2=(a==1 && b==0xaa);
        sd_release();
        if (!version2) goto done;
    } else {
        sd_release();
        if (r!=5) goto done; /* legacy SD only; not MMC */
    }
    for (i=0;i<100;i++) {
        sd_bus_feed();
        r=sd_cmd_release(55,0,1);
        if (r>1) goto done;
        r=sd_cmd_release(41,version2 ? 0x40000000u : 0,1);
        if (r==0) break;
        if (r!=1) goto done;
        sd_bus_delay_ms(10);
    }
    if (r!=0) goto done;
    r=sd_command(58,0,1);
    if (r!=0) {sd_release();goto done;}
    r=sd_bus_byte(0xff);
    ccs=(uint8_t)(r&0x40);
    for(i=0;i<3;i++) (void)sd_bus_byte(0xff);
    sd_release();
    if (!(r & 0x80u)) goto done;
    if (!ccs && sd_cmd_release(16,512,1)!=0) goto done;
    result=SD_PROBE_READ_FAIL;
    if (sd_command(17,0,1)!=0) goto done; /* sector zero, SDSC and SDHC */
    for(i=0;i<1600;i++) {
        r=sd_bus_byte(0xff);
        if(r!=0xff) break;
        if(!(i&255u)) sd_bus_feed();
    }
    if(r!=0xfe) goto done;
    for(i=0;i<512;i++) crc=sd_crc16(crc,sd_bus_byte(0xff));
    got=(uint16_t)sd_bus_byte(0xff)<<8;
    got|=sd_bus_byte(0xff);
    result=(crc==got)?SD_PROBE_OK:SD_PROBE_CRC_FAIL;
done:
    sd_release();
    sd_bus_finish();
    return result;
}
