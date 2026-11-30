'use strict';
var assert=require('assert');
var model=require('../tools/tv-enhancements/app/model.js');
function state(phase,extra) {return Object.assign({phase:phase,remaining:20,rehearsal:false},extra || {});}
assert.strictEqual(model.view(state('countdown')).title,'Applying in 20s');
assert.strictEqual(model.view(state('countdown')).pending,true);
assert.strictEqual(model.view(state('applying')).pending,false,'Back cannot cancel a running worker');
assert.strictEqual(model.view(state('applying')).start,false);
assert.strictEqual(model.view(state('complete')).closeAfter,1500);
assert.strictEqual(model.view(state('complete',{rehearsal:true})).title,'Preview complete');
['idle','waiting','countdown','applying','failed','suspended','skipped'].forEach(function(phase) {
    assert.strictEqual(model.view(state(phase)).closeAfter,null,'only completed work closes automatically');
});
assert.strictEqual(model.view(state('suspended')).recover,false);
assert.strictEqual(model.view(state('suspended',{can_acknowledge_restart:true})).recover,true);
assert.strictEqual(model.row('pending').mark,'○');
assert.strictEqual(model.row('running').label,'Applying');
assert.strictEqual(model.row('unknown').label,'Not confirmed');
assert.strictEqual(model.row('active').mark,'✓');
assert.strictEqual(model.row('already_active').mark,'✓');
assert.strictEqual(model.step(['skip','apply'],'skip',-1),'apply');
assert.strictEqual(model.step(['skip','apply'],'apply',1),'skip');
assert.strictEqual(model.step([],null,1),null);
// Service snapshots arrive in whole seconds; drawing must not restart on each poll.
var progress=new model.Progress(), countdown=state('countdown',{run:'one',seconds:20});
assert.strictEqual(progress.sample(countdown,1000),20);
assert.strictEqual(progress.sample(countdown,1250),19.75);
assert.strictEqual(progress.sample(countdown,1500),19.5);
countdown.remaining=19;
assert.strictEqual(progress.sample(countdown,2250),18.75);
assert.strictEqual(progress.sample(countdown,25000),0);
assert.strictEqual(countdown.phase,'countdown','display interpolation cannot dispatch work');
assert.strictEqual(progress.sample(state('skipped',{run:'one',seconds:20,remaining:7}),26000),7);
assert.strictEqual(progress.sample(state('countdown',{run:'two',seconds:20,remaining:20}),27000),20);
console.log('enhancements UI policy: passed');
