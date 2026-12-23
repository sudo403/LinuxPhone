#!/bin/sh
# g.sh <Skript.java> <args...> : Ghidra-Skript auf dem analysierten AoC-A32-Abbild ausführen
D=/home/user/Projekte/Pixel6/quellen/aoc-fw-rea
S=$1; shift
/opt/ghidra/support/analyzeHeadless $D/proj aoc -process a32.elf -noanalysis -scriptPath /home/user/Projekte/Pixel6/tools/aoc-fw-rea -postScript $S "$@" 2>&1 | grep -E "^INFO  $S|REF |ERROR|Exception" | sed "s/^INFO  $S> //; s/ (GhidraScript) *$//"
