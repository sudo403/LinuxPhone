#include "../ni04/limits.h"
// All timestamps in ns. Read worker publication BEFORE sampling CLOCK_MONOTONIC.
// No retry or grace period for future data, pending caps, or stale samples.
#pragma once
struct cap391 { uint64_t sample,now; int state,pending; };

static struct cap391 readcap391(struct shared *s){
  struct cap391 c;
  uint64_t us=s->heat35[0];
  c.sample=us<=UINT64_MAX/1000?us*1000:0;
  c.state=s->cap351;
  c.pending=s->pending352;
  c.now=mono_ns();
  return c;
}
static int capfresh391(struct cap391 c){
  return c.sample && c.now>=c.sample && c.now-c.sample<=1500000000ULL;
}
static int confirmed391(struct cap391 c){
  return c.state==1 && capfresh391(c);
}
static int pending391(struct cap391 c){
  return c.pending>0 && c.pending<=3 && c.state==0 && capfresh391(c);
}
static unsigned denial391(struct shared *s,struct cap391 c,uint64_t sensors,int limited,int temp,int peak){
  unsigned mask=0;
  // The existing metrics admission gates graphics, not the Supervisor.
  if(c.state!=1 || (s->gpu32==1 && s->cold04!=3))mask|=1;
  if(!capfresh391(c))mask|=2;
  // Bit 2 is reserved for historical capture faults.
  if(limited)mask|=8;
  if(s->l.reason)mask|=16;
  if(s->l.g.fault)mask|=32;
  if(s->l.battery<=20||temp==NA||temp>=NI04_BAT_GRAPHICS)mask|=64;
  if(peak==NA||peak>=NI04_GRAPHICS)mask|=128;
  if(s->l.avail<524288)mask|=256;
  if(!sensors||c.now<sensors||c.now-sensors>3000000000ULL)mask|=512;
  return mask;
}
