/* V27: verify all nine names resolve only to their own validated extent. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
enum { SD_PROBE_OK=4 };
static uint8_t sd_sector[512];
static unsigned fault,chosen,reads,spc;
static void w16(unsigned p,uint16_t v){sd_sector[p]=v;sd_sector[p+1]=v>>8;}
static void w32(unsigned p,uint32_t v){w16(p,v);w16(p+2,v>>16);}
static uint16_t sd_crc16(uint16_t c,uint8_t v){c^=(uint16_t)v<<8;for(int i=0;i<8;i++)c=(uint16_t)((c<<1)^((c&0x8000)?0x1021:0));return c;}
static int sd_read_sector(uint32_t lba){
    ++reads;assert(reads<270);
    memset(sd_sector,0,512);
    if(!lba){sd_sector[0]=0xeb;w16(11,512);sd_sector[13]=spc;w16(14,32);sd_sector[16]=2;w32(32,6000000);w32(36,6000);w32(44,2);sd_sector[510]=85;sd_sector[511]=170;return SD_PROBE_OK;}
    unsigned n=(256+spc-1)/spc;
    if(lba==12032){
        /* All slots are present in one directory sector. The nth file name
         * maps to an extent entirely separate from its neighbors. */
        for(unsigned j=0;j<9;j++){
            unsigned o=32*j;
            memcpy(sd_sector+o,"PROJECTSK26",11);
            if(j)sd_sector[o+7]='1'+j;
            sd_sector[o+11]=32;w16(o+26,4+j*n);w32(o+28,256*512);
            if(j==chosen){
                if(fault==1)sd_sector[o]='Q';
                if(fault==2)sd_sector[o+11]=33;
                if(fault==3)w16(o+26,2);
                if(fault==4)w32(o+28,512);
            }
        }
        return SD_PROBE_OK;
    }
    if(lba>=32&&lba<32+6000){
        unsigned from=(lba-32)*128;
        for(unsigned k=0;k<128;k++){
            unsigned c=from+k;
            if(c<4||c>=4+9*n)continue;
            unsigned j=(c-4)/n, off=(c-4)%n;
            uint32_t next=off+1<n?c+1:0x0fffffff;
            if(j==chosen&&fault==5&&off==0)next=c+2;
            if(j==chosen&&fault==6&&off==n-1)next=c+1;
            w32(k*4,next);
        }
        return SD_PROBE_OK;
    }
    return 0;
}
#include <sdprobe19_fat.h>
int main(void){
    for(spc=8;spc<=64;spc*=2)for(chosen=0;chosen<9;chosen++)for(fault=0;fault<7;fault++){
        reads=0;fat_reset();sd25_mode=chosen+2;assert(sd_read_sector(0)==SD_PROBE_OK);fat_probe();
        assert(sd25_lba==(fault?0:12032+(2+chosen*((256+spc-1)/spc))*spc));
        assert(sd25_sectors==(fault?0:256));
    }
    puts("SD27 nine independent files including existing SD1: name/extent, all allocation rejection cases PASS");
}
