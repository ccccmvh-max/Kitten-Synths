/* A-Z is a view over the same bank and user slots. */
static uint16_t az_order[NBANK+UP_SLOTS];
static uint32_t az_count,az_gen;
static uint8_t az_track,az_on[NPART];
static int az_active(void)
{
    uint32_t k=trk_index(TSEL);
    return k<NPART && az_on[k];
}
static const char *az_label(uint32_t id,char *buf)
{
    if(id<NBANK)return BANK[id].name;
    up_name(up_nth(id-NBANK),buf);
    return buf;
}
static uint8_t az_upper(uint8_t c){return c>='a'&&c<='z'?c-32:c;}
static int az_less(uint32_t a,uint32_t b)
{
    char x[24]={0},y[24]={0};
    const char *u=az_label(a,x),*v=az_label(b,y);
    while(*u && az_upper(*u)==az_upper(*v)){u++;v++;}
    return az_upper(*u)<az_upper(*v);
}
static void az_build(void)
{
    uint32_t k=trk_index(TSEL),i,j;
    if(az_count && az_track==k && az_gen==up_gen)return;
    if(!bank_ready)bank_resolve();
    az_count=0;az_track=k;az_gen=up_gen;
    uint32_t end=browse_count()+up_count();
    for(i=0;i<end;i++){
        uint32_t id=browse_legacy(i),lo=0,hi=az_count;
        while(lo<hi){
            uint32_t mid=(lo+hi)/2;
            if(az_less(id,az_order[mid]))hi=mid;else lo=mid+1;
        }
        for(j=az_count;j>lo;j--)az_order[j]=az_order[j-1];
        az_order[lo]=id;az_count++;
    }
}
