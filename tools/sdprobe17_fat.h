/* SPDX-License-Identifier: GPL-3.0-only
 * Small, bounded, read-only FAT32 root and first-file sector diagnostic.
 * Caller owns the SPI bus. Every sector is checked by sd_read_sector.
 */
enum { FAT_NONE, FAT_OK, FAT_IO, FAT_INVALID, FAT_EXFAT };
enum { FILE_NONE, FILE_OK, FILE_FAIL };
static uint8_t fat_state, fat_count, fat_file_state, fat_limited;
static char fat_names[3][13], fat_read_name[13];
static uint8_t fat_bytes[4], fat_bytes_n;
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
static void fat_name(char out[13],const uint8_t *p) {
    unsigned n=0;
    for(unsigned i=0;i<8 && p[i]!=' ';i++)
        out[n++]=(p[i]>=32 && p[i]<127)?(char)p[i]:'?';
    if(p[8]!=' ') {
        out[n++]='.';
        for(unsigned i=8;i<11 && p[i]!=' ';i++)
            out[n++]=(p[i]>=32 && p[i]<127)?(char)p[i]:'?';
    }
    out[n]=0;
}
static void fat_reset(void) {
    fat_state=FAT_NONE;fat_count=0;fat_file_state=FILE_NONE;fat_limited=0;
    fat_bytes_n=0;fat_read_name[0]=0;
    for(unsigned i=0;i<3;i++)fat_names[i][0]=0;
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
    /* At most 32 directory sectors and 3 visible short file names. */
    while(seen<32 && fat_count<3) {
        uint32_t lba=data_lba+(cluster-2)*spc;
        for(unsigned s=0;s<spc && seen<32;s++,seen++) {
            if(sd_read_sector(lba+s)!=SD_PROBE_OK){fat_state=FAT_IO;return;}
            for(unsigned o=0;o<512;o+=32) {
                const uint8_t *e=p+o;
                if(e[0]==0)goto found;
                if(e[0]==0xe5 || (e[11]&0x1eu))continue; /* hidden/system/volume/dir/LFN */
                fat_name(fat_names[fat_count],e);
                if(!read_size && fat_u32(e+28)){
                    read_size=fat_u32(e+28);
                    read_cl=(((uint32_t)fat_u16(e+20)<<16)|fat_u16(e+26))&0x0fffffffu;
                    fat_name(fat_read_name,e);
                }
                if(++fat_count==3)goto found;
            }
        }
        if(seen>=32)break;
        if(sd_read_sector(fat_lba+cluster/128u)!=SD_PROBE_OK){fat_state=FAT_IO;return;}
        cluster=fat_u32(p+(cluster%128u)*4u)&0x0fffffffu;
        if(cluster>=0x0ffffff8u)goto found;
        if(cluster<2 || cluster>=cl_count+2u){fat_state=FAT_INVALID;return;}
    }
    fat_limited=1;
found:
    if(read_size){
        fat_file_state=FILE_FAIL;
        if(read_cl<2 || read_cl>=cl_count+2)return;
        if(sd_read_sector(data_lba+(read_cl-2)*spc)!=SD_PROBE_OK)return;
        fat_file_state=FILE_OK;
        fat_bytes_n=read_size<4?(uint8_t)read_size:4;
        for(unsigned i=0;i<fat_bytes_n;i++)fat_bytes[i]=p[i];
    }
}
