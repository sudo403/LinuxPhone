#pragma once
#include <errno.h>
#include <linux/dma-buf.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
struct buf34 {
  int fd;
  unsigned w, h, pitch;
  size_t bytes;
  unsigned char *ptr;
};
static int valid34(struct buf34 *b) {
  if (b->fd < 0 || !b->w || !b->h || b->w > 1080 || b->h > 2400 ||
      b->pitch % 4 || b->pitch < b->w * 4 || b->pitch > 16384)
    return 0;
  b->bytes = (size_t)b->pitch * b->h;
  off_t size = lseek(b->fd, 0, SEEK_END);
  return size > 0 && (uint64_t)size >= b->bytes &&
         lseek(b->fd, 0, SEEK_SET) == 0;
}
static int sync34(int fd, uint64_t flags) {
  struct dma_buf_sync sync = {.flags = flags};
  int rc;
  do {
    rc = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
  } while (rc < 0 && (errno == EINTR || errno == EAGAIN));
  return !rc;
}
static int map34(struct buf34 *b, int writing) {
  if (!valid34(b))
    return 0;
  b->ptr = mmap(NULL, b->bytes, writing ? PROT_WRITE : PROT_READ, MAP_SHARED,
                b->fd, 0);
  if (b->ptr == MAP_FAILED)
    return 0;
  if (!sync34(b->fd, DMA_BUF_SYNC_START |
                         (writing ? DMA_BUF_SYNC_WRITE : DMA_BUF_SYNC_READ))) {
    munmap(b->ptr, b->bytes);
    return 0;
  }
  return 1;
}
static int release34(struct buf34 *b, int writing) {
  int ok = sync34(b->fd, DMA_BUF_SYNC_END | (writing ? DMA_BUF_SYNC_WRITE
                                                     : DMA_BUF_SYNC_READ));
  return !munmap(b->ptr, b->bytes) && ok;
}
static void pattern34(struct buf34 *b, unsigned char *out) {
  for (unsigned y = 0; y < b->h; y++)
    for (unsigned x = 0; x < b->w; x++) {
      unsigned char *p = b->ptr + y * (size_t)b->pitch + 4 * x;
      if (out) {
        *out++ = p[2];
        *out++ = p[1];
        *out++ = p[0];
        *out++ = 255;
      } else {
        p[0] = x ^ y;
        p[1] = y;
        p[2] = x;
        p[3] = 255;
      }
    }
}
