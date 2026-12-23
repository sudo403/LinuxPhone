#!/bin/sh
# kernel-bau.sh <pkgrel> <patchdatei> "<Kurztext>" [neu]: Arbeitsstand in linux-k4 in den letzten Kernel-Commit
# übernehmen (mit "neu": HEAD ist schon ein neuer Commit), als <patchdatei> ins Kernelpaket exportieren,
# pkgrel setzen, Prüfsummen, pmaports-Commit, Bau in tmux pixel6-build abwarten. Außerhalb der Sandbox.
# BEREICH=<von>..HEAD exportiert statt des letzten Commits alle Commits des Bereichs in die eine Patchdatei.
set -e
R=$1; P=$2; M=$3; B=$(cd "$(dirname "$0")/.." && pwd); K=$B/pmaports/device/testing/linux-postmarketos-gs101
T="Co-Authored-By: ${KI_AUTOR:-Claude Opus 5.5} <noreply@anthropic.com>
Claude-Session: (entfernt)
cd $B/linux-k4
[ "$4" = neu ] || { git diff --quiet HEAD || git -c user.email=user@example.org commit -qa --amend --no-edit; }
git format-patch ${BEREICH:--1} --stdout > $K/$P
cd $K; sed -i "s/^pkgrel=.*/pkgrel=$R/" APKBUILD
grep -q "	$P\$" APKBUILD || { l=$(grep -n "^	01[0-9][0-9]-.*\.patch$" APKBUILD | tail -1 | cut -d: -f1); sed -i "${l}a\\	$P" APKBUILD; }
cd $B/pmaports; pmbootstrap checksum linux-postmarketos-gs101 2>&1 | tail -1
git add -A device/testing/linux-postmarketos-gs101
git -c user.email=user@example.org commit -qm "local: Kernel r$R ($M) – erst RAM-Test

$T"
# Verlauf leeren: sonst trifft die Warteschleife eine alte BAU-ENDE-Zeile desselben pkgrel (2026-11-23, r234)
tmux send-keys -t pixel6-build:0.0 "clear" Enter; sleep 1; tmux clear-history -t pixel6-build:0.0
tmux send-keys -t pixel6-build:0.0 "clear; cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax --force linux-postmarketos-gs101; echo BAU-ENDE-r$R \$?" Enter
until tmux capture-pane -p -t pixel6-build:0.0 -S -60 | grep -q "BAU-ENDE-r$R [0-9]"; do sleep 10; done
tmux capture-pane -p -t pixel6-build:0.0 -S -60 | grep -E "BAU-ENDE|rror" | tail -5
ls -la ~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r$R.apk
