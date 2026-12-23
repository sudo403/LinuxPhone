// SPDX-License-Identifier: GPL-2.0
/* preload-exec - sets LD_PRELOAD inside the bionic chroot and starts the program
 * (Pixel 6). Usage: preload-exec <lib.so> <program> [arguments...] */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	if (argc < 3) {
		fprintf(stderr, "Usage: %s <lib.so> <program> [args]\n", argv[0]);
		return 2;
	}
	setenv("LD_PRELOAD", argv[1], 1);
	execv(argv[2], argv + 2);
	perror("execv");
	return 1;
}
