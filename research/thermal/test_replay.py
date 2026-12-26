import os
import random
import subprocess
import tempfile
import unittest
from replay import BASE, from_report, Current, Path, Z, load, replay


def sample(t,p,bat=25):
    return dict.fromkeys(Z,p) | dict(t=t,bat=bat,limited=0)


class TestPolicy(unittest.TestCase):
    def test_worker_resolution(self):
        matches=[]
        for r in from_report():
            a=Current()
            for row in r['flight']:
                level=a.step(row[0],max(row[1:5]),25)
                matches.append(level==row[9])
        self.assertEqual((sum(matches),len(matches)),(116,123))

    def test_gap(self):
        s=[sample(1,35),sample(2,43),sample(4,55)]
        replay(s)
        self.assertEqual(s[1]['m1'],43)
        self.assertNotIn('m1',s[2])
        self.assertNotIn('dp',s[2])

    def test_fast_stop(self):
        s=[sample(i,35) for i in range(1,63)]+[sample(63,92)]
        replay(s)
        self.assertLess(s[-1]['m60'],36)
        self.assertEqual(s[-1]['max60'],92)
        self.assertTrue(s[-1]['hard'] and s[-1]['Cstop'])

    def test_spike_and_hold(self):
        s=[sample(i,x) for i,x in enumerate([35,73,37,70,71,73],1)]
        replay(s)
        self.assertTrue(s[1]['gpuStop'])
        self.assertEqual([b['Cstop'] for b in s],[False]*5+[True])

    def test_failure(self):
        s=[sample(1,35),sample(2,None),sample(3,35,46)]
        replay(s)
        self.assertTrue(s[1]['hard'] and s[2]['hard'])
        self.assertEqual(s[1]['A'],3)

    def test_c_reference(self):
        # Compile only the pure function, excluding ALL file I/O in thermal35.h.
        h=(BASE/'../../oriole-safe-a2/lab/interactive/thermal35.h').read_text()
        pure=h[h.index('enum { NORMAL35'):h.index('struct write351')]
        source='#include <stdint.h>\n#include <stdio.h>\n'+pure+'''
int main(void){
 struct heat35 h={0}; int p,b,i,l; unsigned long long us;
 while(scanf("%llu%d%d%d%d",&us,&p,&b,&i,&l)==5){
   int level=transition35(&h,p,0,b,0,i,l,us);
   printf("%d %d\\n",level,h.rate);
 }
}
'''
        rng=random.Random(101)
        a=Current()
        us=0
        commands=[]
        expected=[]
        for j in range(2500):
            us+=rng.choice([50000,250123,1000000,1500000,1500001])
            p,b,i,l=(rng.randint(30,95),rng.randint(280,460),int(j%49==0),int(j%29==0)) if j%100<40 else (31,275,0,0)
            commands.append(f'{us} {p*1000} {b} {i} {l}\n')
            level=a.step(us/1e6,p,b/10,i,l)
            expected.append(f'{level} {a.rate}')
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'reference'
            subprocess.run(['cc','-x','c','-','-o',exe],input=source,text=True,check=True)
            result=subprocess.check_output([exe],input=''.join(commands),text=True)
        self.assertEqual(result.splitlines(),expected)

    @unittest.skipUnless('NI_LOGS' in os.environ,'historical corpus not supplied')
    def test_archive(self):
        data=load(Path(os.environ['NI_LOGS']))
        self.assertEqual(len(data),18)
        self.assertEqual(data,from_report())
        self.assertEqual(sum(len(d['s']) for d in data),2233)
        self.assertEqual(sum(len(d['flight']) for d in data),123)
        runs={d['id']:d for d in data}
        b=runs['pati_ndl']['s'][-1]
        self.assertEqual((b['t'],b['mask'],b['p'],b['gpu_busy'],b['freq'][6]),(147.488134,128,73,6,2802))
        self.assertNotIn('m30',b)
        self.assertTrue(b['gpuStop'] and not b['Cstop'])
        self.assertEqual([b['t'] for d in data for b in d['s'] if b['hard']],[304.58])
        for name,n in [('jrpod4jm',5),('80j8hujh',7)]:
            self.assertEqual(sum(x[6]==1 and x[7]<0 for x in runs[name]['ops']),n)


if __name__=='__main__':
    unittest.main()
