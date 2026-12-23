from pathlib import Path
p=Path('safe/installer.py')
s=p.read_text().replace('class Stop(Exception):\n    pass','from .errors import Stop')
Path('safe/errors.py').write_text('class Stop(Exception):\n    """Operation intentionally denied."""\n')
s=s.replace("        if o.factory:\n            check_factory(o.factory)","""        report=None
        if o.factory:
            from .recovery import reference
            check_factory(o.factory)
            report=reference(o.factory)
            if session:
                session.append('verified','stock-chain')""")
s=s.replace("        if o.mode=='inspect':","""        if session:
            session.append('observation',digest(encode(d)))
        if o.mode=='inspect':""")
s=s.replace("        token=digest(encode([d,steps,FACTORY]))","        token=digest(encode([d,steps,FACTORY,report,issues]))")
s=s.replace("        if o.mode=='dry-run':","""        if report:
            output['reference']=report
        if o.mode=='dry-run':""")
s=s.replace("                *['restore:'+p+'_a' for p in STOCK],","                *['check-reference:'+p for p in STOCK],\n                'stop-before-target-selection',")
s=s.replace("        return 2 if o.mode=='validate' else 0\n    finally:","""        return 2 if o.mode=='validate' else 0
    except Exception as exc:
        if session:
            session.append('error',type(exc).__name__)
        raise
    finally:""")
p.write_text(s)
