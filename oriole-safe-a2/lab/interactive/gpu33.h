#pragma once
#include <stdint.h>
#define FRAME33 (256u*256u*4u)
#define BLOCK33 4096u
#define STEPS33 24
#define ROOT33_GPU "/run/nura/ux/g33"
struct record33 {
 int64_t test,stage,frame,code,fbo,format,checker0,checker_crc,egl,gl,
 jobs0,jobs1,busy0,busy1,mhz,soc,batt,limited,admit,
 x,y,expected,actual,channel,diff,mismatches,maxdiff,inside,background,
 slot,crc,elapsed_us,fbo_index;
};
_Static_assert(sizeof(struct record33)==33*8,"wire schema");
static inline uint32_t crc33(const void*data,unsigned len){
 const unsigned char*p=data;
 uint32_t c=~0u;
 for(unsigned i=0;i<len;i++){
  c^=p[i];
  for(int j=0;j<8;j++)c=(c>>1)^((0u-(c&1u))&0xedb88320u);
 }
 return ~c;
}
