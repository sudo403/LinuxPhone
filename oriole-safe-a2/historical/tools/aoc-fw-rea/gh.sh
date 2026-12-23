#!/bin/sh
# gh.sh <programm> <Skript.java> <args...> : Ghidra-Skript auf einer HAL-Bibliothek (Projekt proj-hal) ausführen
D=/home/user/Projekte/Pixel6/quellen/aoc-fw-rea
P=$1; S=$2; shift 2
/opt/ghidra/support/analyzeHeadless $D/proj-hal hal -process $P -noanalysis -readOnly -scriptPath /home/user/Projekte/Pixel6/tools/aoc-fw-rea -postScript $S "$@" 2>&1 | grep -E "ERROR|Exception" | head -5
