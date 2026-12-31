// SPDX-License-Identifier: GPL-3.0-or-later
// Private configuration for a fixed, vendor-defined game peripheral.
// The parent controls only the temporary gadget it created. The user data and
// USB requests are read by a separate worker after all privileges are dropped.
#include <linux/usb/functionfs.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/ioctl.h>
static void pump(void);
static int work_created=0,config_created=0;
static int cfg=-1,created=0,mounted_fs=0,bound=0,config_mount=0,fd_speed=-1;
static char udcname[256],profile_name[64],function_name[80],linkname[112];
static char usb_work[]="/run/portal-function.XXXXXX",config_work[]="/run/portal-config.XXXXXX";
static char cfg_root[180],cfg_path[256];
static volatile sig_atomic_t caught_signal=0;
static void handle_stop(int sig){(void)sig;caught_signal=1;}
static int write_attr(const char *rel,const char *v){
    int f=openat(cfg,rel,O_WRONLY|O_NOFOLLOW|O_CLOEXEC);
    if(f<0)return -1;
    const size_t n=strlen(v);
    ssize_t m=write(f,v,n);
    int err=errno;close(f);
    if(m<0){errno=err;return -1;}
    if((size_t)m!=n){errno=EIO;return -1;}
    return 0;
}
static void release_endpoints(void){
    if(input>=0){close(input);input=-1;}
    if(output>=0){close(output);output=-1;}
    if(ep0>=0){close(ep0);ep0=-1;}
    if(fd_speed>=0){close(fd_speed);fd_speed=-1;}
}
static int cleanup_usb(void){
    int bad=0;
    if(cfg>=0 && bound){
        if(write_attr("UDC","\n")<0 && errno!=ENODEV && errno!=EINVAL)bad=1;
        bound=0;
    }
    release_endpoints();
    if(mounted_fs && umount2(usb_work,MNT_DETACH)<0)bad=1;
    if(work_created && rmdir(usb_work)<0)bad=1;
    if(cfg>=0){
        if(linkname[0])unlinkat(cfg,linkname,0);
        unlinkat(cfg,"configs/c.1",AT_REMOVEDIR);
        if(function_name[0]){
            for(int i=0;i<30;i++){
                if(unlinkat(cfg,function_name,AT_REMOVEDIR)==0 || errno==ENOENT)break;
                if(errno!=EBUSY)break;
                usleep(10000);
            }
        }
        unlinkat(cfg,"strings/0x409",AT_REMOVEDIR);close(cfg);cfg=-1;
    }
    if(created && rmdir(cfg_path)<0)bad=1;
    if(config_mount && umount2(config_work,MNT_DETACH)<0)bad=1;
    if(config_created && rmdir(config_work)<0)bad=1;
    return bad;
}
static _Noreturn void lifecycle_error(const char*op){
    int e=errno;int bad=cleanup_usb();errno=e;if(bad)event("cleanup pending");
    fail(op);
}
static int load_composite(void){
    // Use only the system's standard Linux USB composite module.
    const char*mp="/usr/bin/modprobe";
    if(access(mp,X_OK))mp="/sbin/modprobe";
    if(access(mp,X_OK))return -1;
    pid_t pid=fork();if(pid<0)return -1;
    if(pid==0){
        close(0);close(1);
        char *const av[]={(char *)"modprobe",(char *)"libcomposite",NULL};
        char *const ev[]={(char *)"PATH=/usr/bin:/usr/sbin:/bin:/sbin",NULL};
        execve(mp,av,ev);_exit(127);
    }
    int rc;pid_t r;do{r=waitpid(pid,&rc,0);}while(r<0&&errno==EINTR);
    return (r==pid && WIFEXITED(rc) && !WEXITSTATUS(rc))?0:-1;
}
static void bind_ffs(void){
    check_udc();
    if(geteuid()!=0){errno=EPERM;fail("permission");}
    struct sigaction sa={0};sa.sa_handler=handle_stop;sigemptyset(&sa.sa_mask);
    sigaction(SIGTERM,&sa,NULL);sigaction(SIGINT,&sa,NULL);sigaction(SIGHUP,&sa,NULL);
    int d=open("/sys/class/udc",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if(d<0 || one_entry(d,udcname,sizeof udcname)!=1)fail("no-udc");
    char speed_path[300];
    snprintf(speed_path,sizeof speed_path,"%s/current_speed",udcname);
    fd_speed=openat(d,speed_path,O_RDONLY|O_CLOEXEC);close(d);
    const char *standard="/sys/kernel/config/usb_gadget";
    snprintf(cfg_root,sizeof cfg_root,"%s",standard);
    if(access(standard,F_OK)!=0){
        if(access("/sys/module/libcomposite",F_OK)!=0 && load_composite()<0)lifecycle_error("libcomposite");
        if(access(standard,F_OK)!=0){
            if(!mkdtemp(config_work))lifecycle_error("runtime");
            config_created=1;
            if(mount("none",config_work,"configfs",MS_NOSUID|MS_NOEXEC|MS_NODEV,NULL)<0)lifecycle_error("configfs");
            config_mount=1;
            snprintf(cfg_root,sizeof cfg_root,"%s/usb_gadget",config_work);
        }
    }
    if(!mkdtemp(usb_work))lifecycle_error("runtime");
    work_created=1;
    snprintf(profile_name,sizeof profile_name,"pl%s",usb_work+strlen(usb_work)-6);
    snprintf(function_name,sizeof function_name,"functions/ffs.%s",profile_name);
    snprintf(linkname,sizeof linkname,"configs/c.1/ffs.%s",profile_name);
    snprintf(cfg_path,sizeof cfg_path,"%s/%s",cfg_root,profile_name);
    if(mkdir(cfg_path,0700)<0)lifecycle_error("configfs");
    created=1;
    cfg=open(cfg_path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(cfg<0)lifecycle_error("configfs");
    if(write_attr("idVendor","0x1430") ||write_attr("idProduct","0x0150")||
       write_attr("bcdUSB","0x0200") ||write_attr("bcdDevice","0x0100") ||
       write_attr("max_speed","full-speed"))lifecycle_error("usb-profile");
    if(mkdirat(cfg,"strings/0x409",0700) ||
       write_attr("strings/0x409/manufacturer","Activision")||
       write_attr("strings/0x409/product","Spyro Porta"))lifecycle_error("usb-strings");
    if(mkdirat(cfg,"configs/c.1",0700)||write_attr("configs/c.1/bmAttributes","0x80")||
       write_attr("configs/c.1/MaxPower","500"))lifecycle_error("usb-config");
    if(mkdirat(cfg,function_name,0700))lifecycle_error("usb-function");
    char target[384];snprintf(target,sizeof target,"%s/%s",cfg_path,function_name);
    if(symlinkat(target,cfg,linkname))lifecycle_error("function-link");
    if(mount(profile_name,usb_work,"functionfs",MS_NOEXEC|MS_NOSUID|MS_NODEV,NULL)<0)lifecycle_error("functionfs");
    mounted_fs=1;
    d=open(usb_work,O_DIRECTORY|O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(d<0)lifecycle_error("directory");
    ep0=openat(d,"ep0",O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    if(ep0<0)lifecycle_error("ep0");
    static const uint8_t ds[]={
        3,0,0,0, 48,0,0,0, FUNCTIONFS_HAS_FS_DESC,0,0,0, 4,0,0,0,
        9,4,0,0,2,3,0,0,0,HID_DESC,EP_DESC(0x81,1),EP_DESC(0x02,1)
    };
    static const uint32_t strings[]={FUNCTIONFS_STRINGS_MAGIC,16,0,0};
    _Static_assert(sizeof ds==48,"bad HID function descriptor");
    if(write(ep0,ds,sizeof ds)!=sizeof ds)lifecycle_error("function-descriptors");
    if(write(ep0,strings,sizeof strings)!=sizeof strings)lifecycle_error("function-strings");
    input=openat(d,"ep1",O_RDWR|O_NOFOLLOW|O_CLOEXEC);
    output=openat(d,"ep2",O_RDWR|O_NOFOLLOW|O_CLOEXEC);
    close(d);
    if(input<0||output<0)lifecycle_error("endpoints");
    if(caught_signal){errno=EINTR;lifecycle_error("stopped");}
    if(write_attr("UDC",udcname)<0)lifecycle_error("bind");
    bound=1;
}
static _Noreturn void launch_ffs(void){
    bind_ffs();
    pid_t parent=getpid(),worker=fork();
    if(worker<0)lifecycle_error("worker");
    if(!worker){
        signal(SIGINT,SIG_DFL);signal(SIGTERM,SIG_DFL);signal(SIGHUP,SIG_DFL);
        close(cfg);cfg=-1;
        if(setgroups(0,NULL)||setresgid(65534,65534,65534)||setresuid(65534,65534,65534)||
           prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||geteuid()!=65534||getegid()!=65534)fail("drop-privileges");
        if(prctl(PR_SET_DUMPABLE,0,0,0,0) || prctl(PR_SET_PDEATHSIG,SIGTERM))fail("privacy");
        if(getppid()!=parent)_exit(0);
        event("ready");pump();_exit(0);
    }
    close(STDIN_FILENO);
    release_endpoints();
    int status=0;
    for(;;){
        if(caught_signal)kill(worker,SIGTERM);
        pid_t r=waitpid(worker,&status,0);
        if(r==worker)break;
        if(r<0&&errno!=EINTR)lifecycle_error("wait");
    }
    if(cleanup_usb())fail("cleanup");
    _exit(WIFEXITED(status)?WEXITSTATUS(status):70);
}
