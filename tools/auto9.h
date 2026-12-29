/* SPDX-License-Identifier: GPL-3.0-only */
static const char ad_names[][12]={
 "INDIE ROCK","POST PUNK","ALT ROCK","ARENA ROCK",
 "DREAM POP","SHOEGAZE","BRITPOP","GRUNGE",
 "NEW WAVE","ATMOSPHERIC","ROCK","POP","FUNK","JAZZ","BLUES","BALLAD"};
/* Original 16-step anchors: kick, backbeat, pulse, colour, colour lane. */
static const uint16_t ad_map[16][5]={
 {0x0141,0x1010,0x5555,0x4000,5},{0x0505,0x1010,0x5555,0x8220,9},
 {0x0281,0x1010,0x5151,0x4004,5},{0x0105,0x1010,0x1111,0x4040,12},
 {0x0201,0x1010,0x4444,0x0101,12},{0x0441,0x1010,0x5555,0x1111,12},
 {0x0501,0x1010,0x5555,0x0040,5},{0x0241,0x1000,0x5555,0x8010,10},
 {0x1111,0x1010,0x4444,0x0808,7},{0x0001,0x0100,0x1010,0x0440,10},
 {0x0101,0x1010,0x5555,0x4000,5},{0x0401,0x1010,0x5151,0x1010,3},
 {0x0489,0x1010,0x5555,0x2040,5},{0x0101,0x1010,0x9999,0x1010,6},
 {0x0181,0x1010,0x9999,0x0800,7},{0x0041,0x0100,0x1111,0x1000,12}};
static uint8_t ad_k[4]={0,55,65,20},ad_arm;
static uint32_t ad_seed=12345;
static uint32_t ad_rand(void){
 ad_seed=ad_seed*1664525u+1013904223u;
 return (ad_seed>>16)%100;
}
static void ad_make(unsigned part){
 unsigned i,n=trk_len(TDS),style=ad_k[0],cx=ad_k[1],human=ad_k[3];
 const uint16_t *m=ad_map[style];
 int power=ad_k[2]+(part==2?20:part==0?-25:0);
 unsigned extra=1u<<((ad_rand()%7+1)*2);
 for(i=0;i<n;i++){
   dstep_t d={0};
   unsigned j=i&15,b=1u<<j,r=ad_rand(),v=ad_rand();
   unsigned lv=power>75?LV_HARD:power<35?LV_SOFT:LV_NORM;
   unsigned accent=power>=55?LV_HARD:lv;
   int shift=0;
   int fill=(i+4>=n || (i&63)>=60) && (cx>=35 || part==3);
   if(v<human && j){shift=(int)(ad_rand()%7)-3;if(r<45)lv=LV_SOFT;}
   if((b&m[0]) || (part!=0 && (b&extra) && cx>=45) || (part==2 && !(j&3)))
      dstep_set(&d,0,j?lv:accent,0);
   if((b&m[1]) && (part!=0 || j>=8))dstep_set(&d,2,accent,0);
   else if(part!=0 && (j&1) && r<cx/5)dstep_set(&d,2,LV_GHOST,0);
   if(fill && (i%2==0 || r<cx || part==3)){
      dstep_set(&d,(i&3)<2?10:9,lv,0);
   }else{
      unsigned color=(m[3]&b) && part!=0;
      if(color)dstep_set(&d,m[4],lv,0);
      if(!(color && m[4]==5) && ((m[2]&b) || (part==2 && !(j&1)) || (cx>60 && r<cx-60)))
          dstep_set(&d,style==13?12:4,(j&3)?lv:accent,0);
      if(part==3 && (j&3)==2)dstep_set(&d,9,lv,0);
   }
   if(!j && (part==2 || (part!=0 && i && !(i&63))))dstep_set(&d,11,accent,0);
   fm1_irq_off();
   TDS->dstep[i]=d; TDS->micro[i]=(int8_t)shift;
   step_fill_set(TDS,i,FC_NORM); lock_del(TDS,i,P_COUNT);
   fm1_irq_on();
 }
 TDS->seq_active=1;
}
#ifdef KITTEN_AUTO_DEVICE
static void section_store(uint32_t s);
#endif
static void ad_go(int all){
 unsigned i;
 if(song.playing || transport_req || rec_wait || ft_on){ad_arm=0;ui_message("STOP FIRST");return;}
 if(all){
   for(i=0;i<4;i++)if(project_used(i)){ad_arm=0;ui_message("ABCD IN USE");return;}
   if(!ad_arm){ui.msg_t=0;ad_arm=1;ui.force=1;return;}
 }
 ad_arm=0;
 undo_mark(TDS,(undo_sess+=4u)|3u);
 ad_seed^=fm1_ms;
#ifdef KITTEN_AUTO_DEVICE
 if(all){
    uint32_t seed=ad_seed;
    for(i=0;i<4;i++){ad_seed=seed;ad_make(i);section_store(i);}
 }else
#endif
 ad_make(1);
 ui_message(all?"ABCD CREATED":"DRUM READY");
 ui.force=1;
}
static void ad_draw(void){
 char b[12];
 unsigned i;
 cv_begin(240,84,C_BLACK);
 cv_text(8,6,&FONT_S,"AUTO DRUM      K1 STYLE",TE_DRUM);
 cv_text(8,28,&FONT_L,ad_names[ad_k[0]],C_WHITE);
 cv_text(8,64,&FONT_S,"STEPS",TE_G3);
 fmt_int(b,trk_len(TDS)); cv_text(64,64,&FONT_S,b,C_WHITE);
 cv_text(130,64,&FONT_S,"PLAY  LISTEN",TE_G3);
 cv_blit(0,0);
 cv_begin(240,100,C_BLACK);
 cv_text(8,4,&FONT_S,"K2 COMPLEXITY",C_WHITE);
 cv_text(8,34,&FONT_S,"K3 INTENSITY",C_WHITE);
 cv_text(8,64,&FONT_S,"K4 HUMANIZE",C_WHITE);
 for(i=1;i<=3;i++){
   fmt_int(b,ad_k[i]);cv_text(196,30*i-26,&FONT_S,b,C_WHITE);
   cv_rect(8,30*i-7,200,3,TE_G3);
   if(ad_k[i])cv_rect(8,30*i-7,2*ad_k[i],3,TE_DRUM);
 }
 cv_blit(0,84);
 cv_begin(240,56,C_BLACK);
 cv_text(8,5,&FONT_S,"OCT+  GENERATE",C_WHITE);
 cv_text(8,29,&FONT_S,ui.msg_t>1?ui.msg:ad_arm?"OCT-  CONFIRM ABCD":"OCT-  AUTO SONG",TE_DRUM);
 cv_blit(0,184);
}
