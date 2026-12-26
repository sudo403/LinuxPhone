# Virtual fixture only. No physical interfaces passed to either Python process.
install -d -m 0755 /run/test38
cat >/run/test38/model.py <<'MODEL'
# INCLUDE shadow.py
# INCLUDE arbitration.py
MODEL
cp /run/test38/model.py /run/test38/shadow.py
cat >/run/test38/topology.py <<'CODE'
# INCLUDE topology.py
CODE
cat >/run/test38/capture.py <<'CODE'
# INCLUDE capture.py
CODE
chmod 0444 /run/test38/*.py
read -r pre _ </run/nura/metrics
powerprofilesctl set power-saver
p38=$(powerprofilesctl get)
setpriv --reuid=10000 --regid=10000 --clear-groups --no-new-privs python3 -IB - "$p38" <<'TEST'
import os, runpy, sys, time
assert os.getuid()==10000
sys.path.insert(0,'/run/test38')
from pathlib import Path
from capture import capture
from topology import runtime
audit=runtime(capture(Path('/')))
assert 'GPU Devfreq' in audit['faults'] and 'sensor:big' in audit['faults']
print('TOPOLOGY38_EXPECTED_MISSING',len(audit['faults']))
m=runpy.run_path('/run/test38/model.py')
stock=m['STOCK']
assert sys.argv[1]=='power-saver'
assert m['plan'](sys.argv[1], stock, stock, stock)['ceiling']==m['SAVER']
bridge=m['ProfileBridge']()
assert bridge.change(sys.argv[1],stock,stock,stock,validated=True)['ceiling']==m['SAVER']
assert bridge.change(None,stock,stock,stock)['ceiling']==m['SAVER']
assert bridge.change('balanced',stock,stock,stock)['ceiling']==m['SAVER']
assert m['plan'](None,stock,stock,stock)['state']=='freeze'
a=m['Readback']()
assert a.request(1,100,1277)=='pending'
assert a.observe(1,250100,1745)=='pending'
assert a.observe(1,500100,851)=='external'
s=m['Shadow']()
start=time.process_time_ns()
for i in range(65):
    f=dict(us=i*1000000,now_us=i*1000000,unit='mC',zones=dict.fromkeys(m['ZONES'],32000))
    f['zones']['big']=92000 if i==64 else 35000
    r=s.step(f)
assert r['action']=='STOP' and r['zones']['big']['mean'][60]<40
print('MODEL38_US', (time.process_time_ns()-start)//65000)
TEST
powerprofilesctl set balanced
systemctl restart power-profiles-daemon.service
systemctl is-active --quiet power-profiles-daemon.service
mkfifo /run/test38/in
exec 8<>/run/test38/in
setpriv --reuid=10000 --regid=10000 --clear-groups --no-new-privs python3 -IB /run/test38/model.py <&8 8>&- >/run/test38/result &
shadow_pid=$!
echo '{}' >&8
for i in {1..30}; do [[ -s /run/test38/result ]] && break; sleep .2; done
grep -q INVALID /run/test38/result
kill -KILL "$shadow_pid"
wait "$shadow_pid" || [[ $? == 137 ]]
exec 8>&-
sleep 2
read -r post _ </run/nura/metrics
[[ "$post" != "$pre" ]]
echo SHADOW38_PASS
