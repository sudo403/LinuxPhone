"""Execute the actual power shell with a virtual clock and no GPU binary."""
import subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
script=(here/'mobile/startup/nura-diagnostic').read_text().replace('cd /run/nura','cd "$1"').replace('/proc/uptime','uptime').replace('SECONDS','clock').replace('exec sleep infinity','exit 0')
for case,want in [('good',0),('denied',77),('stale',77)]:
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);(d/'ux').mkdir();(d/'mode').write_text('power')
        prefix='''clock=1;us=1000000
function sample(){
 printf '%d.%02d 0\\n' "$((us/1000000))" "$(((us%1000000)/10000))" > uptime
 if [[ $case != stale || $us -lt 18000000 ]];then
  printf '%d %d 250 35000 0 0 851000 0\\n' "$us" "$allowed" > metrics
 fi
}
function sleep(){
 if [[ $1 == .25 ]];then us=$((us+250000));else [[ $1 == 18 ]] || exit 90;us=$((us+18000000));fi
 clock=$((us/1000000));sample
}
cd "$1";sample
'''
        (d/'test').write_text(prefix+script)
        subprocess.run(['bash','-c','case=$2;allowed=1;[[ $case != denied ]] || allowed=0;source "$1/test"', 'test',str(d),case],check=True,timeout=3)
        assert int((d/'ux/status').read_text())==want
        assert not (d/'ux/probe').exists()
        if not want:assert int((d/'uptime').read_text().split('.')[0])>=19
print('PASS actual Power Probe shell: 18s virtual observation, no GPU invocation, denied caps and stale final sample fail closed')

# Compile the exact receiver validation expression: power is an offline mode.
source=(here/'receive03.c').read_text()
condition=source[source.index('  if(sscanf(buf,'):source.index('  s->power351=')]
condition=condition.replace('return FAIL31(s,RX31,"Session",0);','return 0;')+'return 1;'
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    c='#include <stdio.h>\n#include <string.h>\n#include <assert.h>\nstatic int valid(const char *buf){struct{int bounded39;} state,*s=&state;char mode[12],pin[8],enc[69],extra,prev[128]={0};'+condition+'}\nint main(void){char b[256];const char*m[]={"power","probe","display","goff","safe","offline","thermA","thermB","thermC","thermD","thermG","devfreq"};for(int i=0;i<12;i++){snprintf(b,sizeof b,"%s 123456 -",m[i]);assert(valid(b));snprintf(b,sizeof b,"%s 123456 %068d",m[i],0);assert(!valid(b));}assert(!valid("power 12345 -"));assert(!valid("other 123456 -"));puts("PASS exact receiver power/offline key refusal and mode/PIN validation");}\n'
    (d/'guard.c').write_text(c)
    subprocess.run(['clang','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(d/'guard.c'),'-o',str(d/'guard')],check=True)
    subprocess.run([str(d/'guard')],check=True)
