// Build twice, against the unchanged baseline and against native power.c.
// Redirect all sensor accesses to a seven-zone directory in private scratch.
#include "power.c"
#include <assert.h>
#include <sys/stat.h>

static int reads, missing;
static char types[][30] = {"big-thermal", "mid-thermal", "little-thermal",
                            "g3d-thermal", "isp-thermal", "tpu-thermal", "test-other"};

DIR *__real_opendir(const char *);
DIR *__wrap_opendir(const char *path) {
  assert(!strcmp(path, "/sys/class/thermal"));
  return __real_opendir(".");
}
FILE *__wrap_fopen(const char *path, const char *mode) {
  int i;
  char attribute[16];
  assert(!strcmp(mode, "r"));
  if (sscanf(path, "/sys/class/thermal/thermal_zone%d/%15s", &i, attribute) != 2)
    return NULL;
  assert(i>=0 && i<7);
  if (!strcmp(attribute,"type"))
    return fmemopen(types[i],strlen(types[i]),"r");
  assert(!strcmp(attribute,"temp"));
  reads++;
  if (missing && i==0) return NULL;
  return fmemopen((void *)"39200",5,"r");
}
int main(void) {
  for (int i=0; i<7; i++) {
    char name[40];
    snprintf(name,sizeof name,"thermal_zone%d",i);
    assert(!mkdir(name,0700));
  }
  static struct live l;
  for (missing=0; missing<2; missing++) {
    reads=0;
#ifdef BEFORE
    sample(&l);
    extra_power(&l);
    assert(reads==13);
#else
    struct zone_snapshot snap;
    sample(&l,&snap);
    extra_power(&l,&snap);
    assert(reads==7);
#endif
    assert(l.zone[0]==(missing?NA:39200) && l.peak==39200);
    assert((mask341(&l)&8)==(missing?8:0));
    printf("PASS temp reads=%d missing=%d peak=%d\n", reads, missing, l.peak);
  }
}
