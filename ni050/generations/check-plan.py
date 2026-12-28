"""Planner deny tests. Synthetic NI050 protocol only."""
from pathlib import Path
import json
import subprocess
import sys

planner = Path(__file__).resolve().with_name('plan52.py')


def call(text, ok, *flags):
    p = subprocess.run([sys.executable, '-B', planner, *flags], input=text,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if (p.returncode == 0) != ok:
        raise ValueError('unexpected verdict')
    if ok:
        answer=json.loads(p.stdout)
        if answer['targets'] or answer['approved_bytes'] or answer['apply'] or answer['decision']!='BLOCKED':
            raise ValueError('unintended allocation')
        return answer


def main():
    report=call(b'',True,'--virtual')
    lines=['UFS 0000 0310 4']
    units=[]
    for lu in range(4):
        disk=[r for r in report['android'] if r['lun']==lu]
        parts=[r for r in disk if r['number']]
        count=disk[-1]['last']+1
        lines.append(f'GEOMETRY {lu} 4096 {count} 0')
        units.extend([f'LU {lu} 4096 {count}',f'GPT {lu} 34 {count-35}'])
        units.extend(f'PART {lu} {p["number"]} {p["first"]} {p["last"]} {p["name"]}' for p in parts)
        units.append(f'END {lu} {len(parts)}')
    sample=''.join('NI050 '+row+'\n' for row in lines+units+['COMPLETE']).encode()
    if not call(sample,True,'--capture')['match_A2']:
        raise ValueError('A2 label mismatch')
    if call(sample.replace(b' boot_a\n',b' unknown\n'),True,'--capture')['match_A2']:
        raise ValueError('unknown label was accepted')
    invalid=[b'',sample+sample,sample[:-10],sample+b'NI050 STOP inventory\n',
             sample.replace(b'LU 0 4096',b'LU 0 512'),sample.replace(b'END 0 27',b'END 0 28'),
             sample.replace(b'PART 0 2 ',b'PART 0 1 '),sample.replace(b' boot_a\n',b' secret\n'),
             sample.replace(b'GPT 0 34 ',b'GPT 0 0 '),b' '*((8<<20)+1)]
    for raw in invalid:
        call(raw,False,'--capture')
    call(sample,False,'--capture','--apply')
    call(sample,False,'--capture','--target','fixture')
    print(f'PASS 3 plans without allocation, {len(invalid)} invalid inputs, 2 forbidden options')


if __name__=='__main__':
    main()
