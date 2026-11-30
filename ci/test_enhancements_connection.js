'use strict';
// Run the actual UI controller with a deterministic clock and service bridge.
const assert=require('assert'), fs=require('fs'), vm=require('vm');
function app() {
    let now=0, serial=0, closed=false;
    const timers=new Map(), calls=[], elements={}, listeners={};
    const document={hidden:false,activeElement:{id:'close'},hasFocus:()=>true,
        addEventListener:(name,fn)=>{listeners[name]=fn;},
        createTextNode:text=>({nodeValue:text}),
        getElementById:id=>elements[id] || (elements[id]=element(id)),
        createElement:tag=>element('',tag),
        querySelectorAll:()=>Object.values(elements).filter(e=>e.tag==='button')};
    function element(id,tag) {
        const e={id,tag:tag || 'button',hidden:false,disabled:false,offsetParent:{},textContent:'',firstChild:{nodeValue:''},children:[],
            appendChild(child){this.children.push(child);if(child.id)elements[child.id]=child;},
            querySelector(){return this.children[1] || this.firstChild;},
            setAttribute(){},focus(){document.activeElement=this;}};
        return e;
    }
    const schedule=(fn,ms,repeat)=>{const id=++serial;timers.set(id,{fn,at:now+ms,repeat});return id;};
    const context={document,console,performance:{now:()=>now},
        setTimeout:(fn,ms)=>schedule(fn,ms,0),clearTimeout:id=>timers.delete(id),
        setInterval:(fn,ms)=>schedule(fn,ms,ms),
        requestAnimationFrame:fn=>schedule(()=>fn(now),16,0),cancelAnimationFrame:id=>timers.delete(id)};
    context.window=context;context.addEventListener=(name,fn)=>{listeners[name]=fn;};
    document.getElementById('title').textContent='Connecting';
    context.close=()=>{closed=true;};
    context.WebOSServiceBridge=function(){this.cancel=()=>{};this.call=(url,payload)=>calls.push({bridge:this,payload:JSON.parse(payload),at:now});};
    vm.createContext(context);
    ['model.js','app.js'].forEach(name=>vm.runInContext(fs.readFileSync('tools/tv-enhancements/app/'+name,'utf8'),context));
    function tick(ms) {
        const until=now+ms;
        while(true){const next=[...timers].filter(([,t])=>t.at<=until).sort((a,b)=>a[1].at-b[1].at)[0];if(!next)break;
            const [id,t]=next;timers.delete(id);now=t.at;if(t.repeat)timers.set(id,{...t,at:now+t.repeat});t.fn();}
        now=until;
    }
    function reply(index,value){calls[index].bridge.onservicecallback(JSON.stringify(value));}
    return {tick,reply,calls,elements,listeners,get closed(){return closed;}};
}
const snapshot={schema:1,phase:'waiting',run:'boot',seconds:20,remaining:20,rehearsal:false,rows:[],config:{selected:[],automatic:true}};
let a=app();a.tick(1800);
assert.notStrictEqual(a.elements.title.textContent,'Connection lost','a slow cold service must not permanently fail after 1.2s');
assert(a.calls.length>=2,'initial read-only status is retried');
a.reply(a.calls.length-1,{returnValue:true,status:snapshot});a.tick(40);
assert(a.calls.some(c=>c.payload.method==='ui' && c.payload.event==='displayed'),'countdown starts only after successful visible render');
const accepted=a.calls.length;a.reply(0,{returnValue:false});a.tick(1);
assert.notStrictEqual(a.elements.title.textContent,'Connection lost','late cancelled replies cannot undo success');
a.reply(accepted-1,{returnValue:false,code:'service_unavailable'});a.tick(3000);
assert.strictEqual(a.calls.length,accepted,'never retry a UI action whose result is uncertain');
assert.strictEqual(a.elements.title.textContent,'Connection lost');
a=app();a.reply(0,{returnValue:false,code:'service_unavailable'});a.tick(600);
assert(a.calls.length>1,'retry transient startup refusal');a.tick(15000);
assert.strictEqual(a.elements.title.textContent,'Connection lost','connection grace must be bounded');
assert(a.calls.every(c=>c.payload.method==='status'),'no actions during connection retries');
a=app();a.tick(1250);a.elements.close.onclick();a.tick(15000);
assert(a.closed);assert.strictEqual(a.calls.length,1,'closing before connection cancels retries');
a=app();a.tick(1250);a.listeners.blur();a.tick(15000);
assert.strictEqual(a.calls.length,1,'hiding before connection cannot later arm countdown');
console.log('enhancements startup connection: passed');
