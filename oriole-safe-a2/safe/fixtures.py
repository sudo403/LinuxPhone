from . import installer as m

def lab_facts():
    d=dict(id='fixed',product='oriole',build=m.BUILD,bootloader=m.BL,radio=m.RADIO,locked=False,
           slot='a',transport='fastboot',userspace='no',slot_count=2,usb='qualified',
           verified='orange',vbstate='unlocked',virtual_ab='true',dynamic='true',
           snapshot='none',ota='idle',shared_state='verified',backup='verified',
           boot_control='qualified',set_compatibility='qualified',battery=85,
           sizes={p+'_'+s:128 for p in m.STOCK for s in 'ab'})
    for s in 'ab':
        d.update({'arb_'+s:'compatible','bl_'+s:m.BL,'radio_'+s:m.RADIO,
                  'successful'+s:'yes','unbootable'+s:'no','retry-count'+s:'3'})
    return d
