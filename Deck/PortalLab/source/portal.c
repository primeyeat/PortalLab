// SPDX-License-Identifier: GPL-3.0-or-later
// Independent peripheral implementation. Figure images are opaque 64 x 16-byte stores.
#include "portal.h"
#include <string.h>
enum { EMPTY, PRESENT, DEPARTING, ARRIVING };
void portal_init(struct portal*p,uint8_t id) {
    memset(p,0,sizeof *p);
    p->version=id;
}
int put_tag(struct portal*p,unsigned i,const uint8_t*d,notice_fn log) {
    if(i>=NSLOTS||p->slots[i].state!=EMPTY||p->slots[i].countdown) return 0;
    struct figure *s=&p->slots[i];
    memcpy(s->bytes,d,TAGLEN);
    s->state=ARRIVING;
    s->countdown=2;
    s->read_announced=0;
    log("added %u",i);
    return 1;
}
int take_tag(struct portal*p,unsigned i,notice_fn log) {
    if(i>=NSLOTS) return 0;
    struct figure *s=&p->slots[i];
    if(!(s->state&1))return 0;
    memset(s,0,sizeof *s);
    s->state=DEPARTING;
    s->countdown=2;
    log("leaving %u",i);
    return 1;
}
void portal_status(const struct portal*p,uint8_t*out){
    memset(out,0,WIDTH);out[0]='S';
    for(unsigned i=0;i<NSLOTS;i++)out[1+(i>>2)]|=(uint8_t)(p->slots[i].state<<((i&3)*2));
    out[5]=p->tick;out[6]=1;
}
void portal_advance(struct portal*p,uint8_t*out,notice_fn log){
    portal_status(p,out);p->tick++;
    for(unsigned i=0;i<NSLOTS;i++){
        struct figure *s=&p->slots[i];
        if(s->countdown&&!--s->countdown){
            if(s->state==DEPARTING){s->state=EMPTY;s->countdown=3;}
            else if(s->state==EMPTY)log("empty %u",i);
            else if(s->state==ARRIVING){
                // Advertise the stable state after the arrival flag, even in change-only mode.
                s->state=PRESENT;s->countdown=2;
            }
        }
    }
}
int portal_next(struct portal*p,uint8_t*out,notice_fn log){
    if(!p->count){portal_advance(p,out,log);return 0;}
    memcpy(out,p->replies[p->front],WIDTH);
    p->front=(p->front+1)%NREPLIES;--p->count;
    return 1;
}
static int padded(const uint8_t*d,size_t n,size_t min){
    if(n==min)return 1;
    if(n<min||n>WIDTH)return 0;
    for(size_t i=min;i<n;i++)if(d[i])return 0;
    return 1;
}
int portal_request(struct portal*p,const uint8_t*d,size_t n,int interrupt,notice_fn log){
    if(!d||!n||n>WIDTH)return 0; // 64-byte portal audio is intentionally silent.
    uint8_t op=d[0];
    unsigned min=1;
    switch(op){
    case 'Q':min=3;break;
    case 'W':min=19;break;
    case 'M':case 'A':min=2;break;
    case 'R':case 'S':case 'J':break;
    case 'C':case 'L':case 'V':return 1;
    default:return 0;
    }
    if(n<min)return 0;
    // Ignore sound samples that happen to start with a command byte.
    if(interrupt && n==WIDTH && p->speaker && op!='J' && !padded(d,n,min))return 0;
    if((op=='Q'||op=='W')&&d[2]>=64)return 0;
    // Keep endpoint audio and ambiguous requests out of figure storage.
    // HID control writes with explicit zero padding use the same low slot bits.
    if((op=='Q'||op=='W')&&(d[1]&0xe0)&&(interrupt||(n!=min && !(op=='W' && n==WIDTH && padded(d,n,min)))))return 0;
    if(interrupt && op=='W' && n!=19 && !padded(d,n,19))return 0;
    if(op=='R'){
        p->front=p->count=p->tick=p->activated=p->speaker=0;
        log("reset %s",interrupt?"interrupt":"control");
    }
    if(p->count>=NREPLIES)return 0;
    uint8_t*r=p->replies[(p->front+p->count)%NREPLIES];
    memset(r,0,WIDTH);r[0]=op;
    switch(op){
    case 'R':r[1]=2;r[2]=p->version;break;
    case 'A':
        p->activated=(d[1]!=0);
        r[1]=d[1];r[2]=0xff;r[3]=0x77;
        if(p->activated)for(unsigned i=0;i<NSLOTS;i++)if(p->slots[i].state&1){
            p->slots[i].state=ARRIVING;p->slots[i].countdown=2;p->slots[i].read_announced=0;
        }
        log("active %u",p->activated);break;
    case 'M':p->speaker=(d[1]!=0);r[1]=d[1];r[3]=0x19;break;
    case 'S':portal_advance(p,r,log);break;
    case 'J':break;
    case 'Q':case 'W':{
        unsigned slot=d[1]&15u,block=d[2];
        struct figure*s=&p->slots[slot];r[1]=(uint8_t)slot;r[2]=d[2];
        if(!(s->state&1))break;
        r[1]|=0x10;
        uint8_t*b=s->bytes+16*block;
        if(op=='Q'){
            memcpy(r+3,b,16);
            if(!s->read_announced){s->read_announced=1;log("read %u",slot);}
        }else{
            static const char digits[]="0123456789abcdef";
            char hex[33];memcpy(b,d+3,16);s->writes++;
            for(unsigned k=0;k<16;k++){hex[2*k]=digits[b[k]>>4];hex[2*k+1]=digits[b[k]&15];}
            hex[32]=0;log("change %u %u %s",slot,block,hex);
        }
        break;
    }
    }
    ++p->count;return 1;
}
