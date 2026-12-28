// SPDX-License-Identifier: GPL-2.0-only
/* Consume a trusted receiver's NMEA stream. Never echo messages or positions. */
#define _GNU_SOURCE
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double now(void)
{
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t))
		exit(2);
	return t.tv_sec + t.tv_nsec / 1000000000.;
}

static int decimal(const char *s, size_t digits)
{
	return digits && (s[digits] == '\0' ||
			  (s[digits] == '.' && s[digits+1] &&
			   !s[digits+1+strspn(s+digits+1, "0123456789")]));
}

static int field(const char *s, int lon)
{
	size_t n = strspn(s, "0123456789");
	if (n != (size_t)(lon ? 5 : 4) || !decimal(s, n))
		return 0;
	double v = strtod(s, NULL);
	return v <= (lon ? 18000 : 9000) && fmod(v, 100) < 60;
}

static int fix(char *line, unsigned *sats, double *hdop)
{
	char *sum = strchr(line, '*');
	if (!sum || line[0] != '$' || strlen(sum) != 3 ||
	    strspn(sum+1, "abcdefABCDEF0123456789") != 2)
		return 0;
	*sum = 0;
	unsigned crc = 0;
	for (char *p = line+1; *p; p++)
		crc ^= (unsigned char)*p;
	if (crc != strtoul(sum+1, NULL, 16))
		return 0;
	char *p = line, *f[15];
	for (unsigned i = 0; i < 15; i++)
		if (!(f[i] = strsep(&p, ",")))
			return 0;
	if (p || (strcmp(f[0], "$GPGGA") && strcmp(f[0], "$GNGGA")) ||
	    strspn(f[1],"0123456789") != 6 || !decimal(f[1], 6) ||
	    atoi(f[1]) / 10000 > 23 || atoi(f[1]) / 100 % 100 > 59 || atoi(f[1]) % 100 > 60 ||
	    !field(f[2], 0) || !field(f[4], 1) ||
	    (strcmp(f[3], "N") && strcmp(f[3], "S")) ||
	    (strcmp(f[5], "E") && strcmp(f[5], "W")) ||
	    strlen(f[6]) != 1 || !strchr("1245", *f[6]) ||
	    !*f[7] || strlen(f[7]) > 2 || strspn(f[7],"0123456789") != strlen(f[7]) ||
	    !decimal(f[8], strspn(f[8], "0123456789")))
		return 0;
	*sats = atoi(f[7]);
	*hdop = strtod(f[8], NULL);
	return *sats > 0 && *hdop > 0 && *hdop < 100;
}

int main(void)
{
	double start = now(), first = 0, last = 0, hdop = 0;
	unsigned sats = 0, n = 0;
	char line[128];
	while (fgets(line, sizeof(line), stdin)) {
		unsigned visible;
		double dilution;
		if (!strchr(line, '\n')) {
			int ch;
			while ((ch = getchar()) != '\n' && ch != EOF) {}
			continue;
		}
		line[strcspn(line, "\r\n")] = 0;
		if (!fix(line, &visible, &dilution))
			continue;
		last = now();
		if (!n++)
			first = last;
		hdop = dilution;
		sats = visible;
	}
	if (ferror(stdin) || !n)
		return 1;
	printf("{\"fixes\":%u,\"seconds_to_first\":%.3f,\"satellites_used\":%u,"
	       "\"hdop\":%.2f,\"mean_interval_s\":%.3f}\n", n, first-start, sats, hdop,
	       n > 1 ? (last-first)/(n-1) : 0);
	return 0;
}
