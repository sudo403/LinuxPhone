/* QEMU ARM64 only. Synchronous HBA probe finishes before this PID 1. */
.text
.global _start
_start:
	mov	x0, #1
	adr	x1, done
	mov	x2, #15
	mov	x8, #64
	svc	#0
	ldr	x0, =0xfee1dead
	ldr	x1, =0x28121969
	ldr	x2, =0x4321fedc
	mov	x3, #0
	mov	x8, #142
	svc	#0
1:	wfi
	b	1b
done:	.ascii	"NI052 VM PID1!\n"
