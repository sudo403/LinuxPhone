// Minimal offline DOM harness. Exercise all selectors without a browser.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert');
const page = fs.readFileSync('index.html','utf8');
const ctx = {
  document: {getElementById(k){return this[k] ??= {add(){},value:0}},querySelectorAll(){return []}},
  Option: class{},assert
};
vm.runInNewContext(page.split('<script>')[1].split('</script>')[0]+`
assert.equal(data.length,18);
assert.equal(data.reduce((s,x)=>s+x.rows.length,0),2233);
assert.equal(data.reduce((s,x)=>s+x.flight.length,0),123);
assert.equal(data.reduce((s,x)=>s+x.policy.length,0),228);
for(let i=0;i<data.length;i++){
  run.value=i;
  for(let j=0;j<7;j++){
    zone.value=j; win.value=j%6; peak();
    assert(!/NaN|undefined/.test($('plots').innerHTML));
    assert($('plots').innerHTML.includes('<svg'));
  }
}
`,ctx);
console.log('PASS 18 × 7 selections');
