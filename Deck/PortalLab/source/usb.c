// SPDX-License-Identifier: GPL-3.0-or-later
// Portal Lab. One fixed vendor-defined HID interface. No keyboard, storage or network.
// The kernel tears the device down when ep0 closes. Nothing is enabled at boot.
#define _GNU_SOURCE
#include "portal.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <stdarg.h>
#include <unistd.h>
#include <dirent.h>
#include <grp.h>
#include <time.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/mount.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <pthread.h>
#include <linux/usb/gadgetfs.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error This build requires a little-endian Linux target.
#endif
#define SIGNATURE 0x30,0x14,0x50,0x01
// Interoperability data from the published non-Xbox Traptanium capture.
// Alexander Shaffer, skylanders-portal-emulator, pico/src/UsbDescriptors.cpp, GPLv3+.
static const uint8_t report_desc[]={
    0x06,0x00,0xff,0x09,1,0xa1,1,0x19,1,0x29,0x40,0x15,0,0x26,0xff,0,
    0x75,8,0x95,32,0x81,0,0x19,1,0x29,0xff,0x91,0,0xc0
};
#define HID_DESC 9,0x21,0x11,1,0,1,0x22,sizeof(report_desc),0
#define EP_DESC(address,period) 7,5,address,3,64,0,period
#define CONFIG(period) 9,2,41,0,1,1,0,0x80,250, 9,4,0,0,2,3,0,0,0,HID_DESC,EP_DESC(0x81,period),EP_DESC(0x02,period)
// A single full-speed configuration asks the GadgetFS driver to negotiate
// at most 12 Mb/s. The high-speed modes keep the same fixed HID endpoints.
#define DEVICE_DESC 18,1,0,2,0,0,0,64,SIGNATURE,0,1,1,2,0,1
static const uint8_t fs_device[]={0,0,0,0,CONFIG(1),DEVICE_DESC};
static const uint8_t hs_device[]={0,0,0,0,CONFIG(1),CONFIG(1),DEVICE_DESC};
static const uint8_t previous_device[]={0,0,0,0,CONFIG(1),CONFIG(4),DEVICE_DESC};
static const uint8_t hid_desc[]={HID_DESC};
static const uint8_t fs_input[]={1,0,0,0,EP_DESC(0x81,1)};
static const uint8_t fs_output[]={1,0,0,0,EP_DESC(0x02,1)};
static const uint8_t hs_input[]={1,0,0,0,EP_DESC(0x81,1),EP_DESC(0x81,1)};
static const uint8_t hs_output[]={1,0,0,0,EP_DESC(0x02,1),EP_DESC(0x02,1)};
static const uint8_t previous_input[]={1,0,0,0,EP_DESC(0x81,1),EP_DESC(0x81,4)};
static const uint8_t previous_output[]={1,0,0,0,EP_DESC(0x02,1),EP_DESC(0x02,4)};
_Static_assert(sizeof(fs_device)==63 && sizeof(hs_device)==104 && sizeof(previous_device)==104,"bad USB length");
struct usb_profile {const uint8_t *device,*in,*out;size_t dl,el;};
#define USB_PROFILE(n) {n##_device,n##_input,n##_output,sizeof(n##_device),sizeof(n##_input)}
static const struct usb_profile choices[]={USB_PROFILE(fs),USB_PROFILE(hs),USB_PROFILE(previous)};
static const struct usb_profile*profile=&choices[0];
static int ep0=-1, input=-1, output=-1;
static struct portal state;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t available;
static void event(const char*fmt,...) {
    char line[1152];va_list ap;va_start(ap,fmt);
    int len=vsnprintf(line,sizeof line-1,fmt,ap);va_end(ap);
    if(len<=0 || len>=(int)sizeof line-1)_exit(71);
    line[len++]='\n';
    ssize_t r;do{r=write(STDOUT_FILENO,line,(size_t)len);}while(r<0&&errno==EINTR);
    if(r!=len)_exit(0);
}
// Copy a stable image from the live slot to the unprivileged picker.
// Each line fits under its input limit. Call under the same lock as W.
// There is no file access in this path. The parent never logs these lines.
static void capture(unsigned slot,const struct figure *f) {
    char part[1025];
    static const char digits[]="0123456789abcdef";
    for(unsigned half=0;half<2;half++){
        for(unsigned j=0;j<TAGLEN/2;j++){
            uint8_t v=f->bytes[half*(TAGLEN/2)+j];
            part[2*j]=digits[v>>4];part[2*j+1]=digits[v&15];
        }
        part[1024]=0;
        event("image%u %u %u %s",half,slot,f->writes,part);
    }
    memset(part,0,sizeof part);
}
static _Noreturn void fail(const char*what) {
    int err=errno;event("error %s %d",what,err);_exit(72);
}
static int one_entry(int dir,char *name,size_t n) {
    int count=0;
    DIR*d=fdopendir(dup(dir));if(!d)return -1;
    struct dirent*entry;
    while((entry=readdir(d))) {
        if(entry->d_name[0]=='.')continue;
        if(strlen(entry->d_name)>=n){closedir(d);errno=ENAMETOOLONG;return -1;}
        strcpy(name,entry->d_name);count++;
    }
    closedir(d);return count;
}
static void check_udc(void) {
    int dir=open("/sys/class/udc",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if(dir<0)fail("no-udc");
    char name[256]={0};
    int n=one_entry(dir,name,sizeof name);
    if(n!=1){errno=0;fail(n>1?"multiple-udcs":"no-udc");}
    int c=openat(dir,name,O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if(c<0)fail("udc-unavailable");
    int f=openat(c,"function",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(f>=0){
        char b[256];ssize_t z=read(f,b,sizeof b);close(f);
        for(ssize_t i=0;i<z;i++)if(b[i]>' '){errno=EBUSY;fail("busy");}
    }
    close(c);close(dir);
}
static int use_ffs=1;
#include "ffs.inc"
static int endpoint(int dir,const char*name,const char*alt) {
    int fd=openat(dir,name,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0&&errno==ENOENT)fd=openat(dir,alt,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    return fd;
}
static void open_usb(void) {
    check_udc();
    if(geteuid()!=0){errno=EPERM;fail("permission");}
    char tmp[]="/run/portal-lab.XXXXXX";
    if(!mkdtemp(tmp))fail("runtime");
    // All handles stay in this process. Immediately detach our own private mount.
    if(mount("gadgetfs",tmp,"gadgetfs",MS_NOSUID|MS_NOEXEC|MS_NODEV,NULL)<0){
        int e=errno;rmdir(tmp);errno=e;fail("gadgetfs");
    }
    int d=open(tmp,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(umount2(tmp,MNT_DETACH)<0)fail("unmount");
    if(rmdir(tmp)<0)fail("runtime");
    if(d<0)fail("directory");
    char node[256]={0};
    if(one_entry(d,node,sizeof node)!=1)fail("controller");
    ep0=openat(d,node,O_RDWR|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(ep0<0)fail("ep0");
    if(write(ep0,profile->device,profile->dl)!=(ssize_t)profile->dl)fail("register");
    input=endpoint(d,"ep1in","ep-bin");output=endpoint(d,"ep2out","ep-aout");
    close(d);
    if(input<0||output<0)fail("endpoints");
    // No figure IPC or userspace USB requests are read with administrator rights.
    if(setgroups(0,NULL)||setresgid(65534,65534,65534)||setresuid(65534,65534,65534)||
       prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||geteuid()!=65534||getegid()!=65534)fail("drop-privileges");
    if(prctl(PR_SET_DUMPABLE,0,0,0,0))fail("privacy");
    event("ready");
}
// Do not arm an interrupt-IN status before the host's first game requests.
// GadgetFS can hold that transfer until a host begins reading, even after a reset.
static int first_mode, announced, report_seen;
static unsigned since_model;
static unsigned control_events, in_events, other_events;
// Show USB progress without exposing the contents or identifiers of a figure.
// These counters have one writer or are protected by lock. A state change
// records the status that completed on the bus, not the next status in memory.
static unsigned total_query, total_write, ignored_query, out_frames, hid_frames;
static unsigned status_done, queries_done, writes_done, prev_slots, last_second;
static int prev_valid;
static unsigned query_info,write_info,write_miss;
static void counters(int force){
    struct timespec now;clock_gettime(CLOCK_MONOTONIC,&now);
    if(force || (unsigned)now.tv_sec!=last_second){
        last_second=(unsigned)now.tv_sec;
        event("stats %u %u %u %u %u %u %u %u %u",
          status_done,prev_slots,total_query,queries_done,total_write,writes_done,
          ignored_query,out_frames,hid_frames);
    }
}
static void completed(const uint8_t*r){
    if(r[0]!='S'&&r[0]!='Q'&&r[0]!='W')return;
    pthread_mutex_lock(&lock);
    int force=0;
    if(r[0]=='S'){
        unsigned slots=(unsigned)r[1]|((unsigned)r[2]<<8);
        force=!prev_valid||slots!=prev_slots;
        prev_slots=slots;prev_valid=1;status_done++;
    }else if(r[0]=='Q'){queries_done++;force=queries_done==1;}
    else if(r[0]=='W'){writes_done++;force=writes_done==1;}
    counters(force);
    pthread_mutex_unlock(&lock);
}
static void receive(const uint8_t*d,size_t n,int intr) {
    pthread_mutex_lock(&lock);
    // Some hosts supply a zero HID report ID. Keep the payload opaque.
    if(n==33 && !state.speaker && d[0]==0 && (d[1]=='R'||d[1]=='A'||d[1]=='S')){d++;n--;}
    // A report may come in a zero-filled endpoint-sized buffer. Accept only
    // unambiguous startup commands while the audio stream is disabled.
    if(n==64 && !state.speaker && (d[0]=='R'||d[0]=='A'||d[0]=='S')) {
        int ok=1;
        for(unsigned j=2;j<n;j++)if(d[j]){ok=0;break;}
        if(ok)n=2;
    }
    if(intr)out_frames++;else hid_frames++;
    const int accepted=portal_request(&state,d,n,intr,event);
    // Only the two addressing fields of fixed-length control commands.
    // No figure content or device identifiers reach the diagnostics.
    if(!intr&&((n==3&&d[0]=='Q')||(n==19&&d[0]=='W'))){
        unsigned *hits=d[0]=='Q'?&query_info:&write_info;
        if(!*hits || (!accepted && *hits<4)){
            ++*hits;
            event("address %c %02X %02X %s",d[0],(unsigned)d[1],(unsigned)d[2],
                  accepted?"ok":d[2]>=64?"block":state.count>=NREPLIES?"queue":"invalid");
        }
    }
    if(!intr && !accepted && n && d[0]=='W' && ++write_miss<=3)event("unhandled-write HID %u",(unsigned)n);
    if(accepted && d[0]=='Q')total_query++;
    if(accepted && d[0]=='W')total_write++;
    if(!accepted && n && d[0]=='Q' && (!intr || !state.speaker || n<32)){
        if(++ignored_query<=3)event("unhandled-query %s %u",intr?"OUT":"HID",(unsigned)n);
        counters(ignored_query==1);
    }
    if(accepted && d[0]=='R'){report_seen=1;since_model=0;}
    if(accepted && since_model<2 && (d[0]=='S'||d[0]=='A'))since_model++;
    if(accepted && n && (d[0]=='R'||d[0]=='A'||d[0]=='M'||d[0]=='S'||d[0]=='J'||d[0]=='C'||d[0]=='L'||d[0]=='V')) {
        if(control_events<12){
            control_events++;event("request %s %c %u",intr?"OUT":"HID",d[0],(unsigned)n);
        }
    } else if(!accepted && !state.speaker && other_events<3) {
        other_events++;event("skipped %s %u",intr?"OUT":"HID",(unsigned)n);
    }
    if(accepted && state.count)pthread_cond_signal(&available);
    pthread_mutex_unlock(&lock);
}
static int changing(void){
    for(unsigned i=0;i<NSLOTS;i++)if(state.slots[i].countdown)return 1;
    return 0;
}
static int allow_idle_status(void){
    if(first_mode==2 || changing())return 1;
    if(first_mode==1)return 0;
    return state.activated && (report_seen || since_model>=2);
}
static void*rx_thread(void*unused){
    (void)unused;
    for(;;){
        uint8_t msg[64];
        ssize_t z=read(output,msg,sizeof msg);
        if(z<0){if(errno==EINTR||errno==EAGAIN)continue;fail("interrupt-out");}
        if(z>0)receive(msg,(size_t)z,1);
    }
    return NULL;
}
// Keep one deadline across successive lighting replies. Resetting that timer
// after every J used to suppress all figure changes during a lighting stream.
static void*tx_thread(void*unused){
    (void)unused;
    struct timespec deadline={0,0};
    int armed=0;
    for(;;){
        uint8_t report[WIDTH];
        pthread_mutex_lock(&lock);
        for(;;){
            int allow=allow_idle_status(),due=0;
            if(allow){
                struct timespec now;
                clock_gettime(CLOCK_MONOTONIC,&now);
                if(!armed){
                    deadline=now;deadline.tv_nsec+=20000000L;
                    if(deadline.tv_nsec>=1000000000L){deadline.tv_nsec-=1000000000L;deadline.tv_sec++;}
                    armed=1;
                }
                due=now.tv_sec>deadline.tv_sec||(now.tv_sec==deadline.tv_sec&&now.tv_nsec>=deadline.tv_nsec);
            }else armed=0;
            // Deliver a due change even with a queue of pending LED replies.
            // Retain every J. Never reorder R, A, M, Q or W at the queue head.
            if(due&&state.count&&changing()&&state.replies[state.front][0]=='J'){
                portal_advance(&state,report,event);break;
            }
            if(state.count||due){portal_next(&state,report,event);break;}
            int rc=armed?pthread_cond_timedwait(&available,&lock,&deadline):pthread_cond_wait(&available,&lock);
            if(rc&&rc!=ETIMEDOUT){errno=rc;fail("wait-status");}
        }
        if(report[0]=='S'||report[0]=='R')armed=0;
        pthread_mutex_unlock(&lock);
        ssize_t n;do{n=write(input,report,sizeof report);}while(n<0&&errno==EINTR);
        if(n!=(ssize_t)sizeof report)fail("interrupt-in");
        completed(report);
        if(report[0]=='R'||report[0]=='A'||report[0]=='M'||report[0]=='J'||report[0]=='S'){
            int first=!announced;
            static int first_status=1;
            if(first || (report[0]=='S' && first_status) || ((report[0]!='S')&&in_events<12)){
                if(report[0]=='S')first_status=0;
                in_events++;event("sent %c",report[0]);announced=1;
            }
        }
    }
    return NULL;
}
static int configured;
static void configure(void) {
    if(configured)return;
    if(!use_ffs && write(input,profile->in,profile->el)!=(ssize_t)profile->el)fail("enable-in");
    if(!use_ffs && write(output,profile->out,profile->el)!=(ssize_t)profile->el)fail("enable-out");
    pthread_t rx,tx;
    if(pthread_create(&rx,NULL,rx_thread,NULL)||pthread_create(&tx,NULL,tx_thread,NULL))fail("threads");
    configured=1;event("configured");
}
static void answer(const struct usb_ctrlrequest*c){
    uint8_t ty=c->bRequestType,req=c->bRequest;
    unsigned len=c->wLength,val=c->wValue,index=c->wIndex;
    uint8_t tmp[512]={0};
    static uint8_t idle=0,protocol=1;
    // Keep only setup metadata. Do not copy any audio or figure data to the trace.
    static unsigned seen_setup;
    if(seen_setup<24) {
        seen_setup++;event("setup %02X %u %u %u %u",ty,req,val,index,len);
    }
    if(ty&0x80) {
        size_t n=0;
        if(ty==0x80&&req==6&&(val>>8)==3) {
            unsigned id=val&255;
            if(id==0){tmp[0]=4;tmp[1]=3;tmp[2]=9;tmp[3]=4;n=4;}
            else if(id==1||id==2){
                const char*text=id==1?"Activision":"Spyro Porta";
                n=2+2*strlen(text);tmp[0]=(uint8_t)n;tmp[1]=3;
                for(size_t j=0;text[j];j++)tmp[2+2*j]=(uint8_t)text[j];
            }
        } else if(ty==0x81&&req==6&&!index&&val==0x2200) {
            n=sizeof report_desc;memcpy(tmp,report_desc,n);
        } else if(ty==0x81&&req==6&&!index&&val==0x2100) {
            n=sizeof hid_desc;memcpy(tmp,hid_desc,n);
        } else if(ty==0x81&&req==10&&!index) n=1;
        else if((ty==0x80||ty==0x81||ty==0x82)&&req==0)n=2;
        else if(ty==0xa1&&req==1&&!index){
            pthread_mutex_lock(&lock);portal_status(&state,tmp);pthread_mutex_unlock(&lock);n=WIDTH;
        }else if(ty==0xa1&&req==2&&!index){n=1;tmp[0]=idle;}
        else if(ty==0xa1&&req==3&&!index){n=1;tmp[0]=protocol;}
        if(!n){(void)read(ep0,tmp,0);return;} // unsupported device-to-host setup
        if(n>len)n=len;
        if(write(ep0,tmp,n)<0&&errno!=EIDRM&&errno!=ECANCELED&&errno!=EL2HLT)fail("control-in");
    }else{
        if(!len) {
            int stop=0;
            if(ty==0&&req==9) {
                if(val==1)configure();else if(val==0&&configured)stop=1;
            }else if(ty==0x21&&req==10&&!index)idle=(uint8_t)(val>>8);
            else if(ty==0x21&&req==11&&!index)protocol=(uint8_t)val;
            else if(!(ty==1&&req==11&&val==0&&!index)&&!(ty==2&&req==1&&val==0)){
                (void)write(ep0,tmp,0);return;
            }
            if(read(ep0,tmp,0)<0&&errno!=EIDRM&&errno!=ECANCELED)fail("ack");
            if(stop){event("disconnected");_exit(0);}
        }else{
            ssize_t n=read(ep0,tmp,len>sizeof tmp?sizeof tmp:len);
            if(n<0&&(errno==EIDRM||errno==ECANCELED||errno==EINTR))return;
            if(n<0)fail("control-out");
            if(ty==0x21&&req==9&&!index&&n>0&&n<=64)receive(tmp,(size_t)n,0);
        }
    }
}
static void usb_event(const struct usb_gadgetfs_event*e) {
    switch(e->type){
    case GADGETFS_CONNECT:event("attached %u",(unsigned)e->u.speed);break;
    case GADGETFS_SETUP:answer(&e->u.setup);break;
    case GADGETFS_DISCONNECT:if(configured){event("disconnected");_exit(0);}break;
    default:break;
    }
}
static void function_event(const struct usb_functionfs_event*e) {
    switch(e->type){
    case FUNCTIONFS_ENABLE:{
        char speed[40]={0};
        if(fd_speed>=0){ssize_t n=pread(fd_speed,speed,sizeof speed-1,0);if(n<1)speed[0]=0;}
        unsigned code=strstr(speed,"full-speed")?2u:strstr(speed,"high-speed")?3u:0u;
        event("attached %u",code);
        event("setup 00 9 1 0 0");
        // REVMAP can return the kernel's unassigned marker (FF). Request
        // actual endpoint descriptors and display only valid USB addresses.
        struct usb_endpoint_descriptor in={0},out={0};
        if(!ioctl(input,FUNCTIONFS_ENDPOINT_DESC,&in)&&!ioctl(output,FUNCTIONFS_ENDPOINT_DESC,&out)){
            unsigned a=in.bEndpointAddress,b=out.bEndpointAddress;
            if(a>0x80&&a<=0x8f&&b>0&&b<=15)event("endpoints %02X %02X",a,b);
        }
        configure();break;
    }
    case FUNCTIONFS_SETUP: {
        struct usb_ctrlrequest setup;
        memcpy(&setup,&e->u.setup,sizeof setup);
        answer(&setup);break;
    }
    case FUNCTIONFS_DISABLE:case FUNCTIONFS_UNBIND:
        if(configured){event("disconnected");_exit(0);}break;
    default:break;
    }
}
static void pump(void){
    // Calling read once switches GadgetFS to userspace SETUP delivery.
    struct usb_gadgetfs_event e;
    ssize_t n;
    if(!use_ffs){
        n=read(ep0,&e,sizeof e);
        if(fcntl(ep0,F_SETFL,0)<0)fail("blocking");
        if(n==(ssize_t)sizeof e)usb_event(&e);
    }
    struct pollfd fds[2]={{ep0,POLLIN,0},{STDIN_FILENO,POLLIN,0}};
    uint8_t buf[TAGLEN+2];size_t used=0,need=2;
    for(;;){
        int r=poll(fds,2,-1);
        if(r<0){if(errno==EINTR)continue;fail("poll");}
        if(fds[1].revents&(POLLHUP|POLLERR|POLLNVAL))return;
        if(fds[0].revents&POLLIN){
            if(use_ffs){
                struct usb_functionfs_event fe;
                n=read(ep0,&fe,sizeof fe);
                if(n==(ssize_t)sizeof fe)function_event(&fe);
                else if(n<0&&errno!=EINTR&&errno!=ECANCELED&&errno!=EIDRM)fail("events");
            }else{
                n=read(ep0,&e,sizeof e);
                if(n==(ssize_t)sizeof e)usb_event(&e);
                else if(n<0&&errno!=EIDRM&&errno!=EINTR&&errno!=ECANCELED)fail("events");
            }
        }else if(fds[0].revents&(POLLERR|POLLNVAL))fail("connection");
        if(fds[1].revents&POLLIN){
            n=read(STDIN_FILENO,buf+used,need-used);
            if(n<0&&errno==EINTR)continue;
            if(n<=0)return;
            used+=(size_t)n;
            if(used<need)continue;
            if(buf[0]=='X')return;
            if(buf[0]=='P'&&used==2){need=sizeof buf;continue;}
            if(buf[0]=='E'&&used==2){need=6;continue;}
            unsigned slot=buf[1];
            if(slot>=NSLOTS||(buf[0]!='P'&&buf[0]!='D'&&buf[0]!='F'&&buf[0]!='E')){errno=EINVAL;fail("protocol");}
            pthread_mutex_lock(&lock);
            struct figure *f=&state.slots[slot];
            if(buf[0]=='F'){
                if(f->state&1)capture(slot,f);
                else event("busy %u",slot);
            }else{
                uint32_t serial=0;
                if(buf[0]=='E')memcpy(&serial,buf+2,sizeof serial);
                if(buf[0]=='E'&&serial!=f->writes)event("newer %u",slot);
                else {
                    int ok=buf[0]=='P'?put_tag(&state,slot,buf+2,event):take_tag(&state,slot,event);
                    if(!ok)event("busy %u",slot);else pthread_cond_signal(&available);
                }
            }
            pthread_mutex_unlock(&lock);
            memset(buf,0,sizeof buf);need=2;used=0;
        }
    }
}
int main(int argc,char**argv){
    if(argc==2&&!strcmp(argv[1],"--check")){
        check_udc();event("controller-found");return 0;
    }
    if(argc>=3 && !strcmp(argv[argc-1],"--classic")){use_ffs=0;argc--;}
    if(argc>=3 && !strcmp(argv[argc-1],"--high")){use_ffs=0;profile=&choices[1];argc--;}
    else if(argc>=3 && !strcmp(argv[argc-1],"--previous")){use_ffs=0;profile=&choices[2];argc--;}
    if(argc==3 && !strcmp(argv[2],"--changes"))first_mode=1;
    else if(argc==3 && !strcmp(argv[2],"--continuous"))first_mode=2;
    else if(argc!=2)return 64;
    if((strcmp(argv[1],"--serve")&&strcmp(argv[1],"--alternate"))||isatty(0)||isatty(1)){
        fputs("Use the Portal Lab launcher to start the USB device.\n",stderr);return 64;
    }
    pthread_condattr_t attr;
    int pr=pthread_condattr_init(&attr);
    if(!pr)pr=pthread_condattr_setclock(&attr,CLOCK_MONOTONIC);
    if(!pr)pr=pthread_cond_init(&available,&attr);
    if(pr){errno=pr;fail("timer");}
    pthread_condattr_destroy(&attr);
    signal(SIGPIPE,SIG_IGN);
    umask(077);
    portal_init(&state,!strcmp(argv[1],"--alternate")?0x1b:0x18);
    if(use_ffs)launch_ffs();
    open_usb();pump();_exit(0);
}
