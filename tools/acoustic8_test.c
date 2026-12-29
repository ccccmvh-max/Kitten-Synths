/* SPDX-License-Identifier: GPL-3.0-only */
#define UI_PAGES_HARNESS_ONLY 1
#include "ui_pages_test.c"

int main(void)
{
    uint32_t i,j,e,k,n,total,prev=0,expected=0,seen[NBANK]={0};
    const uint8_t sample_set[]={0,2,3,4,5,6,7,4,5,1};
    const char *names[]={"KAWAI GRAND","SOLO VIOLIN","VIOLA","ORCH STRGS","CELLO","ELECT BASS","ACOUSTIC KIT","SLOW STR","CELLO SHORT","CONTRABASS"};
    panel=PANEL_DEFAULT;
    layers_init();
    settings.palette=4;
    palette_set(4);
    host_tracks_init();
    song.sel=0;
    bank_resolve();
    /* Exactly one legacy BANK entry for every preset. No silent fallback. */
    for (i=0;i<NBANK;i++) {
        if(bank_pi[i]==0xff) {printf("Unresolved BANK[%u] %s engine %u\n",i,BANK[i].name,BANK[i].e);return 1;}
    }
    for(e=0;e<NENGINES;e++) for(k=0;k<ENGINES[e]->npresets;k++) {
        n=0;
        for(i=0;i<NBANK;i++) n += BANK[i].e==e && bank_pi[i]==k;
        if(n!=1) {printf("BANK coverage %s engine %u hits %u\n",ENGINES[e]->presets[k].name,e,n);return 1;}
        expected++;
    }
    assert(expected==NBANK && browse_count()==NBANK);
    /* Every factory sound in the exact requested visual order (native preset index per engine). */
    n=0;
    for(j=0;j<NENGINES;j++) for(i=0;i<ENGINES[BROWSE_ENGINES[j]]->npresets;i++) {
        e=preset_at(n,&k);
        assert(e==BROWSE_ENGINES[j] && k==i);
        assert(!strcmp(preset_kind(n),ENGINES[e]->name));
        assert(!seen[browse_legacy(n)]++);
        assert(browse_rank(browse_legacy(n))==n);
        n++;
    }
    assert(n==NBANK);
    /* Selecting each actual sample via the same action as the hardware encoder. */
    for(i=0;i<10;i++) {
        for(j=0;j<NBANK;j++) if(preset_at(j,&k)==ENGI_SAMPLE && k==i) break;
        assert(j<NBANK);
        preset_go(j);
        assert(TSEL->eng_req==ENGI_SAMPLE && TSEL->preset==i && TSEL->p[P_E0]==sample_set[i]);
        assert(!strcmp(factory_sound_name(TSEL),names[i]));
        assert(preset_pos(&total)==j && total==NBANK+up_count());
        printf("SAMPLE %s -> set %u PASS\n",names[i],sample_set[i]);
    }
    apply_preset(0); TSEL->p[P_E0]=3;  /* manually changing KAWAI GRAND to VIOLA in EDIT */
    assert(TSEL->preset==0 && !strcmp(factory_sound_name(TSEL),"VIOLA"));
    {char b[13];trk_short_name(0,b);assert(!strcmp(b,"VIOLA"));}
    TSEL->p[P_E0]=SMP_NSETS; assert(!strcmp(factory_sound_name(TSEL),"USR1"));
    /* Factory favourite is persisted by legacy ID, not display position; PC uses that ID as before. */
    for(i=0;i<NBANK;i++) if(BANK[i].e==ENGI_SAMPLE && bank_pi[i]==2) break;
    assert(i<NBANK);fav[0]=i;
    e=preset_at(0,&k);assert(e==ENGI_SAMPLE && k==2 && !strcmp(preset_kind(0),"FAV"));
    preset_go(0);assert(TSEL->p[P_E0]==3 && fav_key()==i && preset_pos(&total)==0);
    {side_rec_t rec;side_fill(&rec);fav[0]=FAV_NONE;side_take(&rec);assert(fav[0]==i);}
    assert(preset_go_to(&trk[1],i)==0 && trk[1].eng_req==ENGI_SAMPLE && trk[1].preset==2);
    fav[0]=FAV_NONE;fav_at=-1;
    /* Track 4/LITE skips incompatible engines: no stuck preset scrolling. */
    song.sel=NHEAVY;
    n=browse_count(); assert(n>0 && n<NBANK);
    for(i=0;i<n;i++){e=preset_at(i,&k);assert(eng_allowed(NHEAVY,e));}
    set_engine(ENGI_DIGITAL);browse_engine(1);assert(TSEL->eng_req==ENGI_SAMPLE);
    browse_engine(-1);assert(TSEL->eng_req==ENGI_DIGITAL);
    song.sel=0;set_engine(ENGI_DIGITAL);browse_engine(1);assert(TSEL->eng_req==ENGI_MUUG);
    browse_engine(1);assert(TSEL->eng_req==ENGI_SAMPLE);
    /* Draw the actual preset panel using the host framebuffer; no clipped writes. */
    cv_begin(240, H_GRAPH, C_BLACK); graph_browse();
    printf("V04 preset bank: %u factory sounds, %u engines; labels, order, legacy favourites, MIDI and LITE PASS\n",expected,NENGINES);
    assert(NBANK==256 && FAV_N==60);
    for(i=0;i<30;i++){
        preset_go(i+browse_rank(246+(i%10)+(i>=10?-20:0)+(i>=20?10:0)));
        fav_toggle(1);
        assert(fav[i]==fav_key());
    }
    assert(fav[29]==245);
    {side_rec_t r;side_fill(&r);memset((char*)&r+112,255,64);side_take(&r);assert(fav[29]==245 && fav[30]==FAV_NONE);}
    for(i=0;i<30;i++){preset_go(30+i+browse_rank(i+1));fav_toggle(1);}
    preset_go(60+browse_rank(0));fav_toggle(1);assert(!fav_has(0));
    {side_rec_t r;side_fill(&r);memset(fav,255,sizeof fav);side_take(&r);assert(fav[59]==30);
    r.tail[2]^=1;side_take(&r);assert(fav[29]==245 && fav[30]==FAV_NONE);}
    {side_rec_t r;side_fill(&r);
     memset(fav,255,sizeof fav);side_take(&r);assert(fav[29]==245);
     set_engine(0);browse_engine(-1);assert(fav_window(preset_pos(&total))==30);
     preset_go(29);assert(fav_key()==245);browse_engine(1);assert(fav_at==-1 && TSEL->eng_req==0);
     preset_go(0);fav_toggle(0);assert(fav[0]==247 && fav[29]==FAV_NONE);
     r.extra[2]^=1;side_take(&r);assert(fav[0]==246 && fav[16]==FAV_NONE);
     memset((char*)&r+80,255,32);side_take(&r);assert(fav[15]==231 && fav[16]==FAV_NONE);
    }
    puts("V05 256 sounds, 30 favourites, K2, capacity, removal, CRC and V04 import PASS");
    assert(ENGINES[ENGI_NOISE]->npresets==1);
    set_engine(ENGI_NOISE);assert(!strcmp(factory_sound_name(TSEL),"OCEAN"));
    n=0;memset(fav,255,sizeof fav);
    for(i=0;i<NBANK;i++) if(retro_slot(i)){
        preset_go(browse_rank(i)+n);assert(fav_key()==i);
        printf("V06 %s PASS\n",factory_sound_name(TSEL));fav_toggle(1);n++;
    }
    assert(n==10);
    {side_rec_t r;side_fill(&r);memset(fav,255,sizeof fav);side_take(&r);
     for(i=0;i<10;i++)assert(retro_slot(fav[i]));
     r.fav[0]&=255u;r.fcrc=st_crc32(&r.fmagic,4u+sizeof r.fav);
     side_take(&r);assert(fav[9]==FAV_NONE && retro_slot(fav[8]));}
    puts("V06 OCEAN only, ten retro sounds, retired favourite migration PASS");
    memset(fav,255,sizeof fav);fav_at=-1;edits_used=0;song.sel=0;
    preset_go(0);edits_used=0;
    int orig=TSEL->p[P_ATK],v=(orig+27)%110;
    TSEL->p[P_ATK]=v;TSEL->p[P_REV]=71;TSEL->p[P_E4]=52;
    preset_go(1);preset_go(0);
    assert(TSEL->p[P_ATK]==v && TSEL->p[P_REV]==71 && TSEL->p[P_E4]==52);
    browse_engine(1);browse_engine(-1);assert(TSEL->p[P_ATK]==v);
    song.sel=1;preset_go(0);assert(TSEL->p[P_ATK]==orig);TSEL->p[P_ATK]=v+2;
    preset_go(2);preset_go(0);assert(TSEL->p[P_ATK]==v+2);
    song.sel=0;for(i=1;i<NBANK;i++)preset_go(i);
    preset_go(0);assert(TSEL->p[P_ATK]==v);
    browse_engine(-1);assert(az_active());
    preset_pos(&total);assert(total==NBANK+up_count());
    cv_begin(240,H_GRAPH,C_BLACK);graph_browse();
    for(i=0;i<total;i++)if(az_order[i]>=NBANK){assert(az_user_engine(az_order[i]-NBANK)<NENGINES);}
    for(i=1;i<total;i++)assert(!az_less(az_order[i],az_order[i-1]));
    for(i=0;i<total;i++)if(az_order[i]==browse_legacy(0))break;
    assert(i<total);preset_go(i);assert(TSEL->p[P_ATK]==v);
    fav_toggle(1);browse_engine(1);assert(!az_active() && fav_at==0 && TSEL->p[P_ATK]==v);
    browse_engine(1);assert(!az_active() && TSEL->eng_req==0);
    session_boot_reset();assert(TSEL->p[P_ATK]==orig && !edits_used);
    {uint32_t prev=TSEL->preset;
     edits_used=sizeof edits;memset(edits,0,sizeof edits);TSEL->p[P_ATK]=v;

     for(i=0;i<sizeof edits;i+=4)edits[i+1]=12;
     preset_go(1);assert(TSEL->preset==prev && TSEL->p[P_ATK]==v);edits_used=0;}
    printf("V07 60 FAV, migration, independent tracks, full browse, A-Z, FAV and reboot PASS\n");
    return 0;
}
