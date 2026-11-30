/* Pure UI policy, also exercised by host tests. ES5 for the CX's web runtime. */
(function (root) {
    'use strict';
    var labels = {dts:'DTS audio',privacy:'Privacy controls',rakuten:'Rakuten shortcut',usb:'USB Ethernet Remap (eth0)'};
    function view(s) {
        var phase=s.phase, preview=s.rehearsal === true;
        var result={title:'Startup choices',message:'Choose what to apply.',
            preferences:phase === 'idle',countdown:phase === 'countdown',
            pending:phase === 'waiting' || phase === 'countdown',
            steps:phase !== 'idle',start:phase === 'idle' || phase === 'skipped' || phase === 'failed' || phase === 'complete',
            settings:phase === 'skipped' || phase === 'failed' || phase === 'complete',
            recover:phase === 'suspended' && s.can_acknowledge_restart === true,
            closeAfter:phase === 'complete' ? 1500 : null};
        if (phase === 'waiting') {result.title='Getting ready';result.message='';}
        if (phase === 'countdown') {result.title='Applying in '+s.remaining+'s';result.message='Press Back to skip.';}
        if (phase === 'applying') {result.title='Applying';result.message='Leave the TV on.';}
        if (phase === 'complete') {result.title=preview?'Preview complete':'Run complete';result.message=preview?'Nothing was changed.':'Selected enhancements were applied.';}
        if (phase === 'skipped') {result.title='Skipped';result.message=preview?'Nothing was changed.':'This run was skipped.';}
        if (phase === 'suspended') {result.title='Restart required';result.message='Fully restart the TV before trying again.';}
        if (phase === 'failed') {
            result.title='Stopped';
            var reasons={idle_required:'Stop playback, then try again.',helper_unavailable:'An enhancement needs setup.',
                unsupported:'This setup is not supported.',no_adapter:'Connect the USB Ethernet adapter.',
                conflict:'Check the Ethernet connections.',rolled_back:'The change was undone.',
                repair_required:'Audio setup needs repair.',app_reopen_required:'Reopen Plx to finish audio setup.'};
            result.message=reasons[s.reason] || 'An enhancement could not be applied.';
        }
        return result;
    }
    function row(state) {
        if(state==='active' || state==='already_active') return {mark:'✓',label:state==='active'?'Applied':'Already active'};
        if(state==='running') return {mark:'●',label:'Applying'};
        if(state==='failed') return {mark:'!',label:'Stopped'};
        if(state==='unknown') return {mark:'!',label:'Not confirmed'};
        return {mark:'○',label:'Waiting'};
    }
    function step(ids,current,direction) {
        if(!ids.length) return null;
        var i=ids.indexOf(current);
        return ids[(i+(direction>0?1:-1)+ids.length)%ids.length];
    }
    // Display-only interpolation. Repeated integer snapshots must not reset the
    // animation; the coordinator alone decides when the countdown has finished.
    function Progress() {this.run=null;this.deadline=0;}
    Progress.prototype.sample=function(s,now) {
        if(s.phase!=='countdown') {this.run=null;return s.remaining;}
        if(this.run!==s.run) {this.run=s.run;this.deadline=now+s.remaining*1000;}
        return Math.max(0,Math.min(s.seconds,(this.deadline-now)/1000));
    };
    var model={view:view,row:row,step:step,Progress:Progress,labels:labels,features:['dts','privacy','rakuten','usb']};
    if(typeof module !== 'undefined') module.exports=model;
    else root.Enhancements=model;
}(this));
