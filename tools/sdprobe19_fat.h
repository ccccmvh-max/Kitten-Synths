/* SPDX-License-Identifier: GPL-3.0-only
 * V22: FAT32, exact root TEST.WAV, bounded sequential playback.
 * No writes, boot audio only; uses one existing 512-byte sector buffer.
 */
enum { FAT_NONE, FAT_OK, FAT_IO, FAT_INVALID, FAT_EXFAT };
enum { WAV_NONE, WAV_OK, WAV_IO, WAV_FORMAT, WAV_CHAIN, WAV_LIMIT, WAV_AUDIO };
static uint8_t fat_state, wav_state;
static uint32_t wav_rate, wav_ms, wav_bytes;
static uint16_t fat_u16(const uint8_t *p) {
    return (uint16_t)p[0] | (uint16_t)((uint16_t)p[1]<<8);
}
static uint32_t fat_u32(const uint8_t *p) {
    return (uint32_t)fat_u16(p) | ((uint32_t)fat_u16(p+2)<<16);
}
static int fat_sig(const uint8_t *p) {return p[510]==0x55 && p[511]==0xaa;}
static int fat_exfat(const uint8_t *p) {
    return p[3]=='E' && p[4]=='X' && p[5]=='F' && p[6]=='A' && p[7]=='T' &&
           p[8]==' ' && p[9]==' ' && p[10]==' ';
}
static int fat_bpb(const uint8_t *p) {
    return fat_sig(p) && (p[0]==0xeb || p[0]==0xe9) && fat_u16(p+11)==512 &&
           fat_u16(p+17)==0 && fat_u16(p+22)==0 && fat_u32(p+36)!=0;
}

static void fat_reset(void) {
    fat_state=FAT_NONE;wav_state=WAV_NONE;
    wav_rate=wav_ms=wav_bytes=0;
}
static int wav_tag(const uint8_t *p,const char *s) {
    return p[0]==s[0] && p[1]==s[1] && p[2]==s[2] && p[3]==s[3];
}
#ifdef SDPROBE19_TARGET
/* One producer in main, one consumer in ALNK0 ISR on the same core.
 * Volatile sample slots published before index. No SD or waits in ISR. */
static volatile int16_t wav_pcm[1024];
static volatile uint32_t wav_wr,wav_rd,wav_active,wav_gaps,wav_empty,wav_goal;
static volatile uint32_t wav_phase,wav_step;
#ifdef SD_KEYS
static const uint16_t key_steps[27]={7298,7732,8192,8679,9195,9742,10321,10935,11585,12274,13004,13777,14596,15464,16384,17358,18390,19484,20643,21870,23170,24548,26008,27554,29193,30929,32768};
static uint32_t wav_hits;
#endif
/* State 2 renders a short tail while main refills the ring.
 * Main and the audio ISR run on the same core. The ISR alone updates
 * last_out. No waiting for release on the key-to-key path. */
static volatile int32_t last_out,tail_base;
static volatile uint32_t tail_left,attack;
static void wav_release(void){
    if(wav_active){
        wav_active=2;
    }
}
static void wav_stop(void){
    if(!last_out && !tail_left && wav_rd==wav_wr){wav_active=0;return;}
    wav_release();
    uint32_t t=sd_bus_ticks();
    while(wav_active==2 && sd_bus_ticks()-t<480000u)sd_bus_feed();
    wav_active=0;
}
static void wav_output(int32_t *out,uint32_t n){
    uint32_t r=wav_rd,phase=wav_phase,step=wav_step;
    uint32_t a=attack;
    if(wav_active>=2 && !tail_left){
        tail_base=last_out;tail_left=128;

    }
    for(uint32_t i=0;i<n;i++){
        int32_t x=0;
        if(tail_left){
            uint32_t left=tail_left-1;
            x=(tail_base*(int32_t)left)>>7;
            tail_left=left;
            if(!left)wav_active=(wav_active==3);
        }else if(wav_active==1 && r!=wav_wr){
            x=(int32_t)wav_pcm[r&1023u]*32;
            if(a<64)a++;
            uint32_t gain=wav_goal-r;
            if(gain>a)gain=a;
            x=(x*(int32_t)gain)>>6;
            phase+=step;
            r+=phase>>16;phase&=65535u;wav_empty=0;
        }else if(wav_active==1 && r<wav_goal && !wav_empty){
            wav_gaps++; wav_empty=1;a=0;
        }
        out[2*i]=out[2*i+1]=x;
    }
    last_out=out[n*2-1];attack=a;
    wav_phase=phase;wav_rd=r;
}
static int wav_push(const uint8_t *p,uint32_t bytes){
    uint32_t t=sd_bus_ticks(),w=wav_wr;
    while(w-wav_rd+bytes/2u>1024u){
        sd_bus_feed();
        if(sd_bus_ticks()-t>12000000u)return 0;
    }
    for(unsigned i=0;i<bytes;i+=2)
        wav_pcm[w++&1023u]=(int16_t)fat_u16(p+i);
    wav_wr=w;
    if(w>=768u || w==wav_goal){
        if(wav_active>=2){
            /* Even if refill beat the next ISR, preserve the old tail. */
            wav_active=3;
        }else wav_active=1;
    }
    return 1;
}
#ifdef SD_KEYS
static uint32_t queued_key;
#endif
static int wav_drain(void){
    uint32_t t=sd_bus_ticks();
    while(wav_rd!=wav_wr){
#ifdef SD_KEYS
        if(fm1_input_edges(0))return 2;
        queued_key=fm1_input_note_edges()&0x7ffffffu;
        if(queued_key)return 3;
#endif
        sd_bus_feed();
        if(sd_bus_ticks()-t>12000000u)return 0;
    }
    return 1;
}
#endif
static int wav_header(const uint8_t *p,uint32_t size) {
    /* Intentionally canonical PCM WAV only (44-byte header). */
    if(size<46 || !wav_tag(p,"RIFF") || !wav_tag(p+8,"WAVE") ||
       !wav_tag(p+12,"fmt ") || fat_u32(p+16)!=16 ||
       fat_u16(p+20)!=1 || fat_u16(p+22)!=1 || fat_u16(p+34)!=16 ||
       fat_u16(p+32)!=2 || !wav_tag(p+36,"data"))return 0;
    uint32_t rate=fat_u32(p+24),data=fat_u32(p+40),riff=fat_u32(p+4);
    if(rate!=22050 || fat_u32(p+28)!=rate*2 ||
       !data || (data&1u) || data!=size-44 || riff>size-8 || riff<36 ||
       data>riff-36)return 0;
    wav_rate=rate;
    return 1;
}
static void fat_probe(void) {
    uint8_t *p=sd_sector;
    uint32_t start=0,part_len=0,res,fs,tot,over,cl_count,root,spc,nf,read_cl=0,read_size=0;
    uint32_t fat_lba,data_lba,cluster,seen=0;
    fat_state=FAT_INVALID;
    if(fat_exfat(p)){fat_state=FAT_EXFAT;return;}
    if(!fat_bpb(p)) {
        if(!fat_sig(p))return;
        for(unsigned i=0;i<4;i++){
            const uint8_t *e=p+446+i*16;
            if(e[4]==0x0b || e[4]==0x0c || e[4]==0x07){
                start=fat_u32(e+8);part_len=fat_u32(e+12);
                if(start && part_len)break;
            }
        }
        if(!start || !part_len || start>0xffffffffu-part_len)return;
        if(sd_read_sector(start)!=SD_PROBE_OK){fat_state=FAT_IO;return;}
        if(fat_exfat(p)){fat_state=FAT_EXFAT;return;}
        if(!fat_bpb(p))return;
    }
    spc=p[13];res=fat_u16(p+14);nf=p[16];fs=fat_u32(p+36);
    tot=fat_u16(p+19);if(!tot)tot=fat_u32(p+32);
    root=fat_u32(p+44)&0x0fffffffu;
    if(!spc || spc>128 || (spc&(spc-1)) || !res || !nf || nf>2 ||
       !tot || (part_len && tot>part_len) || start>0xffffffffu-tot ||
       res>=tot || fs>(tot-res)/nf || fat_u16(p+42)!=0)return;
    over=res+fs*nf;
    if(over>=tot)return;
    cl_count=(tot-over)/spc;
    if(cl_count<65525u || cl_count>0x0fffffedu || fs<((cl_count+2u+127u)/128u) ||
       root<2 || root>=cl_count+2u)return;
    /* Honor active FAT when mirrors are disabled. */
    fat_lba=start+res;
    unsigned flags=fat_u16(p+40);
    if(flags&128u){unsigned active=flags&15u;if(active>=nf)return;fat_lba+=active*fs;}
    data_lba=start+over;
    cluster=root;
    fat_state=FAT_OK;

    /* Search up to 32 root-directory sectors. Match exact DOS 8.3 name. */
    while(seen<32) {
        uint32_t lba=data_lba+(cluster-2)*spc;
        for(unsigned s=0;s<spc && seen<32;s++,seen++){
            if(sd_read_sector(lba+s)!=SD_PROBE_OK){fat_state=FAT_IO;return;}
            for(unsigned o=0;o<512;o+=32){
                const uint8_t *e=p+o;
                if(!e[0])return;
                if(e[0]==0xe5 || (e[11]&0x1eu))continue;
                unsigned i=0;
                for(;i<11 && e[i]=="TEST    WAV"[i];i++);
                if(i==11){
                    read_size=fat_u32(e+28);
                    read_cl=(((uint32_t)fat_u16(e+20)<<16)|fat_u16(e+26))&0x0fffffffu;
                    goto found;
                }
            }
        }
        if(seen>=32)break;
        if(sd_read_sector(fat_lba+cluster/128u)!=SD_PROBE_OK){fat_state=FAT_IO;return;}
        uint32_t next=fat_u32(p+(cluster%128u)*4u)&0x0fffffffu;
        if(next>=0x0ffffff8u)return;
        if(next<2 || next>=cl_count+2u || next==cluster){fat_state=FAT_INVALID;return;}
        cluster=next;
    }
    wav_state=WAV_LIMIT;return;
found:
    if(read_size<46){wav_state=WAV_FORMAT;return;}
    if(read_cl<2 || read_cl>=cl_count+2u){wav_state=WAV_CHAIN;return;}
#ifdef SD_KEYS
    uint32_t keys;
    wav_hits=wav_gaps=0;
    wav_state=WAV_OK;
wait_key:
    wav_active=0;
    do{
        sd_bus_feed();
        if(fm1_input_edges(0))return;
        keys=fm1_input_note_edges()&0x7ffffffu;
    }while(!keys);
restart_key:
    wav_release();
    unsigned k=0;
    while(keys>>=1)k++;
    wav_step=key_steps[k];wav_hits++;
    wav_bytes=0;
#elif defined(SDPROBE19_TARGET)
    wav_step=32768;wav_gaps=0;
#endif
    cluster=read_cl;
    uint32_t target=read_size<1323044u?read_size:1323044u;
    /* Brent cycle detection plus immediate check for return to start. */
    uint32_t anchor=cluster, span=1, dist=0;
#ifdef SDPROBE19_TARGET
    attack=0;wav_wr=wav_rd=wav_phase=wav_empty=0;
    wav_goal=(target-44u)/2u;
#endif
    sd_fast=1;
    uint32_t start_ticks=sd_bus_ticks();
    while(wav_bytes<target){
        uint32_t lba=data_lba+(cluster-2)*spc;
        for(unsigned s=0;s<spc && wav_bytes<target;s++){
            if(sd_read_sector(lba+s)!=SD_PROBE_OK){wav_state=WAV_IO;goto done;}
            if(!wav_bytes && !wav_header(p,read_size)){wav_state=WAV_FORMAT;goto done;}
            uint32_t left=target-wav_bytes;
            unsigned take=left<512u?left:512u;
#ifdef SDPROBE19_TARGET
            unsigned skip=wav_bytes?0u:44u;
            if(!wav_push(p+skip,take-skip)){wav_state=WAV_AUDIO;goto done;}
#endif
            wav_bytes+=take;
#ifdef SD_KEYS
            if(fm1_input_edges(0)){wav_stop();sd_fast=0;return;}
            keys=fm1_input_note_edges()&0x7ffffffu;
            if(keys)goto restart_key;
#endif
        }
        if(wav_bytes==target){wav_state=WAV_OK;break;}
        if(sd_read_sector(fat_lba+cluster/128u)!=SD_PROBE_OK){wav_state=WAV_IO;break;}
        uint32_t next=fat_u32(p+(cluster%128u)*4u)&0x0fffffffu;
        if(next<2 || next>=cl_count+2u || next==cluster){wav_state=WAV_CHAIN;break;}
        if(next==read_cl || next==anchor){wav_state=WAV_CHAIN;break;}
        if(++dist==span){anchor=next;span*=2;dist=0;}
        cluster=next;
    }
done:
#ifdef SDPROBE19_TARGET
    if(wav_state==WAV_OK){
        int result=wav_drain();
#ifdef SD_KEYS
        if(result==3){keys=queued_key;goto restart_key;}
        if(result==2){wav_stop();sd_fast=0;return;}
#endif
        if(!result)wav_state=WAV_AUDIO;
    }
    wav_stop();
#endif
    wav_ms=(sd_bus_ticks()-start_ticks)/24000u;
    sd_fast=0;
#ifdef SD_KEYS
    if(wav_state==WAV_OK)goto wait_key;
#endif
}
