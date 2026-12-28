#include "export52.h"
#include <assert.h>
int main(void){
    char raw[1024],dst[128];
    char bad[]="12,42,100,-;NI050 COMPLETE\n",bad2[]="6,1,2,-;NI050 MODEL 0 private@data\n";
    assert(!record52(dst,sizeof dst,bad));
    assert(!record52(dst,sizeof dst,bad2));
    while(fgets(raw+10,sizeof raw-10,stdin)){
        memcpy(raw,"6,1,100,-;",10);
        raw[strcspn(raw,"\r")]=0;
        if(record52(dst,sizeof dst,raw)) fputs(dst,stdout);
    }
}
