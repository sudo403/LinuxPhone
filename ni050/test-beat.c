// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "../oriole-safe-a2/lab/interactive/ni039/beat51.h"
int main(void) {
    const uint64_t ms = 1000000;
    unsigned missed=0;
    for(unsigned phase=0; phase<1000; phase++) {
        uint64_t next=0,last=0,last_old=0;
        struct publication51 p={0};
        for(uint64_t t=1000+phase; t<900000; t+=51) {
            uint64_t stamp=(t/1000)*1000;
            if(t>=next){
                if(last_old && stamp-last_old>1500)missed++;
                next=t+1000;
                last_old=stamp;
            }
            if(publish51(&p,t*ms,stamp*ms)){
                assert(!last || stamp-last==1000);
                assert(t-stamp<=999);
                last=stamp;
            }
        }
        assert(last==899000);
        // Worker stalls. No generated replacement or change to the 1.5 s gate.
        assert(publish51(&p,901000*ms,last*ms));
        assert(p.stamp==last*ms && p.sent-p.stamp>1500*ms);
    }
    assert(missed);
    printf("PASS 1000 phases x 898 s, old skipped=%u new skipped=0, stalled stamp retained\n",missed);
}
