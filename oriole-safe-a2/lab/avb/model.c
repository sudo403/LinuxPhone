// Read-only AOSP libavb functional fixture. Regular files only, no device I/O.
#define _GNU_SOURCE
#include <libavb/libavb.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
enum { ROOT, SYS, VEND, BOOT, VB, DT, EXTRA, COUNT=EXTRA+8 };
static const char *const names[COUNT]={"vbmeta_a","vbmeta_system_a","vbmeta_vendor_a","boot_a","vendor_boot_a","dtbo_a",
    "bl1_a","pbl_a","bl2_a","abl_a","bl31_a","tzsw_a","gsa_a","ldfw_a"};
static int fds[COUNT];
static int64_t len[COUNT];
static int64_t reported[COUNT];
static uint8_t pinned[1032];
static int index_of(const char *p) {
    for(int i=0;i<COUNT;i++) if(!strcmp(p,names[i])) return i;
    return -1;
}
static AvbIOResult rd(AvbOps *o,const char *p,int64_t off,size_t n,void *buf,size_t *got) {
    int i=index_of(p);
    if(i<0) return AVB_IO_RESULT_ERROR_NO_SUCH_PARTITION;
    int64_t at=off<0?len[i]+off:off;
    printf("read %s offset=%"PRId64" absolute=%"PRId64" n=%zu available=%"PRId64"\n",p,off,at,n,len[i]);
    if(at<0 || at>=len[i]) return AVB_IO_RESULT_ERROR_RANGE_OUTSIDE_PARTITION;
    // ABL RAM boot hook only satisfies in-range reads. Other files use normal short reads.
    if(i==BOOT && n>(size_t)(len[i]-at))return AVB_IO_RESULT_ERROR_IO;
    ssize_t r=pread(fds[i],buf,n,at);
    if(r<0)return AVB_IO_RESULT_ERROR_IO;
    *got=(size_t)r;
    return AVB_IO_RESULT_OK;
}
static AvbIOResult size_of(AvbOps *o,const char *p,uint64_t *sz) {
    int i=index_of(p);
    if(i<0)return AVB_IO_RESULT_ERROR_NO_SUCH_PARTITION;
    *sz=reported[i];
    printf("size %s %"PRIu64"\n",p,*sz);
    return AVB_IO_RESULT_OK;
}
static AvbIOResult trust(AvbOps *o,const uint8_t *key,size_t n,const uint8_t *m,size_t l,bool *good) {
    *good=(n==sizeof pinned && !memcmp(key,pinned,n));
    printf("trusted A2 root %d\n",*good);
    return AVB_IO_RESULT_OK;
}
static AvbIOResult rollback(AvbOps *o,size_t slot,uint64_t *out) {
    if(slot>3)return AVB_IO_RESULT_ERROR_IO;
    *out=1791158400; // simulated reference, not hardware measurements
    printf("rollback location %zu\n",slot);
    return AVB_IO_RESULT_OK;
}
static AvbIOResult unlocked(AvbOps *o,bool *v) { *v=true;return AVB_IO_RESULT_OK; }
static AvbIOResult guid(AvbOps *o,const char *p,char *s,size_t n) {
    if(n<37)return AVB_IO_RESULT_ERROR_IO;
    snprintf(s,n,"00000000-0000-0000-0000-000000000000");
    return AVB_IO_RESULT_OK;
}
static AvbIOResult persistent(AvbOps *o,const char *p,size_t n,uint8_t *buf,size_t *got) {
    *got=0;return AVB_IO_RESULT_ERROR_NO_SUCH_VALUE;
}
static AvbIOResult deny(AvbOps *o,const char *s,size_t n,const uint8_t *b) { abort(); }
static int regular(const char *path,int64_t *sz) {
    struct stat st;
    if(lstat(path,&st)||!S_ISREG(st.st_mode))exit(101);
    int fd=open(path,O_RDONLY|O_NOFOLLOW);
    if(fd<0||fstat(fd,&st)||!S_ISREG(st.st_mode))exit(102);
    *sz=st.st_size;
    return fd;
}
int main(int argc,char **argv) {
    if(argc!=19)return 100;
    setbuf(stdout,NULL);
    int64_t pk_size;
    int fd=regular(argv[1],&pk_size);
    if(pk_size!=sizeof pinned || read(fd,pinned,sizeof pinned)!=sizeof pinned)return 103;
    close(fd);
    for(int i=0;i<COUNT;i++) {
        fds[i]=regular(argv[i<EXTRA?2+i:11+i-EXTRA],&len[i]);
        reported[i]=len[i];
    }
    if(!strcmp(argv[8],"physical")) {
        reported[BOOT]=reported[VB]=67108864;
        reported[DT]=16777216;
    }
    const char *req[12]={NULL};
    int i=0;
    if(strchr(argv[9],'b'))req[i++]="boot";
    if(strchr(argv[9],'v'))req[i++]="vendor_boot";
    if(strchr(argv[9],'d'))req[i++]="dtbo";
    if(strchr(argv[9],'x')) {
        static const char *extra[]={"bl1","pbl","bl2","abl","bl31","tzsw","gsa","ldfw"};
        for(int k=0;k<8;k++)req[i++]=extra[k];
    }
    AvbOps ops={.read_from_partition=rd,.get_size_of_partition=size_of,
        .validate_vbmeta_public_key=trust,.read_rollback_index=rollback,
        .read_is_device_unlocked=unlocked,.get_unique_guid_for_partition=guid,
        .read_persistent_value=persistent,.write_persistent_value=deny};
    AvbSlotVerifyData *data=NULL;
    AvbSlotVerifyFlags flags=!strcmp(argv[10],"unlocked")?
        AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR:AVB_SLOT_VERIFY_FLAGS_NONE;
    AvbSlotVerifyResult r=avb_slot_verify(&ops,req,"_a",flags,
        AVB_HASHTREE_ERROR_MODE_MANAGED_RESTART_AND_EIO,&data);
    printf("RESULT %s data=%s\n",avb_slot_verify_result_to_string(r),data?"yes":"no");
    if(data) {
        uint8_t digest[32];
        avb_slot_verify_data_calculate_vbmeta_digest(data,AVB_DIGEST_TYPE_SHA256,digest);
        printf("vbmeta digest ");
        for(size_t j=0;j<32;j++) printf("%02x",digest[j]);
        printf("\n");
        for(size_t j=0;j<data->num_vbmeta_images;j++)
            printf("metadata %s\n",data->vbmeta_images[j].partition_name);
        for(size_t j=0;j<data->num_loaded_partitions;j++)
            printf("payload %s %zu\n",data->loaded_partitions[j].partition_name,data->loaded_partitions[j].data_size);
        avb_slot_verify_data_free(data);
    }
    for(int j=0;j<COUNT;j++)close(fds[j]);
    return 0;
}
