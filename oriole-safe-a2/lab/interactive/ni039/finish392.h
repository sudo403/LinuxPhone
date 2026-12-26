#pragma once
// Monotonic microseconds. Supervisor owns request/commit. A worker revokes
// its own publication before beginning a new pass. No waits under a lock.
enum phase392 { RUNNING392, FINISH_REQUESTED392, FINALIZING392,
 FINAL_STATE_CONFIRMED392, RETURNING392, EMERGENCY_STOP392 };
enum failure392 { NOFAULT392, WORKER392, DEADLINE392, SENSOR392, ACM392, POLICY392 };
struct finish392 {
 _Atomic int phase,failure;
 _Atomic unsigned finalbeat;
 _Atomic uint64_t requested,batch,committed,receipt,tx;
};
static inline void begin392(struct finish392*f,uint64_t us){
 if(f->phase!=RUNNING392)return;
 f->requested=us;
 f->phase=FINISH_REQUESTED392;
}
static inline void abort392(struct finish392*f,int code){
 int expected=0;
 atomic_compare_exchange_strong(&f->failure,&expected,code);
 f->phase=EMERGENCY_STOP392;
}
static inline int enter392(struct finish392*f){
 int p=f->phase;
 while(p==FINISH_REQUESTED392||p==FINAL_STATE_CONFIRMED392){
  if(atomic_compare_exchange_strong(&f->phase,&p,FINALIZING392))return FINALIZING392;
 }
 return p;
}
static inline void publish392(struct finish392*f,uint64_t stamp,int verified){
 if(!verified||stamp<=f->requested||f->phase!=FINALIZING392)return;
 f->batch=stamp;
 int p=FINALIZING392;
 atomic_compare_exchange_strong(&f->phase,&p,FINAL_STATE_CONFIRMED392);
}
// A one-second transition retains its own deadline. The extra worker period
// bounds detection of a dead worker, never extends an accepted QoS transition.
static inline int commit392(struct finish392*f,uint64_t now,int valid){
 int p=f->phase;
 if(p==RUNNING392||p>=RETURNING392)return 0;
 if(now<f->requested||now-f->requested>=1250000){
  abort392(f,DEADLINE392);return -1;
 }
 if(!valid||p!=FINAL_STATE_CONFIRMED392)return 0;
 uint64_t stamp=f->batch;
 if(stamp<=f->requested||now<stamp||now-stamp>300000)return 0;
 if(!atomic_compare_exchange_strong(&f->phase,&p,RETURNING392))return 0;
 if(f->batch!=stamp){abort392(f,POLICY392);return -1;}
 f->committed=now;
 return 1;
}
static inline int ceiling392(int target,int pending,int actual,int ending){
 int hold=pending?pending:actual;
 return ending&&hold>0&&hold<target?hold:target;
}
