#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define UI_SMALL
#define G_SLOT 0
static struct{uint32_t magic;}proj_slot[4];
static uint8_t scene_extra_valid[4];
static uint8_t sd26_session,arrangement_enabled,sec_dirty,scene_extra_dirty,song_dirty;
static int8_t live_sec,fav_at;
static int arrangement,transport_req,rec_wait,quiet,edits_used,calls,irq;
static uint8_t az_on[4],sd24_sel[4];
static struct{uint8_t playing,sel;int16_t g[1];}song;
static struct{uint8_t valid;}undo;
static struct{uint8_t cursor,bank,note_k;}ui;
static const char*msg;
static void ui_message(const char*m){msg=m;}
static void fm1_irq_off(void){assert(!irq);irq=1;}
static void fm1_irq_on(void){assert(irq);irq=0;}
static void arr_defaults(int*a){assert(irq);*a=1;}
static int audio_quiet(void){return quiet;}
static void project_new(void){assert(!irq);calls++;}
#include "sd27_new.h"
int main(void){
    for(int i=0;i<4;i++){proj_slot[i].magic=54;scene_extra_valid[i]=3;az_on[i]=1;sd24_sel[i]=2;}
    arrangement=23;arrangement_enabled=1;sec_dirty=scene_extra_dirty=song_dirty=15;live_sec=3;edits_used=100;
    fav_at=4;undo.valid=1;song.sel=3;ui.cursor=32;ui.bank=2;ui.note_k=1;song.g[G_SLOT]=1;
    quiet=0;sd27_new();assert(!calls&&!sd26_session&&proj_slot[0].magic==54);
    quiet=1;song.playing=1;sd27_new();assert(!calls);
    song.playing=0;sd27_new();assert(calls==1&&sd26_session);
    for(int i=0;i<4;i++)assert(!proj_slot[i].magic&&!scene_extra_valid[i]&&!az_on[i]&&!sd24_sel[i]);
    assert(arrangement==1&&!arrangement_enabled&&live_sec==-1&&!sec_dirty&&!scene_extra_dirty&&!song_dirty);
    assert(!edits_used&&fav_at==-1&&!undo.valid&&!song.sel&&!ui.cursor&&!ui.bank&&!ui.note_k&&song.g[G_SLOT]==5);
    assert(!strcmp(msg,"NEW SD PROJECT"));
    song.g[G_SLOT]=9;sd27_new();assert(song.g[G_SLOT]==9);
    puts("SD27 NEW: stopped-only, clears all RAM sections/song/edit cache, stock reset call, retains selected SD slot PASS");
}
