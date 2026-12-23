# Lesend: CMD_AUDIO_INPUT_GET_PARAMETER (0x00eb) an Blöcke/Komponenten – wer antwortet mit 0?
import os, select, struct, time
ctrl = os.open('/dev/acd-audio_input_tuning', os.O_RDWR | os.O_NONBLOCK)
try:
    os.read(ctrl, 0x1400)
except BlockingIOError:
    pass
z = 0
for blk in list(range(128, 141)):
    zeile = []
    for komp in (0, 7, 8, 14, 30):
        z = (z + 1) & 0xff
        os.write(ctrl, struct.pack('<BBHHhBBII', 0, z, 0x12, 0xeb, 0, blk, komp, 0, 0))
        st = None; frist = time.monotonic() + 0.5
        while time.monotonic() < frist:
            r, _, _ = select.select([ctrl], [], [], 0.1)
            if r:
                a = os.read(ctrl, 0x1400)
                if len(a) >= 8 and struct.unpack('<H', a[4:6])[0] == 0xeb:
                    st = struct.unpack('<h', a[6:8])[0]; break
        zeile.append(f'k{komp}:{st}')
    print('Block', blk, ' '.join(zeile), flush=True)
os.close(ctrl)
