#!/bin/bash
cd ~/nacht/mfc/sim
make -C ../linux O=../vm ARCH=x86_64 LLVM=1 M=$PWD modules 2>&1 | grep -iE "error|warning|MODPOST|LD \[M\]"
gcc -O2 -g -Wall -Wextra -o fw-sim fw-sim.c $(pkg-config --cflags --libs libavcodec libavutil)
gcc -O2 -Wall -Wextra -o v4l2-client v4l2-client.c -lpthread
