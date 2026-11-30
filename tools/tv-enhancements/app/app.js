(function () {
    'use strict';
    var model=window.Enhancements, state=null, pending=false, showingSettings=false;
    var displayed=null, seenRun=null, closeTimer=null, currentBridge=null, lost=false;
    var progress=new model.Progress(), progressFrame=null;
    var connectDeadline=performance.now()+10000, retryTimer=null, abandoned=false;
    function el(id) {return document.getElementById(id);}
    function visible() {return document.hidden === false && document.hasFocus();}
    function available() {
        return Array.prototype.filter.call(document.querySelectorAll('button'),function(button) {
            return !button.disabled && button.offsetParent !== null;
        }).map(function(button) {return button.id;});
    }
    function focus(id) {if(el(id) && available().indexOf(id)>=0) el(id).focus();}
    function stopProgress() {
        if(progressFrame!==null) cancelAnimationFrame(progressFrame);
        progressFrame=null;
    }
    function paintProgress(now) {
        progressFrame=null;
        if(lost || !state || !visible()) return;
        el('progress').value=progress.sample(state,now);
        if(state.phase==='countdown') progressFrame=requestAnimationFrame(paintProgress);
    }
    function fail() {
        stopProgress();
        lost=true; pending=false; clearTimeout(closeTimer); closeTimer=null;
        el('title').textContent='Connection lost'; el('message').textContent='Reopen to check progress.';
        ['preferences','steps','countdown','skip','apply','start','settings','recover'].forEach(function(id){el(id).hidden=true;});
        el('close').hidden=false; focus('close');
    }
    function rpc(payload, done) {
        if(pending || lost || abandoned || retryTimer!==null) return false;
        var Bridge=window.WebOSServiceBridge || window.PalmServiceBridge;
        if(!Bridge) {fail(); return false;}
        pending=true;
        var bridge=new Bridge(), finished=false;
        currentBridge=bridge;
        function unavailable(reason) {
            pending=false; currentBridge=null;
            if(abandoned) return;
            console.warn('enhancements: '+reason+' during '+payload.method);
            // Only the first read is retryable. Never replay a command whose
            // reply was lost, or restart a countdown after visibility loss.
            if(!state && payload.method==='status' && visible() && performance.now()<connectDeadline) {
                retryTimer=setTimeout(function(){
                    retryTimer=null;
                    if(visible() && !abandoned) rpc({method:'status'});
                },500);
            } else fail();
        }
        var timer=setTimeout(function(){
            if(finished) return;
            finished=true;
            if(bridge.cancel) bridge.cancel();
            unavailable('timeout');
        },1200);
        bridge.onservicecallback=function(raw) {
            if(finished || abandoned) return;
            finished=true; clearTimeout(timer); pending=false; currentBridge=null;
            try {
                var result=JSON.parse(raw);
                if(result.returnValue !== true) {unavailable(result.code || 'service refused'); return;}
                if(!result.status || result.status.schema !== 1) {fail(); return;}
                render(result.status);
                if(done) done(result.status);
            } catch(error) {console.error('enhancements: invalid reply or render failure',error); fail();}
        };
        try {bridge.call('luna://nz.jhm.tvenhancements.service/rpc',JSON.stringify(payload));}
        catch(error) {finished=true; clearTimeout(timer); unavailable('bridge exception');}
        return true;
    }
    function ui(event, done) {if(state) return rpc({method:'ui',event:event,run:state.run},done); return false;}
    function abandonConnection() {
        if(state) return;
        abandoned=true;
        clearTimeout(retryTimer); retryTimer=null;
        if(currentBridge && currentBridge.cancel) currentBridge.cancel();
    }
    function close() {
        abandonConnection();
        stopProgress();
        clearTimeout(closeTimer);
        if(state && (state.phase==='waiting' || state.phase==='countdown')) {
            // The daemon also cancels on heartbeat loss if an earlier request is
            // still in flight. Closing never cancels an enhancement worker.
            if(ui('skip',function(){window.close();})) return;
        }
        window.close();
    }
    function buttonLabel(button, label, value) {
        button.firstChild.nodeValue=label+' ';
        button.querySelector('.value').textContent=value;
    }
    model.features.forEach(function(feature) {
        var button=document.createElement('button'); button.id='choose-'+feature;
        button.setAttribute('role','checkbox'); button.appendChild(document.createTextNode(model.labels[feature]+' '));
        var value=document.createElement('span'); value.className='value'; button.appendChild(value);
        button.onclick=function() {
            if(!state) return;
            rpc({method:'set_preference',key:feature,enabled:state.config.selected.indexOf(feature)<0});
        };
        el('choices').appendChild(button);
        var row=document.createElement('li'); row.id='step-'+feature;
        ['mark','step-label','step-status'].forEach(function(name) {
            var span=document.createElement('span'); span.className=name; row.appendChild(span);
        });
        row.querySelector('.step-label').textContent=model.labels[feature]; el('steps').appendChild(row);
    });
    function render(next) {
        var previous=state, changed=!previous || previous.run!==next.run || previous.phase!==next.phase;
        state=next;
        var view=model.view(state);
        if(view.pending || state.phase==='applying') {seenRun=state.run; showingSettings=false;}
        var preferences=view.preferences || showingSettings;
        el('preview').hidden=state.rehearsal!==true;
        el('title').textContent=preferences?'Startup choices':view.title;
        el('message').textContent=preferences?'Choose what to apply on the next run.':view.message;
        el('preferences').hidden=!preferences;
        el('steps').hidden=preferences || !view.steps;
        el('countdown').hidden=!view.countdown;
        el('progress').max=state.seconds;
        if(!view.countdown) {
            stopProgress();
            el('progress').value=progress.sample(state,performance.now());
        } else if(progressFrame===null && visible()) {
            paintProgress(performance.now());
        }
        el('skip').hidden=!view.pending;
        el('apply').hidden=!view.countdown;
        el('start').hidden=!view.start;
        el('start').disabled=!state.config.selected.length;
        el('settings').hidden=preferences || !view.settings;
        el('recover').hidden=!view.recover;
        el('close').hidden=view.pending;
        el('apply').textContent=state.rehearsal?'Run preview':'Apply now';
        el('start').textContent=state.rehearsal?'Preview selected':'Apply selected';
        el('skip').textContent=state.rehearsal?'Skip preview':'Skip this boot';
        el('automatic').setAttribute('aria-checked',String(state.config.automatic));
        buttonLabel(el('automatic'),'Apply after a full restart',state.config.automatic?'On':'Off');
        model.features.forEach(function(feature) {
            var selected=state.config.selected.indexOf(feature)>=0, button=el('choose-'+feature);
            button.setAttribute('aria-checked',String(selected));
            buttonLabel(button,model.labels[feature],selected?'Selected':'Not selected');
            var row=el('step-'+feature), record=null;
            state.rows.forEach(function(candidate){if(candidate.feature===feature) record=candidate;});
            row.hidden=!record;
            if(record) {
                var display=model.row(record.state);
                row.querySelector('.mark').textContent=display.mark;
                row.querySelector('.mark').className='mark '+record.state;
                row.querySelector('.step-status').textContent=display.label;
            }
        });
        if(changed) focus(view.pending?'skip':preferences?'automatic':state.phase==='applying'?'close':view.recover?'recover':'close');
        if(available().indexOf(document.activeElement.id)<0) focus(available()[0]);
        if(view.closeAfter && seenRun===state.run && !showingSettings && !closeTimer && visible()) {
            closeTimer=setTimeout(function(){window.close();},view.closeAfter);
        }
        if(!view.closeAfter || showingSettings) {clearTimeout(closeTimer); closeTimer=null;}
        if(state.phase==='waiting' && displayed!==state.run && visible()) {
            displayed=state.run;
            var run=state.run;
            requestAnimationFrame(function(){requestAnimationFrame(function(){
                if(!state || state.run!==run || state.phase!=='waiting') return;
                if(!visible()) {ui('hidden'); return;}
                if(!ui('displayed')) displayed=null;
            });});
        }
    }
    el('automatic').onclick=function(){if(state) rpc({method:'set_preference',key:'automatic',enabled:!state.config.automatic});};
    el('start').onclick=function(){showingSettings=false; rpc({method:'start'});};
    el('skip').onclick=function(){ui('skip',function(){window.close();});};
    el('apply').onclick=function(){ui('apply');};
    el('close').onclick=close;
    el('settings').onclick=function(){showingSettings=true; render(state); focus('automatic');};
    el('recover').onclick=function(){rpc({method:'acknowledge_restart'});};
    document.addEventListener('keydown',function(event){
        var code=event.keyCode;
        if(code===461 || code===27) {event.preventDefault(); close();}
        else if(code>=37 && code<=40) {
            event.preventDefault(); focus(model.step(available(),document.activeElement.id,(code===39 || code===40)?1:-1));
        }
    });
    function hide() {
        abandonConnection();
        stopProgress();
        clearTimeout(closeTimer); closeTimer=null;
        if(state && (state.phase==='waiting' || state.phase==='countdown')) ui('hidden');
    }
    document.addEventListener('visibilitychange',function(){if(document.hidden) hide();});
    window.addEventListener('blur',hide);
    window.addEventListener('pagehide',hide);
    setInterval(function(){
        if(lost || pending || !visible()) return;
        if(state && state.phase==='countdown') ui('heartbeat');
        else rpc({method:'status'});
    },500);
    rpc({method:'status'});
}());
