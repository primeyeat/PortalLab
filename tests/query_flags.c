// Synthetic control reports. Exercise all slots with and without upper flag bits.
#include "portal.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void silent(const char *msg,...){(void)msg;}
int main(void){
    struct portal p;
    uint8_t tag[1024]={0},resp[32],q[32]={0};
    portal_init(&p,0x18);
    for(unsigned i=0;i<16;i++){
        for(unsigned j=0;j<64;j++)memset(tag+16*j,(int)(i+j),16);
        assert(put_tag(&p,i,tag,silent));
    }
    for(unsigned f=0;f<16;f++)for(unsigned i=0;i<16;i++){
        q[0]='Q';q[1]=f*16+i;
        for(unsigned bl=0;bl<64;bl++){
            q[2]=bl;
            assert(portal_request(&p,q,3,0,silent));
            assert(portal_next(&p,resp,silent));
            assert(resp[0]=='Q'&&resp[1]==(0x10|i)&&resp[2]==bl);
            for(unsigned k=0;k<16;k++)assert(resp[3+k]==i+bl);
        }
        for(unsigned bl=64;bl<256;bl++){
            q[2]=bl;assert(!portal_request(&p,q,3,0,silent));
        }
    }
    for(unsigned f=0;f<16;f++)for(unsigned i=0;i<16;i++){
        uint8_t w[32]={'W',f*16+i,(i+f)%64};
        memset(w+3,0x33+i+f,16);
        assert(portal_request(&p,w,19,0,silent));
        assert(portal_next(&p,resp,silent));
        assert(resp[0]=='W'&&resp[1]==(0x10|i)&&resp[2]==w[2]);
        q[0]='Q';q[1]=i;q[2]=w[2];
        assert(portal_request(&p,q,3,0,silent));
        assert(portal_next(&p,resp,silent));
        assert(!memcmp(resp+3,w+3,16));
        assert(!portal_request(&p,w,18,0,silent));
        if(f>=2){
            assert(!portal_request(&p,w,19,1,silent));
            assert(portal_request(&p,w,32,0,silent));
            assert(portal_next(&p,resp,silent));
            assert(resp[0]=='W' && resp[1]==(0x10|i) && resp[2]==w[2]);
            w[25]=1;
            assert(!portal_request(&p,w,32,0,silent));
            w[25]=0;
        }
        w[2]=64;assert(!portal_request(&p,w,19,0,silent));
    }
    puts("PASS 256 synthetic control writes and readbacks, rejected incomplete or out-of-range commands");
    assert(!p.count);
    puts("PASS 16,384 synthetic reads and 49,152 invalid block rejections");
}
