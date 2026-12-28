"""Reference model with the exact two-copy publish protocol used by selector.sh."""
from itertools import product

A,PENDING,SPENT,B='0:A:-:0','1:A:B:1','2:A:B:0','3:B:-:0'
STATES=(A,PENDING,SPENT,B)
RESCUE='Rescue'


def select(pair,verified,spend_writes=2):
    if pair[0]!=pair[1] or pair[0] not in STATES:return RESCUE,pair
    state=pair[0]
    if state==PENDING:
        if spend_writes==0:return RESCUE,pair
        if spend_writes==1:return RESCUE,(SPENT,PENDING)
        pair=(SPENT,SPENT)
        if 'B' in verified:return 'trial',pair
    stable='B' if state==B else 'A'
    return (stable if stable in verified else RESCUE),pair


def test():
    cases=0
    for pair in product((*STATES,None,'invalid'),repeat=2):
        for good in [set(),{'A'},{'B'},{'A','B'}]:
            for writes in (0,1,2):
                choice,after=select(pair,good,writes)
                cases+=1
                if pair[0]!=pair[1] or pair[0] not in STATES:assert choice==RESCUE
                if choice in ('A','B'):assert choice in good
                if choice=='trial':
                    assert 'B' in good and writes==2 and pair==(PENDING,PENDING)
                    assert after==(SPENT,SPENT)
                    for damaged in (*STATES,None,'invalid'):
                        for variant in [(damaged,SPENT),(SPENT,damaged)]:
                            assert select(variant,good)[0]!='trial'
                elif writes<2 and pair==(PENDING,PENDING):
                    assert choice==RESCUE
                elif pair==(B,B) and 'B' not in good:assert choice==RESCUE
    print(f'PASS {cases} combinations, including stale and torn spent copies')


if __name__=='__main__':test()
