# Sucht in AArch64-Code nach Konstanten, die per movz/movn/movk (auch orr-Bitmasken ausgelassen) gebaut werden.
import struct,sys
d=open(sys.argv[1],'rb').read(); lo=int(sys.argv[2],16); hi=int(sys.argv[3],16)
reg={}
for o in range(0,len(d)-3,4):
    w=struct.unpack_from('<I',d,o)[0]
    op=w&0x7f800000; rd=w&31; imm=(w>>5)&0xffff; hw=(w>>21)&3
    if op in (0x52800000,):   # movz
        reg[rd]=imm<<(16*hw); src=o
        v=reg[rd]
    elif op==0x72800000:      # movk
        v=(reg.get(rd,0)&~(0xffff<<(16*hw)))|(imm<<(16*hw)); reg[rd]=v
    else:
        continue
    if lo<=(v&0xffffffff)<hi: print(hex(o),'x%d'%rd,hex(v))
