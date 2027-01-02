from pathlib import Path
src=Path('sloop/firmware/src')
tools=Path('tools')
def edit(f,a,b,n=1):
    p=src/f;s=p.read_text()
    assert s.count(a)==n,(f,a[:100],s.count(a))
    p.write_text(s.replace(a,b))
def inject(f,fn,line):
    p=src/f;s=p.read_text();i=s.index('{',s.index(fn))+1
    p.write_text(s[:i]+'\n    '+line+'\n'+s[i:])
# Preserve the SD bank independently of the transfer-sector buffer.
edit('ui.c','static const uint8_t *sd24_bank;', 'static const uint8_t *sd24_bank;\nstatic uint8_t sd24_cache[480];')
edit('main.c','sd24_bank=sd_sector+8;sd24_n=sd_sector[4];','sd24_bank=sd24_cache;sd24_n=sd_sector[4];memcpy(sd24_cache,sd_sector+8,24u*sd24_n);')
# Select preallocated root file only in project mode; no FAT writes.
edit('sdprobe19_fat.h','static uint8_t fat_state, wav_state;', 'static uint8_t fat_state, wav_state,sd25_mode;\nstatic uint32_t sd25_lba;')
edit('sdprobe19_fat.h','fat_state=FAT_NONE;wav_state=WAV_NONE;', 'fat_state=FAT_NONE;wav_state=WAV_NONE;sd25_lba=0;')
edit('sdprobe19_fat.h','e[i]=="PRESETS K23"[i]','e[i]==(sd25_mode?"PROJECTSK25":"PRESETS K23")[i]')
edit('sdprobe19_fat.h','if(i==11){\n                    read_size=', 'if(i==11){\n                    if(sd25_mode && (e[11]&1u))return;\n                    read_size=')
edit('sdprobe19_fat.h','found:\n', '''found:
    if(sd25_mode){
        if(read_size!=48u*512u || read_cl<2 || read_cl>=cl_count+2u)return;
        uint32_t need=(48u+spc-1u)/spc;
        /* Require exactly the contiguous allocation chain; refuse fragmentation.
         * Verify before allowing any write and never touch filesystem metadata. */
        if(need>cl_count+2u-read_cl ||
           (root>=read_cl && root-read_cl<need) ||
           (cluster>=read_cl && cluster-read_cl<need))return;
        for(uint32_t c=read_cl;c<read_cl+need;c++){
            if(sd_read_sector(fat_lba+c/128u)!=SD_PROBE_OK)return;
            uint32_t next=fat_u32(p+(c%128u)*4u)&0x0fffffffu;
            if(c+1u<read_cl+need ? next!=c+1u : next<0x0ffffff8u)return;
        }
        sd25_lba=data_lba+(read_cl-2u)*spc;
        return;
    }
''')
edit('sdprobe19_protocol.h','#include "sdprobe19_fat.h"', '#include "sdprobe19_fat.h"\n#include "sd25_write.h"')
for f in ['sd25_write.h','sd25_store.h','sd25_project.h']:
    (src/f).write_bytes((tools/f).read_bytes())
# Fifth section selector value is an external working-pattern slot, not a song section.
edit('params.c','static const char *const N_SECT[] = {"A", "B", "C", "D", 0};','''static const char *const N_SECT[] = {"A", "B", "C", "D",
#ifdef SDPROBE19_TARGET
    "SD",
#endif
    0};''')
edit('params.c','[G_SLOT] = {"SECT", F_INT, 1, 4, 1, N_SECT, 0},','''[G_SLOT] = {"SECT", F_INT, 1,
#ifdef SDPROBE19_TARGET
    5,
#else
    4,
#endif
    1, N_SECT, 0},''')
p=src/'ui_draw.c';s=p.read_text();a=s.index('UI_SMALL static void graph_slots(');b=s.index('\n}',a);v=s[a:b];v=v.replace('i < 4u','i < 4u\n#ifdef SDPROBE19_TARGET\n        +1u\n#endif\n        ');v=v.replace('        if (sel)\n','''#ifdef SDPROBE19_TARGET
        if(i==4u){b[0]='S';b[1]='D';b[2]=0;}
#endif
        if (sel)
''').replace('project_used(i) ? "USED" : "EMPTY"','i==4u ? "FILE" : project_used(i) ? "USED" : "EMPTY"')
p.write_text(s[:a]+v+s[b:])
edit('ui_studio.c','te_header("tracks", TE_G3, &head, sect);','te_header("tracks", TE_G3, &head, sect<4?sect:-1);')
edit('ui_input.c','        project_erase((uint32_t)song.g[G_SLOT] - 1u);','''        if(song.g[G_SLOT]>4){ui_message("SD ERASE OFF");return;}
        project_erase((uint32_t)song.g[G_SLOT] - 1u);''')
# Keep internal section APIs untouched for A-D and song; route only manual slot 5.
edit('project.c','UI_SMALL static void project_save(uint32_t slot)','''#ifdef SDPROBE19_TARGET
static void sd25_project(int save);
#endif
UI_SMALL static void project_save(uint32_t slot)''')
inject('project.c','UI_SMALL static void project_save(uint32_t slot)', '''#ifdef SDPROBE19_TARGET
    if(slot==4u){sd25_project(1);return;}
#endif''')
inject('project.c','UI_SMALL static void project_load(uint32_t slot)', '''#ifdef SDPROBE19_TARGET
    if(slot==4u){sd25_project(0);return;}
#endif''')
# Prevent aliasing of SD to section A when drawing the slot.
edit('project.c','return proj_ok(&proj_slot[slot & 3u]);','return slot<4u && proj_ok(&proj_slot[slot]);')
p=src/'project.c';s=p.read_text();p.write_text(s+'\n#if defined(SDPROBE19_TARGET) && !defined(PROJ_HOST)\n#include "sd25_project.h"\n#endif\n')
# Verify the existing six-track snapshot APIs with the final step and independent drum 2.
p=Path('sloop/tests/song_audio_test.c');s=p.read_text();i=s.rindex('    return 0;')
p.write_text(s[:i]+'''
    { static project_t p; static proj_trk_t x[2];
      for(unsigned j=0;j<NTRK;j++){trk[j].p[P_SLEN]=128;trk[j].p[P_LEVEL]=40+j;}
      trk[0].step[127].n=1;trk[0].step[127].time=ST_NOTE;trk[0].step[127].note[0]=58;
      trk[NHEAVY].step[127].n=1;trk[NHEAVY].step[127].time=ST_NOTE;trk[NHEAVY].step[127].note[0]=71;
      TDRUM2->dstep[127].on[0]=0x20;
      m6[0][0]=42;
      proj_capture(&p);proj_trk_capture(&x[0],NHEAVY);proj_trk_capture(&x[1],TRK_DRUM2);
      drum_tw_pack(x[1].e,&drum_sts[1]);
      trk[0].step[127].note[0]=0;trk[NHEAVY].step[127].note[0]=0;
      TDRUM2->dstep[127].on[0]=0;m6[0][0]=0;
      assert(proj_ok(&p));proj_apply(&p,1);scene_extra_apply_pair(&p,&x[0],&x[1],3u);
      assert(trk[0].step[127].note[0]==58&&trk[NHEAVY].step[127].note[0]==71);
      assert(TDRUM2->dstep[127].on[0]==0x20&&m6[0][0]==42);
      assert(trk[0].p[P_SLEN]==128&&trk[NHEAVY].p[P_SLEN]==128&&TDRUM2->p[P_SLEN]==128);
      puts("SD25 six-track working-pattern capture/restore, step 128, drum 2 mix PASS");}
'''+s[i:])
