/*
 * startlog: schreibt beim Start jede Kernelmeldung sofort und ohne Puffer auf die Platte (Suche nach dem Startabbruch,
 * docs/2026-12-22-r331-kaltstart.md). Aufruf: startlog <Ordner> [Sekunden, Vorgabe 40]
 *
 * <Ordner>/laufend liegt immer fertig angelegt und mit Nullen gefüllt da; geschrieben wird nur in vorhandene Blöcke
 * (O_DIRECT|O_DSYNC), damit kein Eintrag im Dateisystem nötig ist. Nach <Sekunden> wird daraus gut-<Zeit>-<Start>.log. Steht beim
 * Start schon etwas in "laufend", ist der vorige Start abgebrochen: es wird abbruch-….log.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define BLOCK 4096
#define BLOECKE 1024	/* 4 MiB */

static char dir[200], cur[256];

static void setze(const char *p, const char *w)
{
	int fd = open(p, O_WRONLY | O_CLOEXEC);

	if (fd < 0 || write(fd, w, strlen(w)) < 0)
		fprintf(stderr, "startlog: %s: %s\n", p, strerror(errno));
	if (fd >= 0)
		close(fd);
}

static double jetzt(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

static void ablegen(const char *art)
{
	char neu[400], id[16] = "?", z[32];
	time_t t = time(NULL);
	int fd = open("/proc/sys/kernel/random/boot_id", O_RDONLY);

	if (fd >= 0) {
		if (read(fd, id, 8) == 8)
			id[8] = 0;
		close(fd);
	}
	strftime(z, sizeof(z), "%Y%m%d-%H%M%S", localtime(&t));
	snprintf(neu, sizeof(neu), "%s/%s-%s-%s.log", dir, art, z, id);
	rename(cur, neu);
}

static int anlegen(void)
{
	static char null[64 * BLOCK];
	int fd = open(cur, O_WRONLY | O_CREAT | O_TRUNC, 0600), i;

	if (fd < 0)
		return -1;
	for (i = 0; i < BLOECKE / 64; i++)
		if (write(fd, null, sizeof(null)) != sizeof(null))
			break;
	fsync(fd);
	close(fd);
	fd = open(dir, O_RDONLY | O_DIRECTORY);
	if (fd >= 0) {
		fsync(fd);
		close(fd);
	}
	return i == BLOECKE / 64 ? 0 : -1;
}

int main(int argc, char **argv)
{
	double ende = jetzt() + (argc > 2 ? atof(argv[2]) : 40);
	static char roh[8192];
	struct sched_param sp = { .sched_priority = 10 };
	struct stat st;
	char *b, erst = 0;
	size_t pos = 0;		/* im Block */
	off_t blk = 0;
	int k, fd, schmutz = 0;

	if (argc < 2 || strlen(argv[1]) >= sizeof(dir))
		return 2;
	strcpy(dir, argv[1]);
	snprintf(cur, sizeof(cur), "%s/laufend", dir);
	mkdir(dir, 0700);
	sched_setscheduler(0, SCHED_FIFO, &sp);
	mlockall(MCL_CURRENT);
	setze("/proc/sys/kernel/panic", "20");
	setze("/sys/module/kernel/parameters/initcall_debug", "Y");	/* Ende jedes Treiberstarts (dd.c) */
	setze("/proc/dynamic_debug/control", "func really_probe +p");	/* und sein Beginn */

	fd = open(cur, O_RDONLY);
	if (fd >= 0) {
		if (read(fd, &erst, 1) != 1)
			erst = 0;
		fstat(fd, &st);
		close(fd);
	}
	if (erst)
		ablegen("abbruch");
	if (fd < 0 || erst || st.st_size != (off_t)BLOCK * BLOECKE)
		if (anlegen())
			return 1;

	b = aligned_alloc(BLOCK, BLOCK);
	memset(b, 0, BLOCK);
	fd = open(cur, O_WRONLY | O_DIRECT | O_DSYNC);
	k = open("/dev/kmsg", O_RDONLY | O_NONBLOCK);
	if (!b || fd < 0 || k < 0) {
		perror("startlog");
		return 1;
	}
	while (jetzt() < ende && blk < BLOECKE) {
		ssize_t n = read(k, roh, sizeof(roh) - 1);

		if (n > 0) {
			/* "prio,nr,zeit_us,-;Text\n KEY=…" -> "[zeit] Text\n" */
			char zeile[1200], *t, *e;
			unsigned long long us = 0;
			size_t l, i;

			roh[n] = 0;
			t = strchr(roh, ';');
			if (!t)
				continue;
			sscanf(roh, "%*[^,],%*[^,],%llu", &us);
			e = strchr(++t, '\n');
			if (e)
				*e = 0;
			l = snprintf(zeile, sizeof(zeile), "[%5llu.%06llu] %.1100s\n", us / 1000000, us % 1000000, t);
			for (i = 0; i < l && blk < BLOECKE; i++) {
				b[pos++] = zeile[i];
				schmutz = 1;
				if (pos == BLOCK) {
					if (pwrite(fd, b, BLOCK, blk * BLOCK) != BLOCK)
						perror("startlog: pwrite");
					memset(b, 0, BLOCK);
					pos = schmutz = 0;
					blk++;
				}
			}
			continue;
		}
		if (n < 0 && errno == EPIPE)	/* überholt: Lücke, weiterlesen */
			continue;
		if (schmutz) {			/* alles gelesen: sofort schreiben */
			if (pwrite(fd, b, BLOCK, blk * BLOCK) != BLOCK)
				perror("startlog: pwrite");
			schmutz = 0;
			continue;
		}
		poll(&(struct pollfd){ .fd = k, .events = POLLIN }, 1, 200);
	}
	setze("/sys/module/kernel/parameters/initcall_debug", "N");
	setze("/proc/dynamic_debug/control", "func really_probe -p");
	close(fd);
	ablegen("gut");
	return anlegen() ? 1 : 0;
}
