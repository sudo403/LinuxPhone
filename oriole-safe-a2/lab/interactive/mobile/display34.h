// No modeset or real flip in this process. Single DSI connector on oriole.
static int kms34(void) {
  for (int n = 0; n < 64; n++) {
    char path[64];
    snprintf(path, sizeof path, "/dev/dri/card%d", n);
    int fd = open(path, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
      continue;
    drmVersionPtr v = drmGetVersion(fd);
    int ok = v && v->name && !strcmp(v->name, "gs101-drm");
    if (v)
      drmFreeVersion(v);
    if (ok) {
      hm.detail = n;
      return fd;
    }
    close(fd);
  }
  return -1;
}
static int prop34(int fd, drmModeAtomicReqPtr req, uint32_t obj, uint32_t kind,
                  const char *name, uint64_t val) {
  drmModeObjectPropertiesPtr list = drmModeObjectGetProperties(fd, obj, kind);
  if (!list)
    return 0;
  int ok = 0;
  for (uint32_t i = 0; i < list->count_props && !ok; i++) {
    drmModePropertyPtr entry = drmModeGetProperty(fd, list->props[i]);
    if (entry) {
      if (!strcmp(name, entry->name))
        ok = drmModeAtomicAddProperty(req, obj, entry->prop_id, val) >= 0;
      drmModeFreeProperty(entry);
    }
  }
  drmModeFreeObjectProperties(list);
  return ok;
}
static int atomic34(int fd, uint32_t fb) {
  if (!drmIsMaster(fd) || drmSetClientCap(fd, DRM_CLIENT_CAP_ATOMIC, 1))
    return 0;
  drmModeResPtr res = drmModeGetResources(fd);
  if (!res || res->count_crtcs != 1 || res->count_connectors != 1)
    return 0;
  drmModeConnectorPtr con = drmModeGetConnectorCurrent(fd, res->connectors[0]);
  if (!con || con->connection != DRM_MODE_CONNECTED ||
      con->connector_type != DRM_MODE_CONNECTOR_DSI)
    return 0;
  drmModeModeInfoPtr mode = NULL;
  for (int i = 0; i < con->count_modes; i++) {
    drmModeModeInfoPtr m = &con->modes[i];
    if (m->hdisplay == 1080 && m->vdisplay == 2400 && m->vrefresh == 60) {
      mode = m;
      break;
    }
  }
  drmModePlaneResPtr planes = drmModeGetPlaneResources(fd);
  if (!mode || !planes || planes->count_planes != 1)
    return 0;
  drmModeAtomicReqPtr req = drmModeAtomicAlloc();
  uint32_t crtc = res->crtcs[0], plane = planes->planes[0], blob = 0;
  if (!req || drmModeCreatePropertyBlob(fd, mode, sizeof *mode, &blob))
    return 0;
  int ok = prop34(fd, req, con->connector_id, DRM_MODE_OBJECT_CONNECTOR,
                  "CRTC_ID", crtc) &&
           prop34(fd, req, crtc, DRM_MODE_OBJECT_CRTC, "ACTIVE", 1) &&
           prop34(fd, req, crtc, DRM_MODE_OBJECT_CRTC, "MODE_ID", blob);
  const char *keys[] = {"FB_ID", "CRTC_ID", "SRC_X",  "SRC_Y",  "SRC_W",
                        "SRC_H", "CRTC_X",  "CRTC_Y", "CRTC_W", "CRTC_H"};
  uint32_t vals[] = {fb,          crtc, 0, 0,    1080u << 16,
                     2400u << 16, 0,    0, 1080, 2400};
  for (int i = 0; i < 10 && ok; i++)
    ok = prop34(fd, req, plane, DRM_MODE_OBJECT_PLANE, keys[i], vals[i]);
  if (ok)
    ok = !drmModeAtomicCommit(
        fd, req, DRM_MODE_ATOMIC_TEST_ONLY | DRM_MODE_ATOMIC_ALLOW_MODESET,
        NULL);
  int saved = errno;
  drmModeAtomicFree(req);
  drmModeDestroyPropertyBlob(fd, blob);
  drmModeFreePlaneResources(planes);
  drmModeFreeConnector(con);
  drmModeFreeResources(res);
  errno = saved;
  return ok;
}
static int draw34(struct buf34 *b) {
  const char *ext = eglQueryString(display, EGL_EXTENSIONS);
  const char *glext = (const char *)glGetString(GL_EXTENSIONS);
  if (!ext || !glext || !strstr(ext, "EGL_EXT_image_dma_buf_import") ||
      !strstr(glext, "GL_OES_EGL_image"))
    return 0;
  PFNGLEGLIMAGETARGETRENDERBUFFERSTORAGEOESPROC bind =
      (PFNGLEGLIMAGETARGETRENDERBUFFERSTORAGEOESPROC)eglGetProcAddress(
          "glEGLImageTargetRenderbufferStorageOES");
  if (!bind)
    return 0;
  EGLAttrib attrs[] = {EGL_WIDTH,
                       b->w,
                       EGL_HEIGHT,
                       b->h,
                       EGL_LINUX_DRM_FOURCC_EXT,
                       hm.format,
                       EGL_DMA_BUF_PLANE0_FD_EXT,
                       b->fd,
                       EGL_DMA_BUF_PLANE0_OFFSET_EXT,
                       0,
                       EGL_DMA_BUF_PLANE0_PITCH_EXT,
                       b->pitch,
                       EGL_NONE};
  EGLImage image = eglCreateImage(display, EGL_NO_CONTEXT,
                                  EGL_LINUX_DMA_BUF_EXT, NULL, attrs);
  if (!image) {
    first_egl = eglGetError();
    return 0;
  }
  GLuint rb, fb;
  glGenRenderbuffers(1, &rb);
  glBindRenderbuffer(GL_RENDERBUFFER, rb);
  bind(GL_RENDERBUFFER, image);
  if (glcheck33(71))
    return 0;
  glGenFramebuffers(1, &fb);
  glBindFramebuffer(GL_FRAMEBUFFER, fb);
  glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                            GL_RENDERBUFFER, rb);
  if (glcheck33(71) ||
      glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
    return 0;
  glViewport(0, 0, 1080, 2400);
  glEnable(GL_SCISSOR_TEST);
  for (int i = 0; i < 4; i++) {
    glScissor((i & 1) * 540, (i >> 1) * 1200, 540, 1200);
    glClearColor(i & 1, i >> 1, i == 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    if (glcheck33(71))
      return 0;
  }
  glFinish();
  if (glcheck33(71))
    return 0;
  glDeleteFramebuffers(1, &fb);
  glDeleteRenderbuffers(1, &rb);
  if (!eglDestroyImage(display, image)) {
    first_egl = eglGetError();
    return 0;
  }
  return !glcheck33(71);
}
static int quadrants34(struct buf34 *b) {
  int ok = 1;
  for (unsigned y = 0; y < b->h && ok; y++)
    for (unsigned x = 0; x < b->w; x++) {
      unsigned char *p = b->ptr + (size_t)y * b->pitch + 4 * x;
      if (p[0] != 255 * (x < 540 && y < 1200) || p[1] != 255 * (y >= 1200) ||
          p[2] != 255 * (x >= 540)) {
        ok = 0;
        break;
      }
    }
  return ok;
}
static int display34(void) {
  hm = (struct hmark){
      .format = GBM_FORMAT_XRGB8888, .modifier = -1, .w = 1080, .h = 2400};
  struct buf34 a = {.fd = -1, .w = 1080, .h = 2400};
  uint32_t flags = GBM_BO_USE_LINEAR | GBM_BO_USE_RENDERING;
  struct gbm_bo *bo;
  STEP(17,
       (bo = gbm_bo_create(gb, a.w, a.h, hm.format, flags)) &&
           shape34(bo, &a) && export34(bo, &a) && valid34(&a),
       67);
  long long before = jobs();
  STEP(18, before >= 0 && draw34(&a), 71);
  STEP(19, jobs() > before, 58);
  STEP(20, map34(&a, 0), 63);
  int pixels = quadrants34(&a);
  STEP(21, release34(&a, 0) && pixels, 72);
  int fd = -1;
  uint64_t caps = 0;
  STEP(22, (fd = kms34()) >= 0, 73);
  STEP(23,
       !drmGetCap(fd, DRM_CAP_PRIME, &caps) &&
           (hm.detail = caps, caps & DRM_PRIME_CAP_IMPORT),
       74);
  uint32_t handles[4] = {0}, pitches[4] = {a.pitch}, offsets[4] = {0}, fb = 0;
  STEP(24, !drmPrimeFDToHandle(fd, a.fd, handles), 75);
  STEP(25,
       !drmModeAddFB2(fd, a.w, a.h, hm.format, handles, pitches, offsets, &fb,
                      0),
       76);
  STEP(26, atomic34(fd, fb), 79);
  struct drm_gem_close arg = {.handle = handles[0]};
  STEP(27,
       !drmModeRmFB(fd, fb) && !drmIoctl(fd, DRM_IOCTL_GEM_CLOSE, &arg) &&
           !close(fd) && !close(a.fd) && (gbm_bo_destroy(bo), hm.fd = 0, 1),
       70);
  return 0;
}
