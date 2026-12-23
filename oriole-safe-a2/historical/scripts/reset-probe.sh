#!/bin/sh
# Phase 5c, Reset-Messung: Welche Register löschen die Software-Resets von
# DECON0 (GLOBAL_CON.SRESET), DSC0/1 (DSC_CONTROL_1.DSC_SW_RESET) und
# DPU_DMA/DPP L0 (RDMA_ENABLE.IDMA_SRESET, DPP_COM_SWRST_CON.DPP_SRESET)?
# Liest die Anzeigeregister vor und nach jedem Reset mit dpu-regdump.py.
#
# NUR bei Display aus (Phosh, DSIM-Zustand „aus“) und als root auf dem Handy:
#   sudo sh ~/reset-probe.sh ~/reset-probe
# Danach ist die Anzeige bis zum Neustart tot – sofort neu starten.
# Zugriffe nur auf DECON, DECON_SUB, DPU_DMA, DPP (non-secure, Logbuch
# 2026-10-13). Niemals PMU, SysMMU oder CMU_DISP.
set -e
OUT=${1:-/home/user/reset-probe}
DUMP="python3 /home/user/dpu-regdump.py"
BLK="DECON0 DECON_WIN DECON0_WINCON DECON_SUB DPU_DMA_L0 DPP_L0"

GLOBAL_CON=0x1C300020
SHD_REG_UP_REQ=0x1C300050
DSC0_CONTROL_1=0x1C320004
DSC1_CONTROL_1=0x1C321004
RDMA_ENABLE=0x1C0B0000
DPP_COM_SWRST_CON=0x1C0D0004

# letzte Zahl der Zeile mit der Adresse („Value at address …: 0x…“ bzw. „Read at …“)
rd() { devmem2 "$1" w | awk '/[Aa]ddress/ { v = $NF } END { print v }'; }
wr() { devmem2 "$1" w "$(printf 0x%08X "$2")" >/dev/null; }
log() { echo "$*" | tee -a "$OUT.log"; sync; }
# wartet, bis (Register & Maske) == Wert; höchstens 200 Lesezugriffe
poll() {
	i=0
	while [ $(( $(rd "$1") & $2 )) -ne $(( $3 )) ]; do
		i=$((i + 1))
		[ $i -lt 200 ] || { log "Zeitlimit $1 Maske $2 Wert $3: $(rd "$1")"; return 1; }
	done
	log "$1 nach $i Lesezugriffen: $(rd "$1")"
}
dump() { log "# Dump $1"; $DUMP "$OUT-$1.txt" $BLK 2>/dev/null; sync; }

CLOCK_CON=0x1C305000

state=$(awk '/^Zustand/ { print $2 }' /sys/kernel/debug/gs101-drm/dsim)
[ "$state" = "aus" ] || { echo "DSIM-Zustand '$state' – erst Display aus (Power-Taste)"; exit 1; }
log "Start $(date -Iseconds), DSIM $state, GLOBAL_CON $(rd $GLOBAL_CON)"

# 0. CLOCK_CON (DECON main +0x5000) wurde nie gelesen; die CAL schreibt es
#    (decon_reg_set_clkgate_mode). Hängt das Gerät hier, ist es der Schuldige.
log "lese CLOCK_CON $CLOCK_CON ..."
log "CLOCK_CON = $(rd $CLOCK_CON)"

dump A-vorher

# 1. DECON0 stoppen wie CAL decon_reg_stop_perframe_dsi, sonst sofort aus
wr $GLOBAL_CON $(( $(rd $GLOBAL_CON) & ~0x1 ))
wr $SHD_REG_UP_REQ 0x80100000
if ! poll $GLOBAL_CON 0x10 0; then
	log "per-frame aus reicht nicht: sofort aus"
	wr $GLOBAL_CON $(( $(rd $GLOBAL_CON) & ~0x3 ))
	wr $SHD_REG_UP_REQ 0x80100000
	poll $GLOBAL_CON 0x10 0
fi
# 2. DECON0-Reset (selbstlöschend laut CAL decon_reg_reset)
wr $GLOBAL_CON $(( $(rd $GLOBAL_CON) | 0x10000000 ))
poll $GLOBAL_CON 0x10000000 0 || true
log "CLOCK_CON nach DECON-Reset = $(rd $CLOCK_CON)"
dump B-decon-reset

# 3. DSC0/1-Reset; die CAL setzt das Bit nur – erst lesen, ob es stehen bleibt
wr $DSC0_CONTROL_1 $(( $(rd $DSC0_CONTROL_1) | 0x10000000 ))
wr $DSC1_CONTROL_1 $(( $(rd $DSC1_CONTROL_1) | 0x10000000 ))
log "DSC_CONTROL_1 nach Setzen: $(rd $DSC0_CONTROL_1) $(rd $DSC1_CONTROL_1)"
dump C1-dsc-reset
wr $DSC0_CONTROL_1 $(( $(rd $DSC0_CONTROL_1) & ~0x10000000 ))
wr $DSC1_CONTROL_1 $(( $(rd $DSC1_CONTROL_1) & ~0x10000000 ))
dump C2-dsc-frei

# 4. IDMA- und DPP-Reset L0 (selbstlöschend laut CAL, je ≤ 2 ms)
wr $RDMA_ENABLE $(( $(rd $RDMA_ENABLE) | 0x100 ))
poll $RDMA_ENABLE 0x100 0 || true
wr $DPP_COM_SWRST_CON $(( $(rd $DPP_COM_SWRST_CON) | 0x1 ))
poll $DPP_COM_SWRST_CON 0x1 0 || true
dump D-dpp-reset

log "Fertig $(date -Iseconds) – jetzt neu starten"
