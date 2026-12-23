/* Nachgebildete ACPM-Firmware und Aufrufer. Aufruf: sim <Länge> <nowait 0|1> <Sekunden> [langsam] */
int fehler;
static struct acpm_info info; static struct acpm_chan kanal; static u32 txf, txr, rxf, rxr, *txb, *rxb;
static int L, halt, qfull, hoch; static long wechsel, fragen, falsch, langsam;
static u32 takt[8];		/* Zustand der Firmware: zuletzt gesetzte Rate je Takt */
static unsigned zufall(unsigned *s) { *s = *s * 1103515245u + 12345u; return *s >> 16; }
static void *firmware(void *x)
{
	unsigned s = 7;
	while (!__atomic_load_n(&halt, __ATOMIC_ACQUIRE)) {
		u32 r = readl(&txr), m[4], f;
		if (r == readl(&txf)) { sched_yield(); continue; }
		__ioread32_copy(m, txb + 4 * r, 4);
		if (langsam) usleep(zufall(&s) % langsam); else if (zufall(&s) % 64 == 0) usleep(300);
		if (m[2] == 1) takt[m[0] & 7] = m[1]; else m[1] = takt[m[0] & 7];
		writel((r + 1) % L, &txr);
		f = readl(&rxf);
		if ((f + 1) % L == readl(&rxr)) { __atomic_store_n(&qfull, 1, __ATOMIC_RELEASE); return NULL; }	/* wie FUN_00007c84: bleibt für immer stehen */
		int voll = (f + 1 - readl(&rxr) + L) % L; if (voll > hoch) __atomic_store_n(&hoch, voll, __ATOMIC_RELAXED);
		__iowrite32_copy(rxb + 4 * f, m, 4);
		writel((f + 1) % L, &rxf);
	}
	return NULL;
}
static int schicke(u32 id, u32 rate, int art, bool nowait, u32 *antwort)
{
	u32 c[4] = { id, rate, art, 0 }; struct acpm_xfer x = { 0 };
	x.txd = c; x.txcnt = 4; x.acpm_chan_id = 0;
	if (antwort) { x.rxd = c; x.rxcnt = 4; }
#ifdef MIT_NOWAIT
	x.nowait = nowait;
#endif
#ifdef MIT_ID
	x.nowait_id = id;
#endif
	int r = acpm_do_xfer(&info.handle, &x);
	if (antwort) *antwort = c[1];
	return r;
}
static int nowait;
static void *aufrufer(void *p)
{
	long id = (long)p; unsigned s = id * 77 + 1; u32 a;
	while (!__atomic_load_n(&halt, __ATOMIC_ACQUIRE)) {
		u32 rate = zufall(&s) + 1;
		bool nw = nowait == 2 ? zufall(&s) & 1 : nowait;		/* 2 = zur Laufzeit hin und her */
		if (schicke(id, rate, 1, nw, NULL)) return NULL;
		__atomic_fetch_add(&wechsel, 1, __ATOMIC_RELAXED);
		if (zufall(&s) % 16 == 0) {					/* Rückfrage muss den letzten Wunsch zeigen */
			if (schicke(id, 0, 2, false, &a)) return NULL;
			__atomic_fetch_add(&fragen, 1, __ATOMIC_RELAXED);
			if (a != rate) __atomic_fetch_add(&falsch, 1, __ATOMIC_RELAXED);
		}
	}
	return NULL;
}
int main(int c, char **v)
{
	pthread_t f, t[5]; L = atoi(v[1]); nowait = atoi(v[2]); langsam = c > 4 ? atoi(v[4]) : 0;
	txb = calloc(L, 16); rxb = calloc(L, 16);
	kanal.acpm = &info; kanal.qlen = L; kanal.mlen = 16; kanal.poll_completion = true;
	kanal.tx = (struct acpm_queue){ &txr, &txf, txb }; kanal.rx = (struct acpm_queue){ &rxr, &rxf, rxb };
	pthread_mutex_init(&kanal.tx_lock.m, NULL); pthread_mutex_init(&kanal.rx_lock.m, NULL);
	for (int i = 0; i < ACPM_SEQNUM_MAX; i++) { kanal.rx_data[i].cmd = calloc(4, 4); kanal.rx_data[i].cmdcnt = 4; }
	info.chans = &kanal; info.num_chans = 1;
	pthread_create(&f, NULL, firmware, NULL);
	for (long i = 0; i < 5; i++) pthread_create(&t[i], NULL, aufrufer, (void *)i);
	for (int i = 0; i < atoi(v[3]) * 100 && !__atomic_load_n(&qfull, __ATOMIC_ACQUIRE); i++) usleep(10000);
	int q = __atomic_load_n(&qfull, __ATOMIC_ACQUIRE); __atomic_store_n(&halt, q, __ATOMIC_RELEASE);
#define z(x) __atomic_load_n(&x, __ATOMIC_RELAXED)
	printf("Länge %2d nowait %d: %s, %ld Wechsel, %ld Rückfragen, %ld falsch, höchster Füllstand %d, %d Fehlermeldungen\n", L, nowait,
	       q ? "QFULL, Firmware steht" : "gut", z(wechsel), z(fragen), z(falsch), z(hoch), z(fehler));
	fflush(stdout); _exit(q || falsch || fehler);
}
