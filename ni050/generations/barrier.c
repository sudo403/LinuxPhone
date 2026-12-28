/* Linux ARM64 VM helper. fsync files/directories, and report writeback errors. */
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/syscall.h>
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    int fd = open(argv[1], O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 || fsync(fd) != 0 || syscall(SYS_syncfs, fd) != 0 || close(fd) != 0) {
        perror("barrier");
        return 1;
    }
    return 0;
}
