#pragma once
#include <sys/ioctl.h>
static inline int windows392(struct stream*w){
 if(w->windows>=96)return 0;
 int fd=open(UX32 "windows392",O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return 0;
 struct stat st;long long v[23];
 int ok=!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_size>0&&
   st.st_size<=(off_t)(96*sizeof v)&&st.st_size%sizeof v==0&&
   pread(fd,v,sizeof v,w->windows*sizeof v)==sizeof v&&v[0]==w->windows;
 close(fd);if(!ok)return 0;
 int n=snprintf(w->data,sizeof w->data,"W392");
 for(int j=0;j<23;j++)n+=snprintf(w->data+n,sizeof w->data-n," %lld",v[j]);
 w->data[n++]='\n';w->windows++;return n;
}
