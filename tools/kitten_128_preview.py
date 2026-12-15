#!/usr/bin/env python3
from pathlib import Path
import sys
root=Path(sys.argv[1]); src=root/'firmware/src'
def change(path,old,new,n=1):
    p=root/path;s=p.read_text()
    if s.count(old)!=n: raise RuntimeError(f'{path}: expected {n}, found {s.count(old)}: {old[:90]}')
    p.write_text(s.replace(old,new))
def edit(file,old,new,n=1): change('firmware/src/'+file,old,new,n)
edit('core.h','#define NSTEP 64','#define NSTEP 128')
p=src/'project.c';s=p.read_text().replace('#define PROJ_MAGIC 0x46554E36u','#define PROJ_MAGIC 0x46554E37u');a=s.index('typedef struct {                               /* a track of format 5');b=s.index('_Static_assert(sizeof(project_v2_t)',a);s=s[:a]+s[a:b].replace('NSTEP','64u')+s[b:];s=s.replace('sizeof(project_t) <= 3840u','sizeof(project_t) == 6632u').replace('project_t proj_slot[4] __attribute__((section(".noinit")));','project_t proj_slot[4] __attribute__((section(".pool")));');a=s.index('static void proj_trk_from_v3');b=s.index('/* n bytes of a stored project',a);t=s[a:b].replace('k < NSTEP','k < 64u').replace('sizeof q->t[i].step);','sizeof v4->t[i].step);',1).replace('sizeof d->step);\n        for (k = 0; k < 64u;','sizeof s->step);\n        for (k = 0; k < 64u;');t=t.replace('for (k = 0; k < 64u; k++)\n                q->t[i].step[k].time = ST_REST;','for (k = 0; k < NSTEP; k++)\n                q->t[i].step[k].time = ST_REST;');s=s[:a]+t+s[b:];s=s.replace('} proj_tmp;','} proj_tmp __attribute__((section(".noinit")));').replace('static project_t autosave_buf __attribute__((section(".pool")));','static project_t autosave_buf __attribute__((section(".noinit")));').replace('sizeof(project_t) <= ST_PAYLOAD_MAX','sizeof(project_t) <= ST_PROJECT_MAX');p.write_text(s)
edit('storage.c','#define ST_PAYLOAD_MAX (ST_SECTOR - ST_PAYLOAD_OFF)','#define ST_PAYLOAD_MAX (ST_SECTOR - ST_PAYLOAD_OFF)\n#define ST_PROJECT_MAX (2u * ST_SECTOR - ST_PAYLOAD_OFF)\n#define ST_KITTEN_MAX (3u * ST_SECTOR - ST_PAYLOAD_OFF)')
edit('storage.c','typedef struct {\n    uint32_t magic;', '''static uint32_t st_capacity(uint32_t obj)
{
    if (obj == OBJ_KITTEN || obj == OBJ_KITDRUM) return ST_KITTEN_MAX;
    if (obj == OBJ_AUTOSAVE || (obj >= OBJ_PROJECT0 && obj < OBJ_UPRESET0)) return ST_PROJECT_MAX;
    return ST_PAYLOAD_MAX;
}
typedef struct {
    uint32_t magic;''')
p=src/'storage.c';s=p.read_text();a=s.index('    if (obj == OBJ_AUTOSAVE)\n',s.index('static uint32_t st_sector'));b=s.index('    if (obj == OBJ_FM6BANK)',a);s=s[:a]+'''    if (obj == OBJ_AUTOSAVE) return 0xB0000u + copy * 0x2000u;
    if (obj == OBJ_KITTEN) return 0xC2000u;
    if (obj == OBJ_KITDRUM) return 0xC5000u;
'''+s[b:];s=s.replace('return 0x97000u + (obj - OBJ_PROJECT0) * 2u * ST_SECTOR + copy * ST_SECTOR;','return (obj < OBJ_PROJECT0 + 2u ? 0x97000u + (obj - OBJ_PROJECT0) * 0x4000u : 0xA8000u + (obj - OBJ_PROJECT0 - 2u) * 0x4000u) + copy * 0x2000u;');s=s.replace('#define st_buf (main_scratch.st)\n_Static_assert(sizeof main_scratch.st == ST_PAYLOAD_MAX, "the scratch holds a payload");','#define st_buf (work_scratch.flash.data)\n_Static_assert(sizeof work_scratch.flash.data == ST_KITTEN_MAX, "the scratch holds a payload");');s=s.replace('h->len > ST_PAYLOAD_MAX','h->len > st_capacity(obj)').replace('len + len2 + len3 > ST_PAYLOAD_MAX','len + len2 + len3 > st_capacity(obj)');s=s.replace('        if ((rc = st_prog(base + ST_PAYLOAD_OFF + off, st_buf + off, n)) != 0)','        uint32_t dst = base + ST_PAYLOAD_OFF + off;\n        if (!(dst & (ST_SECTOR - 1u)) && (rc = st_erase(dst)) != 0) return rc;\n        if ((rc = st_prog(dst, st_buf + off, n)) != 0)');p.write_text(s)
p=src/'eng_sample.c';s=p.read_text();a=s.index('#define SMP_USER_LEN');b=s.index('#define SMP_USER_DATA',a);s=s[:a]+'''/* 32 KiB USR1, 56 KiB USR2; USR3 and USR4 unchanged. */
#define SMP_USER_LEN(k) ((k) == 0u ? 0x8000u : (k) == 1u ? 0xE000u : (k) == 2u ? SMP_USER_SIZE : SMP_USER_SIZE - 0x1000u)
'''+s[b:];p.write_text(s)
p=src/'kitten_store.c';s=p.read_text().replace('#define KS_MAX 3800u','#define KS_MAX 12000u').replace('KS_MAX <= ST_PAYLOAD_MAX && sizeof proj_tmp >= KS_MAX','KS_MAX <= ST_KITTEN_MAX && sizeof work_scratch.flash.kitten >= KS_MAX').replace('&proj_tmp','work_scratch.flash.kitten').replace('0x4B534331u','0x4B534332u').replace('0x4B534431u','0x4B534432u');s=s.replace('else\n        proj_trk_capture(r, TRK_DRUM2);\n    drum_tw_pack(r->e, &drum_sts[1]);','else {\n        proj_trk_capture(r, TRK_DRUM2);\n        drum_tw_pack(r->e, &drum_sts[1]);\n    }');p.write_text(s)
(root/'firmware/src/scratch.h').write_text('''/* SPDX-License-Identifier: GPL-3.0-only */
#pragma once
#include <stdint.h>
#define CV_MAX (240u * 124u)
#define CV_COLORS 512u
#define ST_LARGE_BYTES (3u * 4096u - 256u)
static union {
    struct { uint8_t px[CV_MAX], high[CV_MAX/8u]; uint16_t rgb[CV_COLORS], row[2][240]; } canvas;
    struct { uint8_t data[ST_LARGE_BYTES], kitten[ST_LARGE_BYTES]; } flash;
} work_scratch __attribute__((section(".pool"),aligned(4)));
static union { int16_t vis[2][512]; int16_t snap[512]; } main_scratch __attribute__((aligned(4)));
''')
p=src/'gfx.c';s=p.read_text();a=s.index('#define CV_MAX');b=s.index('static uint32_t cv_w',a);s=s[:a]+'''#include "scratch.h"
#define cv_px (work_scratch.canvas.px)
#define cv_high (work_scratch.canvas.high)
#define cv_rgb (work_scratch.canvas.rgb)
#define cv_row (work_scratch.canvas.row)
static uint16_t cv_used, cv_last, cv_cache[256];
'''+s[b:];a=s.index('static void cv_begin');b=s.index('static UI_SMALL void cv_line',a);s=s[:a]+'''UI_SMALL static uint32_t cv_index(uint16_t color)
{
    uint16_t c = swap16(color);
    uint32_t k, hash;
    if (cv_rgb[cv_last] == c) return cv_last;
    hash = (uint8_t)(c ^ c >> 8); k = cv_cache[hash];
    if (k >= cv_used || cv_rgb[k] != c) {
        for (k=0;k<cv_used && cv_rgb[k]!=c;k++) {}
        if (k==cv_used) {
            if (cv_used==CV_COLORS) return cv_last;
            cv_rgb[cv_used++]=c;
        }
        cv_cache[hash]=(uint16_t)k;
    }
    cv_last=(uint16_t)k; return k;
}
static inline void cv_put(uint32_t p, uint32_t k)
{
    uint32_t m=1u<<(p&7u);
    cv_px[p]=(uint8_t)k;
    cv_high[p>>3]=(uint8_t)((cv_high[p>>3]&~m)|((k&256u)?m:0u));
}
static inline uint16_t cv_get(uint32_t p) { return cv_rgb[cv_px[p]|(((cv_high[p>>3]>>(p&7u))&1u)<<8)]; }
UI_SMALL static void cv_begin(uint32_t w,uint32_t h,uint16_t bg)
{
    if(w*h>CV_MAX)h=CV_MAX/w;
    lcd_sync(); cv_w=w;cv_h=h;cv_used=1;cv_last=0;cv_rgb[0]=swap16(bg);
    memset(cv_px,0,w*h);memset(cv_high,0,(w*h+7u)/8u);
}
UI_SMALL static void cv_blit_from(uint32_t x,uint32_t y,uint32_t r0)
{
    uint32_t r,i;
    if(r0>=cv_h||!cv_w)return;
    for(r=r0;r<cv_h;r++) {
        uint16_t *row=cv_row[r&1u];
        for(i=0;i<cv_w;i++)row[i]=cv_get(r*cv_w+i);
        lcd_blit(x,y+r,cv_w,1,row);
    }
    lcd_sync();
}
static void cv_blit(uint32_t x,uint32_t y){cv_blit_from(x,y,0);}
static inline void cv_pset(int32_t x,int32_t y,uint16_t c)
{
    y+=cv_oy;
    if((uint32_t)x<cv_w&&(uint32_t)y<cv_h)cv_put((uint32_t)y*cv_w+(uint32_t)x,cv_index(c));
}
UI_SMALL static void cv_rect(int32_t x,int32_t y,int32_t w,int32_t h,uint16_t c)
{
    int32_t x1=x+w,y1=y+h+cv_oy,i;
    y+=cv_oy;if(x<0)x=0;if(y<0)y=0;
    if(x1>(int32_t)cv_w)x1=(int32_t)cv_w;if(y1>(int32_t)cv_h)y1=(int32_t)cv_h;
    if(x>=x1||y>=y1)return;
    uint32_t k=cv_index(c);
    for(;y<y1;y++)for(i=x;i<x1;i++)cv_put((uint32_t)y*cv_w+(uint32_t)i,k);
}
'''+s[b:];p.write_text(s)
edit('ui_vis.c','#define VIS_N 6u','#define VIS_N 5u')
edit('ui_vis.c',', "CIRCLE", "KITTEN"',', "CIRCLE"')
edit('ui_vis.c','        case 4: vis_ring(); break;\n        default: vis_kitten(); break;','        default: vis_ring(); break;')
edit('ui_vis.c','"/6", 3','"/5", 3')
edit('splash.c','#define FELUCCA_LOGO_TEXT 0','#define FELUCCA_LOGO_TEXT 1')
p=src/'ui_studio.c';s=p.read_text().replace('P_SLEN], 1, 64)','P_SLEN], 1, NSTEP)');p.write_text(s)
edit('ui_input.c','LENS[3] = {16u, 32u, 64u}','LENS[4] = {16u, 32u, 64u, 128u}')
edit('ui_input.c','for (i = 0; i < 3; i++) if (LENS[i]','for (i = 0; i < 4; i++) if (LENS[i]')
edit('ui_input.c','for (i = 2; i >= 0; i--) if (LENS[i]','for (i = 3; i >= 0; i--) if (LENS[i]')
edit('ui_layers.c','(t->p[P_SLEN] - 1) * 1000 / 63','(t->p[P_SLEN] - 1) * 1000 / (NSTEP - 1)')
p=root/'web/editor.html';s=p.read_text();s=s.replace('const parseState = { ntrk: 4 };','const parseState = { ntrk: 4, nstep: 64 };').replace('parseState.ntrk = o.ntrk || 4;','parseState.ntrk = o.ntrk || 4;\n    if (!o.nstep) o.nstep = 128;\n    parseState.nstep = o.nstep;').replace('step: r.b(), len: r.b(), meter: r.b()','step: r.b(), len: r.b() || 128, meter: r.b()').replace('.slice(0, 16); while (o.fill.length < 16)','.slice(0, parseState.nstep / 4); while (o.fill.length < parseState.nstep / 4)').replace('Math.min(64, track.p[29] || 16)','Math.min(parseState.nstep, track.p[29] || 16)').replace('SMP.slotData = (k) => SMP.MAX_DATA - (k === 3 ? 0x1000 : 0);','SMP.slotData = (k) => SMP.MAX_DATA - (k === 3 ? 0x1000 : parseState.nstep === 128 ? (k === 0 ? 0xC000 : k === 1 ? 0x6000 : 0) : 0);');p.write_text(s)
preview=r'''
static struct { uint8_t pending, track, count, note[4], vel[4]; uint32_t wait; } pv_req;
static struct { uint8_t track, count, note[4]; uint32_t left; } pv_play;
static void pv_stop(void)
{
    uint32_t i;
    for(i=0;i<pv_play.count;i++)trk_note_off(&trk[pv_play.track],pv_play.note[i]);
    pv_play.count=0;pv_play.left=0;
}
static int pv_blocked(void)
{
    uint32_t i,k;
    if(song.playing||song.rec||transport_req||rec_wait||ft_on||fm1_in.notes||mi_r!=mi_w)return 1;
    for(i=0;i<NTRK;i++)for(k=0;k<4u;k++)
        if(live_held[i][k]||mi_trk_held[i][k]||sus_wait[i][k])return 1;
    return 0;
}
static void pv_submit(track_t *t,const uint8_t *note,const uint8_t *vel,uint32_t count)
{
    uint32_t i;
    if(song.playing||song.rec||rec_wait||ft_on||fm1_in.notes)return;
    fm1_irq_off();pv_req.track=(uint8_t)(t-trk);pv_req.count=(uint8_t)count;
    for(i=0;i<count;i++){pv_req.note[i]=note[i];pv_req.vel[i]=vel[i];}
    pv_req.wait=FS;pv_req.pending=1;fm1_irq_on();
}
static void pv_sound(track_t *t)
{
    uint8_t n=(uint8_t)(is_drum(t)?LANE_NOTE[0]:48u),v=96u;
    pv_submit(t,&n,&v,1u);
}
static void pv_step(track_t *t,uint32_t idx)
{
    uint8_t n[4],v[4];uint32_t i,c=0;
    if(idx>=trk_len(t)||is_drum(t))return;
    const step_t *s=&t->step[idx];
    if(s->time==ST_NOTE){c=s->n>4u?4u:s->n;for(i=0;i<c;i++){n[i]=s->note[i];v[i]=(uint8_t)step_vel(s,i);}}
    pv_submit(t,n,v,c);
}
static void pv_tick(uint32_t n)
{
    uint32_t i;
    if(pv_blocked()){pv_req.pending=0;pv_stop();return;}
    if(pv_play.count){if(pv_play.left<=n||pv_req.pending)pv_stop();else pv_play.left-=n;}
    if(!pv_req.pending)return;
    if(!pv_req.count){pv_req.pending=0;return;}
    track_t *t=&trk[pv_req.track];
    if(!is_drum(t)&&(t->xf_on||t->eng_req!=t->engine||t->pold)){
        if(pv_req.wait<=n)pv_req.pending=0;else pv_req.wait-=n;return;
    }
    pv_req.pending=0;pv_play.track=pv_req.track;
    for(i=0;i<pv_req.count;i++){trk_note_on(t,pv_req.note[i],pv_req.vel[i]);if(!is_drum(t))pv_play.note[pv_play.count++]=pv_req.note[i];}
    pv_play.left=FS/3u;
}
'''
edit('seq.c','/* play one synth step: TIE extends, REST releases, NOTE (re)triggers;',preview+'\n/* play one synth step: TIE extends, REST releases, NOTE (re)triggers;')
edit('seq.c','    uint32_t i, pr, adv;\n','    uint32_t i, pr, adv;\n    if(pv_blocked()){pv_req.pending=0;pv_stop();}\n')
edit('seq.c','    keyboard_block();\n    drum_audition_poll();','    pv_tick(n);\n    keyboard_block();\n    drum_audition_poll();')
edit('ui.c','    ui_say("ENGINE ", ENGINES[TSEL->eng_req]->name);\n    ui.force = 1;','    ui_say("ENGINE ", ENGINES[TSEL->eng_req]->name);\n    pv_sound(TSEL);\n    ui.force = 1;')
edit('ui.c','        up_load(k);\n        return;','        if (!up_load(k)) pv_sound(TSEL);\n        return;')
edit('ui.c','    apply_preset(k);\n    ui.force = 1;','    apply_preset(k);\n    pv_sound(TSEL);\n    ui.force = 1;')
edit('ui_input.c','        for (; steps < 0; steps++)\n            note_walk(-1);\n        break;','        for (; steps < 0; steps++)\n            note_walk(-1);\n        pv_step(t, ui.cursor);\n        break;')
edit('ui_input.c','            st->time = ST_NOTE;\n            ui.note_k = 0;\n            break;','            st->time = ST_NOTE;\n            ui.note_k = 0;\n            pv_step(t, ui.cursor);\n            break;')
edit('ui_input.c','        last_note = st->note[k];\n        break;','        last_note = st->note[k];\n        pv_step(t, ui.cursor);\n        break;')
edit('ui_input.c','        if (is_drum(TSEL))\n            TSEL->p[P_E0] = (int16_t)clamp(TSEL->p[P_E0] + s, 0, DRUM_KITS - 1);   /* (2.8-kitten: either drum track) */','        if (is_drum(TSEL)) {\n            TSEL->p[P_E0] = (int16_t)clamp(TSEL->p[P_E0] + s, 0, DRUM_KITS - 1); pv_sound(TSEL);\n        }')
edit('ui_studio.c','if (drum_preview) audition_lane(lane);','if (!song.playing && !rec_wait && !ft_on) audition_lane(lane);')
edit('ui_studio.c','if (c != drum_cursor && drum_preview) audition_step(&TDS->dstep[c]);','if (c != drum_cursor && !song.playing && !rec_wait && !ft_on) audition_step(&TDS->dstep[c]);')
edit('ui_studio.c','    if ((s = panel_enc(EN_PRESET))) TDS->p[P_E0] = (int16_t)clamp(TDS->p[P_E0] + s, 0, DRUM_KITS - 1);','    if ((s = panel_enc(EN_PRESET))) { TDS->p[P_E0] = (int16_t)clamp(TDS->p[P_E0] + s, 0, DRUM_KITS - 1); pv_sound(TDS); }')
edit('ui_studio.c','            if (k == 0) TDS->p[P_E0] = (int16_t)clamp(TDS->p[P_E0] + s, 0, DRUM_KITS - 1);','            if (k == 0) { TDS->p[P_E0] = (int16_t)clamp(TDS->p[P_E0] + s, 0, DRUM_KITS - 1); pv_sound(TDS); }')
edit('upreset.c','        up_load(k);\n        ui_say("LOADED ", l);','        if (!up_load(k)) pv_sound(TSEL);\n        ui_say("LOADED ", l);')
edit('ui_input.c','    *vp = (int16_t)v;\n    if (pg->scope == SC_MUUG)','    *vp = (int16_t)v;\n    if (pg->scope != SC_GLOBAL && !is_drum(TSEL) && d->names && id >= P_E0 && id < P_COUNT) pv_sound(TSEL);\n    if (pg->scope == SC_MUUG)')
edit('ui_input.c','            if (!is_drum(TSEL) && p_lockable(ENGINES[TSEL->eng_req % NENGINES]->macro[k & 3u]))','            if (!is_drum(TSEL) && d->names && ENGINES[TSEL->eng_req % NENGINES]->macro[k & 3u] >= P_E0) pv_sound(TSEL);\n            if (!is_drum(TSEL) && p_lockable(ENGINES[TSEL->eng_req % NENGINES]->macro[k & 3u]))')
# Update regression assertions for the new format, not the sound engine.
change('tests/lite_part_test.c','sizeof q == 3816u && PROJ_NTRK == 4u && sizeof q <= 4096u - 256u','sizeof q == 6632u && PROJ_NTRK == 4u && sizeof q <= 8192u - 256u')
p=root/'tests/project_test.c';s=p.read_text();s=s.replace('k < NSTEP; k++) {','k < 64u; k++) {',2).replace('sizeof(project_t) <= 3840u && 4u * sizeof(project_t) <= 0x3D50u - 256u && sizeof(project_t) == 3816u','sizeof(project_t) <= 7936u && sizeof(project_t) == 6632u').replace('format 6 fits one flash object (3816 of 3840 bytes); 4 slots fit .noinit (with panel, settings, dbg, bootguard)','format 7 fits two sectors (6632 of 7936 bytes)').replace('sizeof q2.t[t].step);','sizeof v4.t[t].step);').replace('lock[6].step = 64,','lock[6].step = 128,').replace('step 64 / param 200','step 128 / param 200');p.write_text(s)
p=root/'tests/storage_test.c';s=p.read_text();a=s.index('                int data = a >=');b=s.index('            }\n        bad += check("data stays',a);s=s[:a]+'''                uint32_t end = a + st_capacity(o) + ST_PAYLOAD_OFF;
                int data = (a >= 0x97000u && end <= 0xA0000u) || (a >= 0xA8000u && end <= 0xB4000u) || (a >= 0xC2000u && end <= 0xC8000u);
                int ups = a >= 0xDC000u && end <= 0xE0000u;
                int glob = a >= 0xFC000u && end <= 0xFF000u, fm6 = a >= 0xE5000u && end <= 0xE7000u;
                inside &= (data || ups || glob || fm6) && !(a & 0xFFFu);
                for (o2 = 0; o2 < OBJ_COUNT; o2++)
                    for (c2 = 0; c2 < 2u; c2++) {
                        uint32_t b = st_sector(o2,c2);
                        if ((o2 != o || c2 != c) && !((o2 == OBJ_KITTEN || o2 == OBJ_KITDRUM) && o2 == o) && b < end && a < b + st_capacity(o2) + ST_PAYLOAD_OFF)
                            apart = 0;
                    }
'''+s[b:];s=s.replace('static uint8_t a2[3816], got3[3816];','static uint8_t a2[6632], got3[6632];');p.write_text(s)
p=root/'tests/kitten_store_test.c';s=p.read_text().replace('nor + 0xFB000','nor + st_sector(OBJ_KITTEN, 0)').replace('nor[0xFA000] != 0xFF && SMP_USER_OFF(3u) + SMP_USER_LEN(3u) == 0xFA000u','nor[st_sector(OBJ_KITDRUM, 0)] != 0xFF && SMP_USER_OFF(1u) + SMP_USER_LEN(1u) == st_sector(OBJ_KITTEN, 0) && st_sector(OBJ_KITTEN, 0) + 0x3000u == st_sector(OBJ_KITDRUM, 0)').replace("its sector is the one after USR4's 76 KiB, below the LITE part's","its sectors are after USR2 and the LITE storage");p.write_text(s)
(root/'tests/preview128_test.c').write_text('''#define main hostsim_main
#include "hostsim.c"
#undef main
#include <assert.h>
int main(void) {
    uint32_t i;
    host_tracks_init(); host_preset(&trk[0],0,5);
    for (i=0;i<NTRK;i++) {trk[i].p[P_SLEN]=128; assert(trk_len(&trk[i])==128);}
    uint8_t note[]={60}; put_step(&trk[0],127,1,note,ST_NOTE,0);
    step_t saved=trk[0].step[127];
    pv_step(&trk[0],127); pv_tick(CTL);
    assert(pv_play.count==1 && pv_play.note[0]==60);
    assert(!memcmp(&saved,&trk[0].step[127],sizeof saved));
    pv_tick(FS/3u); assert(!pv_play.count);
    pv_sound(&trk[0]); pv_tick(CTL); assert(pv_play.count==1);
    song.playing=1; pv_tick(CTL); assert(!pv_play.count && !pv_req.pending);
    puts("128 steps on six tracks; step/preset preview and stop without editing PASS");
    return 0;
}
''')
print('128-step project and preview changes applied to November 22 source')
