/* Main loop only. Store differences from the original in volatile memory.
 * Header: two-byte track + bank ID, number of changes, OWN flag.
 * A change is one parameter index and its complete signed 16-bit value. */
static uint8_t edits[5120] __attribute__((section(".lowram"),aligned(4)));
static uint32_t edits_used;
static int16_t ed_base[P_COUNT], ed_now[P_COUNT];
static void session_user_base(uint32_t k,int16_t *p);
static uint32_t session_len(uint32_t at)
{
    return 4u+3u*edits[at+2]+(edits[at+3]?FG_SIZE:0);
}
static uint32_t session_id(track_t *t)
{
    uint32_t u=user_of(t), id=NBANK+u;
    if(u==UP_SLOTS) {
        if(!bank_ready) bank_resolve();
        for(id=0;id<NBANK;id++)
            if(BANK[id].e==t->eng_req && bank_pi[id]==t->preset)break;
        if(id==NBANK)return 0xffffu;
    }
    return trk_index(t)*512u+id;
}
static uint32_t session_find(uint32_t id)
{
    uint32_t at=0;
    while(at<edits_used && (edits[at]+256u*edits[at+1])!=id) at+=session_len(at);
    return at;
}
static int session_field(uint32_t i)
{
    return !param_kept(i) && !arp_param(i);
}
static int session_leave(track_t *t)
{
    uint32_t id=session_id(t),i,n=0,at,old,bytes,own,k=trk_index(t);
    if(k>=NPART || id==0xffffu)return 1;
    if(id%512u>=NBANK) session_user_base(id%512u-NBANK,ed_base);
    else session_factory(t,ed_base);
    fm1_irq_off();
    memcpy(ed_now,t->p,sizeof ed_now);
    for(i=0;i<t->lk_n && i<NLOCK;i++)
        if(t->lk_param[i]<P_COUNT && ed_now[t->lk_param[i]]==t->lk_set[i])
            ed_now[t->lk_param[i]]=t->lk_base[i];
    fm1_irq_on();
    own=t->eng_req==ENGI_MUUG && ed_now[P_E7]==FMINI_OWN;
    for(i=0;i<P_COUNT;i++)if(session_field(i)&&ed_now[i]!=ed_base[i])n++;
    at=session_find(id);
    old=at<edits_used?session_len(at):0;
    bytes=n||own?4u+n*3u+(own?FG_SIZE:0):0;
    if(edits_used-old+bytes>sizeof edits){ui_message("EDIT RAM FULL");return 0;}
    if(old){
        for(i=at+old;i<edits_used;i++)edits[i-old]=edits[i];
        edits_used-=old;
    }
    if(!bytes)return 1;
    uint8_t *p=edits+edits_used;
    *p++=id;*p++=id>>8;*p++=n;*p++=own;
    for(i=0;i<P_COUNT;i++)if(session_field(i)&&ed_now[i]!=ed_base[i]){
        *p++=i;*p++=(uint8_t)ed_now[i];*p++=(uint16_t)ed_now[i]>>8;
    }
    if(own)memcpy(p,fmini_patch[k],FG_SIZE);
    edits_used+=bytes;
    return 1;
}
static void session_enter(track_t *t)
{
    uint32_t at=session_find(session_id(t)),i;
    if(at>=edits_used)return;
    const uint8_t *p=edits+at+4;
    fm1_irq_off();
    for(i=0;i<edits[at+2];i++,p+=3)t->p[p[0]]=(int16_t)(p[1]+256u*p[2]);
    fm1_irq_on();
    if(edits[at+3] && t->eng_req==ENGI_MUUG) fmini_set_patch(trk_index(t),p);
    fm6_track_loaded(t);
    fmini_track_loaded(t);
    ui.force=1;
}
static void session_boot_reset(void)
{
    edits_used=0;
    for(uint32_t k=0;k<NPART;k++){
        track_t *t=&trk[k];
        uint32_t user=user_of(t);
        if(user<UP_SLOTS) {up_load_to(t,user);continue;}
        session_factory(t,ed_base);
        for(uint32_t i=0;i<P_COUNT;i++)if(session_field(i))t->p[i]=ed_base[i];
        fm6_track_loaded(t);
        fmini_track_loaded(t);
    }
}
