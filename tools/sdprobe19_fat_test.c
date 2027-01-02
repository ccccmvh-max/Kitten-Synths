/* SPDX-License-Identifier: GPL-3.0-only */
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
enum { SD_PROBE_NO_RESPONSE, SD_PROBE_INIT_FAIL, SD_PROBE_READ_FAIL, SD_PROBE_CRC_FAIL, SD_PROBE_OK };
static uint8_t sd_fast;
static uint8_t sd_sector[512];
static unsigned mode,reads,datasecs;
static uint32_t ticks;
static uint32_t sd_bus_ticks(void){return ticks;}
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
static uint32_t file_size(void){return mode==10?1000:mode==11?1400000:65536;}
static void header(void){
    memcpy(sd_sector,"RIFF",4);w32(4,file_size()-8);memcpy(sd_sector+8,"WAVEfmt ",8);
    w32(16,16);w16(20,1);w16(22,mode==4?2:1);w32(24,22050);
    w32(28,44100);w16(32,2);w16(34,16);memcpy(sd_sector+36,"data",4);w32(40,file_size()-44);
    if(mode==12)w32(40,0xffffffffu);
}
static uint8_t sd_read_sector(uint32_t lba){
    ++reads;assert(reads<=3000);ticks+=1200000u; /* 50 ms, wraps deliberately */
    memset(sd_sector,0,512);
    uint32_t base=(mode==1)?0:2048;
    uint32_t data=base+1232;
    if(lba==0 && base){
        sig();sd_sector[450]=mode==3?7:12;w32(454,base);w32(458,600000);return SD_PROBE_OK;
    }
    if(lba==base){
        if(mode==3){memcpy(sd_sector+3,"EXFAT   ",8);sig();}
        else bpb();
        return SD_PROBE_OK;
    }
    if(lba==data){
        if(mode==2)return SD_PROBE_OK;
        if(mode==9){memset(sd_sector,0xe5,512);return SD_PROBE_OK;}
        entry(0,"TEST    TXT",3,6);entry(32,"TEST    WAV",4,file_size());return SD_PROBE_OK;
    }
    if(lba>=data+1 && lba<data+8){memset(sd_sector,0xe5,512);return SD_PROBE_OK;}
    if(lba>=base+32 && lba<base+632){
        /* File chain 4 -> 10 -> 16... noncontiguous. */
        for(unsigned i=0;i<128;i++)w32(i*4,(lba-base-32)*128+i+6);
        if(mode==6)w32(4*4,0x0fffffffu);
        if(mode==7)w32(10*4,4);
        if(mode==9)w32(2*4,2);
        return SD_PROBE_OK;
    }
    if(lba>=data){
        uint32_t cl=(lba-data)/8+2;
        assert(cl>=4 && (cl-4)%6==0);
        assert(sd_fast);++datasecs;
        if(mode==5&&datasecs==17)return SD_PROBE_CRC_FAIL;
        if(mode==8&&datasecs==1)return SD_PROBE_READ_FAIL;
        if(datasecs==1)header();
        return SD_PROBE_OK;
    }
    return SD_PROBE_READ_FAIL;
}
#include "sdprobe19_fat.h"
int main(void){
    for(mode=0;mode<13;mode++){
        reads=datasecs=0;ticks=0xff000000u;fat_reset();
        assert(sd_read_sector(0)==SD_PROBE_OK);fat_probe();assert(!sd_fast);
        if(mode==0||mode==1||mode==10||mode==11){
            assert(fat_state==FAT_OK&&wav_state==WAV_OK&&wav_rate==22050);
            assert(wav_bytes==(mode==10?1000:mode==11?1323044:65536));
            assert(datasecs==(mode==10?2:mode==11?2585:128));
            assert(wav_ms==(mode==10?100:mode==11?145400:7150)); /* 128 data + 15 FAT sectors */
        }else if(mode==2)assert(fat_state==FAT_OK&&wav_state==WAV_NONE);
        else if(mode==3)assert(fat_state==FAT_EXFAT);
        else if(mode==4||mode==12)assert(wav_state==WAV_FORMAT && !wav_bytes);
        else if(mode==5)assert(wav_state==WAV_IO && wav_bytes==8192);
        else if(mode==6)assert(wav_state==WAV_CHAIN && wav_bytes==4096);
        else if(mode==7)assert(wav_state==WAV_CHAIN && wav_bytes==8192);
        else if(mode==8)assert(wav_state==WAV_IO && !wav_bytes);
        else assert(fat_state==FAT_INVALID);
        printf("WAV case %u FAT %u WAV %u bytes %u ms %u PASS\n",mode,fat_state,wav_state,wav_bytes,wav_ms);
    }
}
