"""Check the offline report, media hashes and references without a browser."""
from pathlib import Path
import subprocess as sp, json, re, hashlib, base64
o=Path(__file__).resolve().parents[4]/'outputs/oriole-interactive-06.0'
d=json.loads((o/'manifest.json').read_text())
s=(o/'index.html').read_text()
assert d['revision']==(o/'REVISION').read_text().strip() and d['revision'] in s
assert not [u for u in re.findall('href="(.*?)"',s) if not (u.startswith('https:') or (o/u).is_file() or u.startswith('#') and 'id="'+u[1:]+'"' in s)]
assert not re.findall('(?:/home/|BEGIN .*PRIVATE KEY|[a-z0-9]+@gmail.com)',s)
urls=re.findall('<img src="data:image/png;base64,(.*?)"',s)
assert len(urls)>=5
assert all(hashlib.sha256(base64.b64decode(x)).hexdigest() in [v['sha256'] for k,v in d['files'].items() if k.endswith('.png')] for x in urls)
sp.run(['node','--check'],input=s.split('<script>')[1].split('</script>')[0],text=True,check=True)
print('PASS links, report, scripts, screenshots',len(urls),s.count('<table>'))
