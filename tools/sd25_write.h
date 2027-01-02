/* SD SPI single-sector write, only to the project file's checked data extent. */
static int sd_write_sector(uint32_t lba)
{
    uint8_t r; uint16_t crc=0; int ok=0;
    if(!sd25_lba || lba<sd25_lba || lba-sd25_lba>=48u ||
       (!sd_block_address&&lba>0x007fffffu))return 0;
    if(sd_command(24,sd_block_address?lba:lba*512u,1)!=0)goto done;
    sd_bus_byte(0xff);sd_bus_byte(0xfe);
    for(unsigned i=0;i<512;i++){
        if(!(i&63u))sd_bus_feed();
        sd_bus_byte(sd_sector[i]);crc=sd_crc16(crc,sd_sector[i]);
    }
    sd_bus_byte(crc>>8);sd_bus_byte(crc);
    r=0xff;
    for(unsigned i=0;i<16 && r==0xff;i++)r=sd_bus_byte(0xff);
    ok=(r&31u)==5u;
    /* Wait for release even if the data-response token was not accepted. */
    uint32_t t=sd_bus_ticks();
    while(sd_bus_byte(0xff)!=0xff){
        sd_bus_feed();
        if(sd_bus_ticks()-t>24000000u){ok=0;break;}
    }
done:
    sd_release();return ok;
}
