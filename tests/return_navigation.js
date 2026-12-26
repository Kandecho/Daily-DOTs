// Test the reader script without browser dependencies. Generated anchors are separately audited.
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../tools/flip.html'), 'utf8');
const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('getElementById("deck")'));
const listeners={}, win={}, scroll={}, states=[];
let focus=null;
const target = key => ({focus: () => {focus=key;}, scrollIntoView() {}});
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
function click(href, detail = 0){
  let prevented=false;
  listeners.click({detail, target:{closest:()=>({getAttribute:()=>href,classList:{contains:()=>href==='#p0'}})},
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
focus = null;
click('#p1', 1);
click('#p0', 1);
assert.equal(focus, null, 'pointer navigation must not focus a heading or the returning TOC link');
console.log('Reader focus, replace-only history, and resize restoration verified.');

{
  // Regression coverage for the site shell, separate from the reader above.
  const shellScript = fs.readFileSync(path.join(__dirname, '../tools/site_navigation.js'), 'utf8');

  function shell(initial = '') {
    const doc = {}, win = {};
    let focus, frame;
    const box = {hidden:false}, status = {hidden:true};
    const fallback = {
      href:'https://example.invalid/Daily-DOTs/edition.html',
      textContent:'Open issue', dataset:{issueDate:'2026-12-25'},
      closest:()=>box, hasAttribute:()=>!!fallback.dataset.latest,
      getAttribute:()=>fallback.dataset.latest
    };
    const panels = ['home', 'research', 'daily', 'daily-archive'].map(id => ({
      id, events: {},
      focus: () => { focus = id + ':panel'; },
      querySelector: q => q === "a[data-reader-src]" ? (id === 'daily' ? fallback : null) :
        ({focus: () => { focus = id; }}),
      querySelectorAll: () => [],
      prepend(el) { frame = el; },
      addEventListener(type, listener) { this.events[type] = listener; },
    }));
    let location = new URL('https://example.invalid/Daily-DOTs/' + initial);
    vm.runInNewContext(shellScript, {
      document: {
        documentElement: {classList: {add() {}}},
        querySelectorAll: () => panels,
        getElementById: () => status,
        createElement: () => ({
          dataset:{}, classList:{add(){}, remove(){}}, events:{},
          addEventListener(type, fn){ this.events[type] = fn; },
          contentWindow:{focus(){ focus = 'reader'; }},
          contentDocument:{getElementById:()=>true, querySelector:()=>({focus(){ focus = 'reader:heading'; }})},
          remove() {}
        }),
        addEventListener(type, listener) { doc[type] = listener; },
      },
      get location() { return location; },
      setTimeout, clearTimeout,
      history: {pushState(_state, _title, url) { location = url; },
                replaceState(_state, _title, url) { location = url; }},
      addEventListener(type, listener) { win[type] = listener; },
      matchMedia: () => ({matches: true}), URL, URLSearchParams, performance: {now: () => 1},
    });
    return {
      current: () => panels.find(p => !p.hidden).id,
      focused: () => focus, box,
      load(ok = true) {
        if (!ok) frame.contentDocument = null;
        frame.events.load();
      },
      restore(hash, fromFrame = false) {
        if (fromFrame) focus = 'daily:iframe';
        location.hash = hash;
        win.popstate();
      },
      drag(panel, pointerType, from, to) {
        const {events} = panels.find(p => p.id === panel);
        const event = {isPrimary: true, button: 0, pointerType, pointerId: 1, clientY: 100};
        events.pointerdown({...event, clientX: from});
        events.pointerup({...event, clientX: to});
      },
      key(key) { win.keydown({key, preventDefault() {}}); },
      link(panel, detail) {
        doc.click({button: 0, detail, preventDefault() {},
          target: {closest: () => ({dataset: {panelLink: panel}})}});
      },
    };
  }

  const mouse = shell();
  mouse.drag('home', 'mouse', 40, 140);
  assert.equal(mouse.current(), 'home', 'selecting text to the right does not navigate');
  mouse.drag('home', 'mouse', 140, 40);
  assert.equal(mouse.current(), 'home', 'selecting text to the left does not navigate');
  assert.equal(shell().focused(), undefined, "initial load leaves the homepage masthead alone");
  const touch = shell();
  touch.drag('home', 'touch', 50, 150);
  assert.equal(touch.current(), 'research');
  assert.equal(touch.focused(), 'research:panel', 'touch does not highlight the Tracking heading');
  touch.drag('research', 'touch', 150, 50);
  assert.equal(touch.current(), 'home');
  assert.equal(touch.focused(), 'home:panel', 'touch return focuses the page, not the masthead');
  touch.drag('home', 'touch', 150, 50);
  assert.equal(touch.current(), 'home', 'keep the readable page until the issue loads');
  assert.ok(touch.box.hidden, 'fallback is not an intermediate page');
  touch.load();
  assert.equal(touch.current(), 'daily');
  assert.equal(touch.focused(), 'reader');
  assert.ok(touch.box.hidden);
  const failed = shell();
  failed.link('daily', 1);
  failed.load(false);
  assert.equal(failed.current(), 'daily');
  assert.equal(failed.box.hidden, false, 'retain both links if the issue fails to load');
  const cancelled = shell();
  cancelled.key('ArrowRight');
  cancelled.restore('#home');
  cancelled.load();
  assert.equal(cancelled.current(), 'home', 'late reader cannot override browser Back');
  const fromKeys = shell();
  fromKeys.key('ArrowRight');
  fromKeys.load();
  assert.equal(fromKeys.focused(), 'reader:heading');
  const historyReturn = shell('#daily');
  historyReturn.load();
  historyReturn.restore('#home', true);
  assert.equal(historyReturn.focused(), 'home:panel', 'history return transfers focus out of the hidden reader');
  const keyboard = shell();
  keyboard.key('ArrowLeft');
  assert.equal(keyboard.current(), 'research');
  keyboard.key('Escape');
  assert.equal(keyboard.current(), 'home');
  assert.equal(keyboard.focused(), 'home', 'keyboard return focuses the new page heading');
  const links = shell('#research');
  links.link('home', 0);
  assert.equal(links.focused(), 'home', 'keyboard link activation retains destination focus');
  const pointerLink = shell();
  pointerLink.link('research', 1);
  assert.equal(pointerLink.current(), 'research', 'pointer links keep working');
  console.log('Homepage mouse drag, touch navigation, and keyboard focus verified.');
}
