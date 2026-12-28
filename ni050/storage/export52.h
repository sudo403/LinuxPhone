// SPDX-License-Identifier: GPL-2.0-only
// Restricted storage build only. No kmsg text other than the kernel probe protocol.
#ifndef NI52_EXPORT
#define NI52_EXPORT
#include <string.h>
#include <stddef.h>
#include <stdio.h>
static int record52(char *dst, size_t size, char *kmsg)
{
    if (kmsg[0]<'0' || kmsg[0]>'7' || kmsg[1]!=',')return 0;
    char *p = strchr(kmsg,';');
    if (!p) return 0;
    ++p;
    p[strcspn(p,"\n")]=0;
    const char *failure="NI050 BLOCKED UFS qualification pending";
    if (strstr(p,failure))p=(char *)failure;
    if (strstr(p,"NI052 STOP handoff"))p="NI052 STOP handoff";
    static const char *const prefixes[] = {
        "NI050 ALLOW ","NI050 DENY ","NI050 BLOCKED ","NI050 STOP ",
        "NI050 UFS ","NI050 GEOMETRY ","NI050 LU ","NI050 MODEL ",
        "NI050 GPT ","NI050 PART ","NI050 END ","NI050 INVALID ","NI052 STOP ",
        "NI052 UA power-on LU ","NI052 READ failed "
    };
    int ok=!strcmp(p,"NI050 COMPLETE");
    for(size_t i=0;i<sizeof prefixes/sizeof *prefixes;i++)
        if(!strncmp(p,prefixes[i],strlen(prefixes[i]))) ok=1;
    if(!ok || strlen(p)>119 || p[strspn(p,"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz _-")])
        return 0;
    int n=snprintf(dst,size,"%s\n",p);
    return n>0 && (size_t)n<size?n:0;
}
#ifdef STORAGE_ONLY
static void export52(int fd)
{
    static char memory[49152], raw[8192];
    static size_t used;
    static int reader=-1, ticks;
    if(reader<0)reader=open("/dev/kmsg",O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(reader<0)return;
    for(int i=0;i<512;i++){
        ssize_t n=read(reader,raw,sizeof raw-1);
        if(n<0 && errno==EAGAIN)break;
        if(n<=0 || sizeof memory-used<128){used=0;close(reader);reader=-1;return;}
        raw[n]=0;
        used+=(size_t)record52(memory+used,sizeof memory-used,raw);
    }
    if(!used || (++ticks%8)!=0)return;
    // Loss of USB can only truncate a frame. Accept a complete frame or none.
    const char start[]="\nUFS52 BEGIN\n", end[]="UFS52 END\n";
    if(write(fd,start,sizeof start-1)==sizeof start-1 &&
       write(fd,memory,used)==(ssize_t)used)
        (void)write(fd,end,sizeof end-1);
}
#endif
#endif
