// Test the reader script without browser dependencies. Generated anchors are separately audited.
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../tools/flip.html'), 'utf8');
const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('getElementById("deck")'));
const listeners={}, win={}, scroll={}, states=[];
let focus=null;
const target = key => ({focus: () => {focus=key;}});
const reading = Array.from({length:7}, () => ({scrollTop:80}));
const pages = Array.from({length:7}, (_,i) => ({
  scrollTop:80, inert:false, classList:{contains:()=>false},
  querySelector: q => q === '.pg-reading' ? reading[i] : target(i===0 ? q : 'heading:'+i)
}));
const deck = {children:pages, clientWidth:390, scrollLeft:0,
  addEventListener(n,fn){scroll[n]=fn;}, scrollTo(o){this.scrollLeft=o.left;}
};
const location={hash:'#p2',origin:'https://example.invalid'};
const window={};window.parent=window;
vm.runInNewContext(script,{
  document:{body:{classList:{toggle(){}}},documentElement:{classList:{add(){}}},
    getElementById:()=>deck,addEventListener:(n,fn)=>{listeners[n]=fn;}},
  window, location, history:{replaceState:(s,t,url)=>{states.push(url); location.hash=url;}},
  addEventListener:(n,fn)=>{win[n]=fn;}, requestAnimationFrame:fn=>fn(), matchMedia:()=>({matches:false}),
});
assert.equal(deck.scrollLeft,780);
function click(href){
  let prevented=false;
  listeners.click({target:{closest:()=>({getAttribute:()=>href,classList:{contains:()=>href==='#p0'}})},
    preventDefault(){prevented=true;}});
  assert.equal(prevented,true);
}
click('#p3');
assert.equal(focus,'heading:3');
assert.equal(reading[3].scrollTop,0);
assert.equal(states.at(-1),'#p3');
assert.equal(pages[0].inert,true);
assert.equal(pages[3].inert,false);
click('#p0');
assert.match(focus,/#p3/);
assert.equal(reading[0].scrollTop,0);
assert.equal(states.at(-1),'#p0');
deck.scrollLeft=1560;
scroll.scrollend();
assert.equal(states.at(-1),'#p4');
deck.clientWidth=320;
win.resize();
assert.equal(deck.scrollLeft,1280);
console.log('Reader focus, replace-only history, and resize restoration verified.');
