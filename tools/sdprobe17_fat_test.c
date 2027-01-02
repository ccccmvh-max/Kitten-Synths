#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
enum { SD_PROBE_NO_RESPONSE, SD_PROBE_INIT_FAIL, SD_PROBE_READ_FAIL, SD_PROBE_CRC_FAIL, SD_PROBE_OK };
static uint8_t sd_sector[512];
static unsigned mode,reads;
static void w16(unsigned p,uint16_t v){sd_sector[p]=v;sd_sector[p+1]=v>>8;}
static void w32(unsigned p,uint32_t v){w16(p,v);w16(p+2,v>>16);}
static void sig(void){sd_sector[510]=85;sd_sector[511]=170;}
static void bpb(void){
    sd_sector[0]=0xeb;w16(11,512);sd_sector[13]=8;w16(14,32);sd_sector[16]=2;
    w32(32,600000);w32(36,600);w32(44,2);sig();
}
static void entry(unsigned o,const char *name,uint32_t cl,uint32_t size){
    memcpy(sd_sector+o,name,11);sd_sector[o+11]=32;w16(o+20,cl>>16);w16(o+26,cl);w32(o+28,size);
}
static uint8_t sd_read_sector(uint32_t lba){
    ++reads;assert(reads<=42);
    memset(sd_sector,0,512);
    uint32_t base=(mode==1)?0:2048;
    uint32_t data=base+1232;
    if(lba==0 && base){
        sig();sd_sector[450]=mode==3?7:12;w32(454,base);w32(458,600000);return SD_PROBE_OK;
    }
    if(lba==base){
        if(mode==3){memcpy(sd_sector+3,"EXFAT   ",8);sig();}
        else {bpb();if(mode==4)sd_sector[13]=3;if(mode==9)w32(44,0xffffffffu);}
        return SD_PROBE_OK;
    }
    if(lba==data){
        if(mode==5)return SD_PROBE_CRC_FAIL;
        if(mode==2)return SD_PROBE_OK;
        if(mode==6 || mode==7 || mode==8){memset(sd_sector,0xe5,512);return SD_PROBE_OK;}
        entry(0,"TEST    TXT",3,6);entry(32,"AUDIO   WAV",4,2000);
        return SD_PROBE_OK;
    }
    if(lba>=data+1 && lba<data+8){memset(sd_sector,0xe5,512);return SD_PROBE_OK;}
    if(lba==base+32){
        w32(8,mode==7?2:mode==8?0x0ffffff7u:5);
        return SD_PROBE_OK;
    }
    if(lba==data+24){entry(0,"NEXT    BIN",3,6);return SD_PROBE_OK;}
    if(lba==data+8){memcpy(sd_sector,"HELLO!",6);return SD_PROBE_OK;}
    return SD_PROBE_READ_FAIL;
}
#include "sdprobe17_fat.h"
int main(void){
    for(mode=0;mode<10;mode++){
        reads=0;fat_reset();assert(sd_read_sector(0)==SD_PROBE_OK);fat_probe();
        if(mode==0||mode==1||mode==6){
            assert(fat_state==FAT_OK && fat_file_state==FILE_OK && fat_bytes_n==4);
            assert(!memcmp(fat_bytes,"HELL",4));
            assert(!strcmp(fat_names[0],mode==6?"NEXT.BIN":"TEST.TXT"));
            assert(fat_count==(mode==6?1:2));
        }else if(mode==2)assert(fat_state==FAT_OK&&fat_count==0&&fat_file_state==FILE_NONE);
        else if(mode==3)assert(fat_state==FAT_EXFAT);
        else if(mode==5)assert(fat_state==FAT_IO);
        else if(mode==7)assert(fat_state==FAT_OK&&fat_limited);
        else assert(fat_state==FAT_INVALID);
        printf("FAT case %u state %u files %u first-sector %u PASS\n",mode,fat_state,fat_count,fat_file_state);
    }
}
