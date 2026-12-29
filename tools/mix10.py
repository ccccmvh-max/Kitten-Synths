from pathlib import Path
src=Path('sloop/firmware/src')
def rep(f,a,b,n=1):
 p=src/f
 s=p.read_text()
 assert s.count(a)==n,(f,a,s.count(a))
 p.write_text(s.replace(a,b))
rep('splash.c','V09 AUTODRUM','V10 MIXER 6')
d='drums.c'
rep(d,'static drum_st_t drum_sts[2];','''/* Track 6 only. Zero-initialized trims preserve earlier projects.
   Each lane stores attenuation 0..100, send 0=inherit or 1..101, signed pan in 7 bits. */
static uint8_t m6[16][3];
static drum_st_t drum_sts[2];''')
rep(d,'        g = mulq15(lvl, v->vel * 258);','''        g = mulq15(lvl, v->vel * 258);
        int32_t left=gl,right=gr,wet=send;
        if(d2){
            const uint8_t *a=m6[lane_of_note(v->note)];
            int p=(int8_t)(a[2]<<1)>>1;
            g=g*(100-a[0])/100;
            if(a[1])wet=send_thr((a[1]-1)*32766/100,thr_rev);
            if(p>0)left=left*(64-p)>>6;
            if(p<0)right=right*(64+p)>>6;
        }''')
p=src/d
s=p.read_text()
i=s.index('int32_t left=gl')
p.write_text(s[:i]+s[i:].replace('DRUM_VOICE_GL(k, gl)','DRUM_VOICE_GL(k, left)').replace('DRUM_VOICE_GR(k, gr)','DRUM_VOICE_GR(k, right)').replace('if (send)','if (wet)').replace('mulq15(s, send)','mulq15(s, wet)'))
# Embed seven bits in each signed word above the 9 bits used by the original parameters.
# Only drum 2 companion records use this tag. Synth tracks and primary projects are unmodified.
rep('project.c','    d->engine = trk[j].eng_req;', '''    d->engine = trk[j].eng_req;
    if(j==TRK_DRUM2){
        _Static_assert(PROJ_NC6>=sizeof m6,"parameter capacity");
        d->engine=0xA6;
        for(k=0;k<sizeof m6;k++)
            d->p[k]=(int16_t)((d->p[k]&511)|(((uint8_t*)m6)[k]<<9));
    }''')
rep('project.c','        for (i = 0; i < P_COUNT; i++) {                 /* every value back inside its range */','''        for (i = 0; i < P_COUNT; i++) {                 /* every value back inside its range */
            if(k==TRK_DRUM2 && i<sizeof m6){
                uint16_t w=(uint16_t)s->p[i];
                ((uint8_t*)m6)[i]=s->engine==0xA6?w>>9:0;
                if(s->engine==0xA6){
                    t->p[i]=(int16_t)clamp((int16_t)(w<<7)>>7,TP[i].min,TP[i].max);
                    continue;
                }
            }''')
u='ui_studio.c'
rep(u,'UI_SMALL static void drum_screen_draw(void)','''static int kit6(void){return song.sel==TRK_DRUM2 && drum_page==1;}
UI_SMALL static void drum_screen_draw(void)''')
rep(u,'if (drum_page == 2u && i == drum_lane)','if ((drum_page == 2u || kit6()) && i == drum_lane)')
rep(u,'if (drum_page == 2u && notes)','if ((drum_page == 2u || kit6()) && notes)')
rep(u,'            fmt_int(v[0], (int32_t)kit + 1);','''            fmt_int(v[0], (int32_t)kit + 1);''')
rep(u,'            te_dials(184, LK, val, ratio, 2u, &footer);','''            static const char *const mixlab[4]={"sound","level","reverb","pan"};
            if(kit6()){
                uint8_t *a=m6[drum_lane];
                int pan=(int8_t)(a[2]<<1)>>1;
                int wet=a[1]?a[1]-1:DRREV(TDS)*100/127;
                str_cpy(v[0],LANE_SHORT[drum_lane],8);
                fmt_int(v[1],100-a[0]);fmt_int(v[2],wet);fmt_int(v[3],pan);
                ratio[0]=drum_lane*1000/15;ratio[1]=(100-a[0])*10;
                ratio[2]=wet*10;ratio[3]=(pan+64)*1000/128;
            }
            te_dials(184, kit6()?mixlab:LK, val, ratio, 2u, &footer);''')
rep(u,'            if (k == 0) { TDS->p[P_E0]', '''            if(kit6()){
                uint8_t *a=m6[drum_lane];
                if(!k){
                    uint8_t l=(uint8_t)clamp(drum_lane+s,0,15);
                    if(l!=drum_lane)drum_hear(l);
                    drum_lane=l;
                }else if(k==1)a[0]=clamp(a[0]-s,0,100);
                else if(k==2)a[1]=1+clamp((a[1]?a[1]-1:DRREV(TDS)*100/127)+s,0,100);
                else a[2]=clamp(((int8_t)(a[2]<<1)>>1)+s,-64,63)&127;
                ui.force=1;
                continue;
            }
            if (k == 0) { TDS->p[P_E0]''')
rep('../..'+'/tests/kitten_store_test.c','        drum_sts[1].tune[2] = 5;', '''        for(int i=0;i<48;i++)((uint8_t*)m6)[i]=(i*7)%101;
        drum_sts[1].tune[2] = 5;''')
rep('../../tests/kitten_store_test.c','        check("6. a load of A: done"', '''        memset(m6,0,sizeof m6);
        check("6. a load of A: done"''')
rep('../../tests/kitten_store_test.c','        check("6. ... kit, level, pan, length back"', '''        int match=1;
        for(int i=0;i<48;i++)if(((uint8_t*)m6)[i]!=(i*7)%101)match=0;
        check("MIX10 all 48 values after flash reload",match);
        check("6. ... kit, level, pan, length back"''')
rep('../../tests/drum2_test.c','    return fails != 0;', '''    for(int test=0;test<5;test++){
        int32_t l[CTL]={0},r[CTL]={0},wet[CTL]={0},dl[CTL]={0};
        unsigned le=0,re=0,we=0;
        memset(drum_sts,0,sizeof drum_sts);
        dcur=&drum_sts[test==4?0:1];
        DTRK->p[P_E0]=0;DTRK->p[P_PAN]=0;
        DTRK->p[P_LEVEL]=song.g[G_DRLVL]=100;
        DTRK->p[P_REV]=song.g[G_DRREV]=0;
        memset(m6,0,sizeof m6);
        m6[0][0]=test==0?100:0;m6[0][1]=101;m6[0][2]=test==2?63:64;
        drum_on(test==3?38:36,110);
        for(int b=0;b<10;b++){
            drums_render(l,r,wet,dl,CTL);
            for(int i=0;i<CTL;i++){le+=abs(l[i]);re+=abs(r[i]);we+=abs(wet[i]);}
        }
        printf("MIX10 %d L%u R%u W%u\\\\n",test,le,re,we);
        check("MIX10 mute / left / right / other pad / track 5",test==0?!le&&!re&&!we:test==1?le&&!re&&we:test==2?re>le*20&&we:le&&le==re&&!we);
    }
    return fails != 0;''')
rep('ui_input.c','    memset(drum_sts[1].dec, 0, sizeof drum_sts[1].dec);','''    memset(drum_sts[1].dec, 0, sizeof drum_sts[1].dec);
    memset(m6,0,sizeof m6);''')
for fn in ['uint32_t ad_rand','void ad_make','void ad_go','void ad_draw']:
 rep(u,'static '+fn+'(', 'UI_SMALL static '+fn+'(')
rep('../../tests/acoustic_only_test.c','    assert(TDRUM2->p[P_E0]==5);','''    assert(TDRUM2->p[P_E0]==5);
    for(unsigned i=0;i<48;i++){
        assert(TP[i].min>=-256 && TP[i].max<=255);
        TDRUM2->p[i]=TP[i].max;
        ((uint8_t*)m6)[i]=(i%3==2)?127:100;
    }
    proj_trk_capture(&q,TRK_DRUM2);
    memset(m6,0,sizeof m6);
    proj_apply_trk(&p,TRK_DRUM2,&q);
    for(unsigned i=0;i<48;i++){
        assert(TDRUM2->p[i]==TP[i].max);
        assert(((uint8_t*)m6)[i]==((i%3==2)?127:100));
        q.p[i]=TP[i].min;
    }
    q.engine=0;
    proj_apply_trk(&p,TRK_DRUM2,&q);
    for(unsigned i=0;i<48;i++){
        assert(!((uint8_t*)m6)[i]);
        assert(TDRUM2->p[i]==TP[i].min);
    }
    puts("MIX10 control limits and V09 reset PASS");''')
