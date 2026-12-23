// SPDX-License-Identifier: GPL-2.0-only
/*
 * The simulated MFC firmware: answers the commands of the driver and decodes
 * with libavcodec. Pictures are written to the DPB when they are shown; until
 * then, and while they lie in a window of reference pictures, their DPB flag is
 * set, like the real firmware does it.
 */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <libavcodec/avcodec.h>
#include <libavutil/pixdesc.h>

typedef uint32_t u32;
typedef uint8_t u8;
#define BIT(n) (1u << (n))
#define GENMASK(h, l) (((~0u) >> (31 - (h))) & ~((1u << (l)) - 1))
#include "regs-user.h"

#define MAX_INST 32
#define REFS 4

static volatile u32 *regs;
static int simfd, memfd;
static bool powered_seen;
static unsigned long naks;
/* faults, by the environment */
static long f_hang = -1, f_exc = -1, f_err = -1, f_warn = -1, f_delay, f_errfrom = -1;
static long nal_count;

static u32 rd(u32 r) { return regs[r / 4]; }
static void wr(u32 r, u32 v) { regs[r / 4] = v; }
static int bugs;
#define BUG(...) do { bugs++; fprintf(stderr, "FW-BUG: " __VA_ARGS__); } while (0)

struct pic { int idx; u32 addr; AVFrame *f; };

struct inst {
	bool open, buffers;
	int codec;
	AVCodecContext *av;
	int w, h, depth;
	u32 num_dpb, stride, psize[2];
	uint64_t used;			/* reported */
	uint32_t addr[64];		/* address of each index */
	int refs[REFS], nrefs;		/* indices of the last decoded pictures */
	uint64_t waiting;		/* decoded, not shown yet */
	struct pic out[64]; int nout;	/* ready to be shown */
	bool draining, res_change;
	int num_seen;			/* buffers since the last flush */
	bool key_wait;
	long decoded, shown;
	int64_t seq;
	struct { int64_t seq; int idx; } map[64];
	u8 *ps; int nps;		/* parameter sets of the header command */
};
static struct inst inst[MAX_INST];
static bool asleep_state, initialised;

static void reply(u32 cmd, u32 err)
{
	if (f_delay)
		usleep(f_delay);
	wr(MFC_ERROR_CODE, err);
	wr(MFC_FW_STATUS_INFO, 1);
	wr(MFC_RISC2HOST_CMD, cmd);
	wr(MFC_RISC2HOST_INT, 1);
	__sync_synchronize();
	if (write(simfd, "", 1) < 0)
		perror("irq");
}

/* ---- headers ---- */

struct bits { const u8 *p; int n, pos; };
static u32 u(struct bits *b, int n)
{
	u32 v = 0;
	while (n--) {
		int bit = b->pos < b->n * 8 ? b->p[b->pos / 8] >> (7 - b->pos % 8) & 1 : 0;
		b->pos++;
		v = v << 1 | bit;
	}
	return v;
}
static u32 ue(struct bits *b)
{
	int z = 0;
	while (!u(b, 1) && z < 32)
		z++;
	return z ? (1u << z) - 1 + u(b, z) : 0;
}
static int se(struct bits *b) { u32 k = ue(b); return k & 1 ? (int)(k + 1) / 2 : -(int)(k / 2); }

struct hdr {
	int w, h, depth, chroma, dpb;
	int cl, cr, ct, cb;
	u32 signal, chroma_reg;
	int used;			/* bytes up to the end of the parameter sets */
	bool pps, slice;
};

static int unescape(const u8 *s, int n, u8 *d, int max)
{
	int i, o = 0, z = 0;
	for (i = 0; i < n && o < max; i++) {
		if (z >= 2 && s[i] == 3) { z = 0; continue; }
		z = s[i] ? 0 : z + 1;
		d[o++] = s[i];
	}
	return o;
}

static void vui(struct bits *b, struct hdr *h)
{
	if (u(b, 1) && u(b, 8) == 255)
		u(b, 32);
	if (u(b, 1))
		u(b, 1);
	if (u(b, 1)) {
		h->signal = BIT(29);
		u(b, 3);
		if (u(b, 1))
			h->signal |= BIT(25);
		if (u(b, 1)) {
			u32 p = u(b, 8), t = u(b, 8), m = u(b, 8);
			h->signal |= BIT(24) | p << 16 | t << 8 | m;
		}
	}
}

static bool sps264(const u8 *p, int n, struct hdr *h)
{
	u8 buf[512];
	struct bits b = { buf, unescape(p, n, buf, sizeof(buf)), 8 };
	int profile = u(&b, 8), i, poc, mbs_only, refs, w, hh;
	u(&b, 16);
	ue(&b);
	h->chroma = 1; h->depth = 8;
	if (profile == 100 || profile == 110 || profile == 122 || profile == 244) {
		h->chroma = ue(&b);
		if (h->chroma == 3) u(&b, 1);
		h->depth = 8 + ue(&b); ue(&b); u(&b, 1);
		if (u(&b, 1))
			for (i = 0; i < 8; i++)
				if (u(&b, 1)) {
					int last = 8, next = 8, j;
					for (j = 0; j < (i < 6 ? 16 : 64); j++) {
						if (next) next = (last + se(&b) + 256) % 256;
						if (next) last = next;
					}
				}
	}
	ue(&b); poc = ue(&b);
	if (poc == 0) ue(&b);
	else if (poc == 1) { int c; u(&b, 1); se(&b); se(&b); c = ue(&b); while (c--) se(&b); }
	refs = ue(&b); u(&b, 1);
	w = (ue(&b) + 1) * 16; hh = (ue(&b) + 1) * 16;
	mbs_only = u(&b, 1);
	if (!mbs_only) { hh *= 2; u(&b, 1); }
	u(&b, 1);
	if (u(&b, 1)) {
		h->cl = ue(&b) * 2; h->cr = ue(&b) * 2;
		h->ct = ue(&b) * 2 * (2 - mbs_only); h->cb = ue(&b) * 2 * (2 - mbs_only);
	}
	if (u(&b, 1)) vui(&b, h);
	h->w = w; h->h = hh; h->dpb = refs + 3;
	return true;
}

static bool sps265(const u8 *p, int n, struct hdr *h)
{
	u8 buf[512];
	struct bits b = { buf, unescape(p, n, buf, sizeof(buf)), 16 };
	int sub, i, prof[8], lev[8], all;
	u(&b, 4); sub = u(&b, 3); u(&b, 1);
	u(&b, 32); u(&b, 32); u(&b, 32);		/* 96 bits: profile, level */
	for (i = 0; i < sub; i++) { prof[i] = u(&b, 1); lev[i] = u(&b, 1); }
	if (sub) for (i = sub; i < 8; i++) u(&b, 2);
	for (i = 0; i < sub; i++) { if (prof[i]) { u(&b, 32); u(&b, 32); u(&b, 24); } if (lev[i]) u(&b, 8); }
	ue(&b);
	h->chroma = ue(&b);
	if (h->chroma == 3) u(&b, 1);
	h->w = ue(&b); h->h = ue(&b);
	if (u(&b, 1)) { h->cl = ue(&b) * 2; h->cr = ue(&b) * 2; h->ct = ue(&b) * 2; h->cb = ue(&b) * 2; }
	h->depth = 8 + ue(&b); ue(&b);
	ue(&b); all = u(&b, 1);
	for (i = all ? 0 : sub; i <= sub; i++) { h->dpb = ue(&b) + 1 + 2; ue(&b); ue(&b); }
	return true;
}

/* Find the header in an access unit. used = bytes before the first slice */
static bool header(int codec, const u8 *d, int n, struct hdr *h)
{
	bool found = false;
	int i;

	memset(h, 0, sizeof(*h));
	h->depth = 8; h->chroma = 1;
	switch (codec) {
	case MFC_CODEC_H264_DEC:
	case MFC_CODEC_HEVC_DEC:
		for (i = 0; i + 4 < n; i++) {
			int t, s;
			if (d[i] || d[i + 1] || d[i + 2] != 1)
				continue;
			s = i;
			if (s && !d[s - 1]) s--;
			i += 3;
			if (codec == MFC_CODEC_H264_DEC) {
				t = d[i] & 31;
				if (t == 7) found = sps264(d + i, n - i, h);
				if (t == 8) h->pps = true;
				if (t >= 1 && t <= 5) { h->slice = true; h->used = s; break; }
			} else {
				t = d[i] >> 1 & 63;
				if (t == 33) found = sps265(d + i, n - i, h);
				if (t == 34) h->pps = true;
				if (t < 32) { h->slice = true; h->used = s; break; }
			}
		}
		if (!h->slice) h->used = n;
		return found && h->pps;
	case MFC_CODEC_VP8_DEC:
		if (n < 10 || d[0] & 1 || d[3] != 0x9d) return false;
		h->w = (d[6] | d[7] << 8) & 0x3fff; h->h = (d[8] | d[9] << 8) & 0x3fff; h->dpb = 5;
		h->used = n;
		return true;
	case MFC_CODEC_VP9_DEC: {
		struct bits b = { d, n, 0 };
		int prof, cs, full = 0;
		if (u(&b, 2) != 2) return false;
		prof = u(&b, 1); prof |= u(&b, 1) << 1;
		if (prof == 3) u(&b, 1);
		if (u(&b, 1)) return false;		/* show_existing_frame */
		if (u(&b, 1)) return false;		/* no key frame */
		u(&b, 2);
		if (u(&b, 24) != 0x498342) return false;
		if (prof >= 2) h->depth = u(&b, 1) ? 12 : 10;
		cs = u(&b, 3);
		if (cs != 7) { full = u(&b, 1); if (prof & 1) u(&b, 3); }
		h->w = u(&b, 16) + 1; h->h = u(&b, 16) + 1; h->dpb = 9;
		h->chroma_reg = full << 3 | cs << 4; h->used = n;
		return true;
	}
	case MFC_CODEC_MPEG2_DEC:
		for (i = 0; i + 8 < n; i++)
			if (!d[i] && !d[i + 1] && d[i + 2] == 1 && d[i + 3] == 0xb3) {
				h->w = d[i + 4] << 4 | d[i + 5] >> 4;
				h->h = (d[i + 5] & 15) << 8 | d[i + 6];
				h->dpb = 4; h->used = n; h->slice = false;
				for (; i + 3 < n; i++)
					if (!d[i] && !d[i + 1] && d[i + 2] == 1 && !d[i + 3]) h->slice = true;
				return true;
			}
		return false;
	}
	return false;
}

/* ---- memory ---- */

static bool mem(u32 addr, void *p, size_t n, bool write_)
{
	ssize_t r = write_ ? pwrite(memfd, p, n, addr) : pread(memfd, p, n, addr);
	if (r == (ssize_t)n)
		return true;
	BUG("%s of %zu bytes at %#x: %zd %s\n", write_ ? "write" : "read", n, addr, r, strerror(errno));
	return false;
}

static u8 *input(int *n)
{
	u32 addr = rd(MFC_D_CPB_ADDR), off = rd(MFC_D_CPB_OFFSET), size = rd(MFC_D_STREAM_SIZE);
	u32 room = rd(MFC_D_CPB_SIZE);
	u8 *d;

	if (!addr || !size || off + size > room || addr & 0) {
		BUG("input: addr %#x offset %u size %u room %u\n", addr, off, size, room);
		return NULL;
	}
	d = calloc(1, size + AV_INPUT_BUFFER_PADDING_SIZE);
	if (!mem(addr + off, d, size, false)) { free(d); return NULL; }
	*n = size;
	return d;
}

/* ---- pictures ---- */

static void store(struct inst *in, struct pic *p)
{
	AVFrame *f = p->f;
	size_t total = in->psize[0] + in->psize[1];
	u8 *img = calloc(1, total);
	int bps = in->depth > 8 ? 2 : 1, x, y;
	bool nv = false;

	if (f->width > in->w || f->height > in->h)
		BUG("picture %dx%d larger than %dx%d\n", f->width, f->height, in->w, in->h);
	/* libavcodec already crops: put the picture at the crop position */
	int cx = 0, cy = 0;
	for (y = 0; y < f->height && (y + cy + 1) * in->stride <= in->psize[0]; y++) {
		u8 *o = img + (y + cy) * in->stride + cx * bps, *s = f->data[0] + y * f->linesize[0];
		if (bps == 1) memcpy(o, s, f->width);
		else for (x = 0; x < f->width; x++) ((uint16_t *)o)[x] = ((uint16_t *)s)[x] << (16 - in->depth);
	}
	for (y = 0; y < (f->height + 1) / 2 && (y + cy / 2 + 1) * in->stride <= in->psize[1]; y++) {
		u8 *o = img + in->psize[0] + (y + cy / 2) * in->stride + cx * bps;
		for (x = 0; x < (f->width + 1) / 2; x++) {
			if (bps == 1) {
				o[2 * x] = f->data[1][y * f->linesize[1] + x];
				o[2 * x + 1] = f->data[2][y * f->linesize[2] + x];
			} else {
				((uint16_t *)o)[2 * x] = ((uint16_t *)(f->data[1] + y * f->linesize[1]))[x] << (16 - in->depth);
				((uint16_t *)o)[2 * x + 1] = ((uint16_t *)(f->data[2] + y * f->linesize[2]))[x] << (16 - in->depth);
			}
		}
	}
	(void)nv;
	mem(p->addr, img, total, true);
	free(img);
}

static void fetch(struct inst *in)
{
	AVFrame *f = av_frame_alloc();

	while (!avcodec_receive_frame(in->av, f)) {
		int64_t seq = f->pts;
		int i, idx = -1;

		for (i = 0; i < 64; i++)
			if (in->map[i].seq == seq) { idx = in->map[i].idx; in->map[i].seq = -1; }
		if (idx < 0) {
			BUG("no DPB for the picture %ld\n", (long)seq);
			av_frame_unref(f);
			continue;
		}
		in->out[in->nout++] = (struct pic){ idx, in->addr[idx], f };
		f = av_frame_alloc();
	}
	av_frame_free(&f);
}

static void update_used(struct inst *in)
{
	int i;

	in->used = in->waiting;
	for (i = 0; i < in->nrefs; i++)
		in->used |= 1ull << in->refs[i];
	wr(MFC_D_USED_DPB_LOWER, in->used);
	wr(MFC_D_USED_DPB_UPPER, in->used >> 32);
}

static bool show(struct inst *in, u32 *status, u32 with)
{
	struct pic p;
	u32 type;

	wr(MFC_D_DISPLAY_ADDR, 0);
	if (!in->nout)
		return false;
	p = in->out[0];
	memmove(in->out, in->out + 1, --in->nout * sizeof(p));
	store(in, &p);
	in->waiting &= ~(1ull << p.idx);
	type = p.f->pict_type == AV_PICTURE_TYPE_I ? 1 : p.f->pict_type == AV_PICTURE_TYPE_B ? 3 : 2;
	wr(MFC_D_DISPLAY_FRAME_TYPE, type);
	wr(MFC_D_DISPLAY_ADDR, p.addr);
	in->shown++;
	av_frame_free(&p.f);
	*status = with;
	return true;
}

static void forget(struct inst *in)
{
	int i;

	while (in->nout)
		av_frame_free(&in->out[--in->nout].f);
	for (i = 0; i < 64; i++)
		in->map[i].seq = -1;
	in->waiting = 0;
	in->nrefs = 0;
	in->draining = false;
	if (in->av)
		avcodec_flush_buffers(in->av);
}

static void inst_free(struct inst *in)
{
	if (!in->open)
		return;
	if (in->av) {
		forget(in);
		avcodec_free_context(&in->av);
	}
	free(in->ps);
	memset(in, 0, sizeof(*in));
}

/* ---- commands ---- */

static struct inst *get(void)
{
	u32 id = rd(MFC_INSTANCE_ID);

	if (id >= MAX_INST || !inst[id].open) {
		BUG("command %u for the unknown instance %u\n", rd(MFC_HOST2RISC_CMD), id);
		reply(MFC_R2H_ERR, 10);
		return NULL;
	}
	return &inst[id];
}

static void cmd_open(void)
{
	static const struct { int id, av; u32 ctx; } map[] = {
		{ MFC_CODEC_H264_DEC, AV_CODEC_ID_H264, 0x200000 }, { MFC_CODEC_HEVC_DEC, AV_CODEC_ID_HEVC, 0x200000 },
		{ MFC_CODEC_VP9_DEC, AV_CODEC_ID_VP9, 0xf000 }, { MFC_CODEC_VP8_DEC, AV_CODEC_ID_VP8, 0xf000 },
		{ MFC_CODEC_MPEG2_DEC, AV_CODEC_ID_MPEG2VIDEO, 0xf000 }, { MFC_CODEC_MPEG4_DEC, AV_CODEC_ID_MPEG4, 0xf000 },
		{ MFC_CODEC_H263_DEC, AV_CODEC_ID_H263, 0xf000 },
	};
	u32 type = rd(MFC_CODEC_TYPE) & 0xffff;
	unsigned int i, k;

	for (i = 0; i < MAX_INST && inst[i].open; i++)
		;
	for (k = 0; k < 7 && map[k].id != (int)type; k++)
		;
	if (i == MAX_INST || k == 7 || rd(MFC_CONTEXT_MEM_SIZE) != map[k].ctx || !rd(MFC_CONTEXT_MEM_ADDR)) {
		BUG("open: codec %u context %#x\n", type, rd(MFC_CONTEXT_MEM_SIZE));
		return reply(MFC_R2H_ERR, 11);
	}
	inst[i].open = true;
	inst[i].codec = type;
	inst[i].av = avcodec_alloc_context3(avcodec_find_decoder(map[k].av));
	inst[i].av->thread_count = 1;
	inst[i].av->pkt_timebase = (AVRational){ 1, 1000 };
	if (avcodec_open2(inst[i].av, NULL, NULL))
		BUG("libavcodec\n");
	forget(&inst[i]);
	wr(MFC_RET_INSTANCE_ID, i);
	reply(MFC_R2H_OPEN_INSTANCE, 0);
}

static void cmd_header(void)
{
	struct inst *in = get();
	struct hdr h;
	int n;
	u8 *d;

	if (!in)
		return;
	d = input(&n);
	if (!d || !header(in->codec, d, n, &h)) {
		if (d) fprintf(stderr, "fw: no header, codec %d, %d bytes: %02x %02x %02x %02x %02x %02x %02x %02x\n", in->codec, n, d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7]);
		free(d);
		return reply(MFC_R2H_ERR, 97);
	}
	free(in->ps);
	in->ps = NULL;
	in->nps = 0;
	if (((in->codec == MFC_CODEC_H264_DEC || in->codec == MFC_CODEC_HEVC_DEC) && h.used <= n) ||
	    (in->codec == MFC_CODEC_MPEG2_DEC && !h.slice)) {
		in->ps = d;
		in->nps = h.used;
	} else {
		free(d);
	}
	in->w = h.w; in->h = h.h; in->depth = h.depth;
	forget(in);
	in->buffers = false;
	in->res_change = false;
	wr(MFC_D_DISPLAY_WIDTH, h.w); wr(MFC_D_DISPLAY_HEIGHT, h.h);
	wr(MFC_D_DISPLAY_CROP1, h.cl | h.cr << 16); wr(MFC_D_DISPLAY_CROP2, h.ct | h.cb << 16);
	wr(MFC_D_PICTURE_PROFILE, (h.depth - 8) << 16 | (h.depth - 8) << 19);
	wr(MFC_D_CHROMA_FORMAT, h.chroma | h.chroma_reg);
	wr(MFC_D_MIN_NUM_DPB, h.dpb); wr(MFC_D_MIN_NUM_MV, h.dpb + 1);
	wr(MFC_D_MIN_SCRATCH_SIZE, 100000 + h.w * 32);
	wr(MFC_D_VIDEO_SIGNAL_TYPE, h.signal);
	wr(MFC_D_DECODED_NAL_SIZE, h.used);
	reply(MFC_R2H_SEQ_DONE, 0);
}

static void cmd_buffers(void)
{
	struct inst *in = get();
	bool ten;

	if (!in)
		return;
	/* like the real firmware: only once after a header */
	if (in->buffers) {
		BUG("buffers set up twice for one header\n");
		return reply(MFC_R2H_ERR, 13);
	}
	in->num_dpb = rd(MFC_D_NUM_DPB);
	in->stride = rd(MFC_D_PLANE_STRIDE(0));
	in->psize[0] = rd(MFC_D_PLANE_SIZE(0)); in->psize[1] = rd(MFC_D_PLANE_SIZE(1));
	ten = in->depth > 8;
	if (!in->w || in->stride < (u32)in->w << ten || in->stride % 64 ||
	    in->psize[0] < in->stride * ((in->h + 15) & ~15) || in->psize[1] < in->psize[0] / 2 ||
	    !rd(MFC_D_SCRATCH_ADDR) || rd(MFC_D_SCRATCH_SIZE) < 100000 || !(rd(MFC_PIXEL_FORMAT) & 16)) {
		BUG("buffers: %dx%d stride %u planes %u %u\n", in->w, in->h, in->stride, in->psize[0], in->psize[1]);
		return reply(MFC_R2H_ERR, 12);
	}
	forget(in);
	in->num_seen = 0;
	update_used(in);
	in->buffers = true;
	reply(MFC_R2H_INIT_BUFFERS, 0);
}

static void cmd_frame(bool last)
{
	struct inst *in = get();
	uint64_t dyn = rd(MFC_D_DYNAMIC_DPB_LOWER) | (uint64_t)rd(MFC_D_DYNAMIC_DPB_UPPER) << 32;
	u32 status = 0, err = 0;
	int idx = dyn ? __builtin_ctzll(dyn) : -1, n, ret, i;
	struct hdr h;
	AVPacket *pkt;
	u8 *d;

	if (!in)
		return;
	if (!in->buffers || idx < 0 || idx >= (int)in->num_dpb || dyn & (dyn - 1)) {
		BUG("frame: buffers %d index %d of %u\n", in->buffers, idx, in->num_dpb);
		return reply(MFC_R2H_ERR, 13);
	}
	/* The real one runs out of buffers (0x21) if the numbers have gaps */
	if (idx > in->num_seen) {
		BUG("buffer %d after %d buffers\n", idx, in->num_seen);
		return reply(MFC_R2H_ERR, 0x21);
	}
	if (idx == in->num_seen)
		in->num_seen++;
	wr(MFC_D_DECODED_ADDR, 0);
	wr(MFC_D_DISPLAY_FRAME_TYPE, 0);
	wr(MFC_D_H264_INFO, 0);
	wr(MFC_D_DECODED_NAL_SIZE, 0);

	if (last) {
		if (!in->draining) {
			avcodec_send_packet(in->av, NULL);
			fetch(in);
			in->draining = true;
		}
		in->nrefs = 0;
		if (!show(in, &status, MFC_D_STATUS_DISPLAY_ONLY)) {
			status = MFC_D_STATUS_EMPTY;
			if (in->waiting)
				BUG("pictures lost: %#lx\n", (long)in->waiting);
			forget(in);
		}
		update_used(in);
		wr(MFC_D_DISPLAY_STATUS, status);
		return reply(status == MFC_D_STATUS_EMPTY ? MFC_R2H_COMPLETE_SEQ : MFC_R2H_FRAME_DONE, 0);
	}

	nal_count++;
	if (nal_count == f_hang) { fprintf(stderr, "fw: hang\n"); return; }
	if (nal_count == f_exc) { fprintf(stderr, "fw: exception\n"); return reply(MFC_R2H_ERR, 145); }
	if (f_errfrom >= 0 && nal_count >= f_errfrom) return reply(MFC_R2H_ERR, 100);
	if (nal_count == f_err) { fprintf(stderr, "fw: error\n"); return reply(MFC_R2H_ERR, 100); }

	/* The given buffer is still a reference: only show something */
	if (in->used >> idx & 1) {
		if (!show(in, &status, MFC_D_STATUS_DISPLAY_ONLY)) {
			if (__builtin_popcountll(in->used) < (int)in->num_dpb)
				BUG("buffer %d is still in use (%#lx)\n", idx, (long)in->used);
			/* free a reference, like a sliding window would do later */
			if (in->nrefs) memmove(in->refs, in->refs + 1, --in->nrefs * sizeof(int));
			status = MFC_D_STATUS_DISPLAY_ONLY;
		}
		update_used(in);
		wr(MFC_D_DISPLAY_STATUS, status);
		return reply(MFC_R2H_FRAME_DONE, 0);
	}

	d = input(&n);
	if (!d)
		return reply(MFC_R2H_ERR, 14);
	if (header(in->codec, d, n, &h) && (h.w != in->w || h.h != in->h || h.depth != in->depth)) {
		free(d);
		wr(MFC_D_DISPLAY_STATUS, 1 << 4);
		return reply(MFC_R2H_FRAME_DONE, 0);
	}

	in->addr[idx] = rd(MFC_D_PLANE_DPB(0, idx));
	if (rd(MFC_D_PLANE_DPB(1, idx)) != in->addr[idx] + in->psize[0])
		BUG("chroma address\n");
	pkt = av_packet_alloc();
	/* libavcodec has not seen the parameter sets yet */
	av_new_packet(pkt, in->nps + n);
	if (in->nps)
		memcpy(pkt->data, in->ps, in->nps);
	memcpy(pkt->data + in->nps, d, n);
	in->nps = 0;
	pkt->pts = pkt->dts = ++in->seq;
	for (i = 0; i < 64 && in->map[i].seq >= 0; i++)
		;
	if (i == 64) { BUG("too many pictures\n"); i = 0; }
	in->map[i].seq = in->seq; in->map[i].idx = idx;
	if (in->draining) { avcodec_flush_buffers(in->av); in->draining = false; }
	ret = avcodec_send_packet(in->av, pkt);
	av_packet_free(&pkt);
	free(d);
	if (ret < 0) {
		in->map[i].seq = -1;
		update_used(in);
		return reply(MFC_R2H_ERR, 101);
	}
	in->waiting |= 1ull << idx;
	in->decoded++;
	if (in->nrefs == REFS) memmove(in->refs, in->refs + 1, --in->nrefs * sizeof(int));
	in->refs[in->nrefs++] = idx;
	wr(MFC_D_DECODED_ADDR, in->addr[idx]);
	wr(MFC_D_DECODED_NAL_SIZE, n);
	fetch(in);
	if (!show(in, &status, MFC_D_STATUS_DECODING_DISPLAY))
		status = MFC_D_STATUS_DECODING_ONLY;
	if (nal_count == f_warn) { fprintf(stderr, "fw: warning\n"); err = 150 | 150 << 16; }
	update_used(in);
	wr(MFC_D_DISPLAY_STATUS, status);
	reply(err ? MFC_R2H_ERR : MFC_R2H_FRAME_DONE, err);
}

static void command(void)
{
	u32 cmd = rd(MFC_HOST2RISC_CMD);
	struct inst *in;
	int i;

	if (!initialised && cmd != MFC_H2R_SYS_INIT && cmd != MFC_H2R_WAKEUP)
		BUG("command %u before the start\n", cmd);
	switch (cmd) {
	case MFC_H2R_SYS_INIT:
		if (rd(MFC_CONTEXT_MEM_SIZE) != 0x7800 || !rd(MFC_CONTEXT_MEM_ADDR))
			BUG("common context\n");
		for (i = 0; i < MAX_INST; i++)
			inst_free(&inst[i]);
		initialised = true;
		asleep_state = false;
		wr(MFC_HW_VERSION, 0x14020100);
		wr(MFC_FW_VERSION, 0x210921);
		return reply(MFC_R2H_SYS_INIT, 0);
	case MFC_H2R_OPEN_INSTANCE: return cmd_open();
	case MFC_H2R_SEQ_HEADER: return cmd_header();
	case MFC_H2R_INIT_BUFFERS: return cmd_buffers();
	case MFC_H2R_NAL_START: return cmd_frame(false);
	case MFC_H2R_LAST_FRAME: return cmd_frame(true);
	case MFC_H2R_CLOSE_INSTANCE:
		in = get();
		if (!in) return;
		fprintf(stderr, "fw: instance closed, %ld decoded, %ld shown\n", in->decoded, in->shown);
		inst_free(in);
		return reply(MFC_R2H_CLOSE_INSTANCE, 0);
	case MFC_H2R_DPB_FLUSH:
		in = get();
		if (!in) return;
		if (!in->buffers) BUG("flush without buffers\n");
		forget(in);
		in->num_seen = 0;
		update_used(in);
		return reply(MFC_R2H_DPB_FLUSH, 0);
	case MFC_H2R_SLEEP:
		asleep_state = true;
		initialised = false;
		return reply(MFC_R2H_SLEEP, 0);
	case MFC_H2R_WAKEUP:
		if (!asleep_state) { BUG("wakeup without sleep\n"); return reply(MFC_R2H_ERR, 15); }
		asleep_state = false;
		initialised = true;
		return reply(MFC_R2H_WAKEUP, 0);
	}
	BUG("unknown command %u\n", cmd);
	reply(MFC_R2H_ERR, 1);
}

int main(void)
{
	u32 ev;

#define E(name, var) if (getenv(name)) var = atol(getenv(name))
	E("FW_HANG", f_hang); E("FW_EXC", f_exc); E("FW_ERR", f_err); E("FW_WARN", f_warn); E("FW_DELAY", f_delay); E("FW_ERRFROM", f_errfrom);
	av_log_set_level(AV_LOG_ERROR);
	simfd = open("/dev/mfc-sim", O_RDWR);
	memfd = open("/dev/mem", O_RDWR);
	if (simfd < 0 || memfd < 0) { perror("open"); return 1; }
	regs = mmap(NULL, 0x10000, PROT_READ | PROT_WRITE, MAP_SHARED, simfd, 0);
	if (regs == MAP_FAILED) { perror("mmap"); return 1; }
	setvbuf(stderr, NULL, _IOLBF, 0);
	while (read(simfd, &ev, 4) == 4) {
		if (ev & 4) {
			initialised = false;
			if (!(ev & 3)) continue;
		}
		if (ev & 1) {
			if (rd(MFC_RISC_NONSECURE_BASE) != 0x10000000) BUG("firmware base\n");
			if (rd(MFC_OFF)) BUG("start with MFC_OFF\n");
			initialised = false;
			reply(MFC_R2H_FW_STATUS, 0);
			if (!(ev & 2)) continue;
		}
		if (ev & 2)
			command();
	}
	(void)powered_seen; (void)naks;
	return 0;
}
