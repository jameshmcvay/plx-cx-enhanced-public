'use strict';
// Isolated VM; no worker process or TV operation is ever executed.
var assert = require('assert');
var fs = require('fs');
var vm = require('vm');
var path = require('path');
var source = fs.readFileSync(path.join(__dirname, 'dts-service.js'), 'utf8');
function instance() {
    var handlers = {}, calls = [], replies = [], complete;
    function Service(name) { assert.strictEqual(name, '@SERVICE_ID@'); }
    Service.prototype.register = function (method, handler) { handlers[method] = handler; };
    vm.runInNewContext(source, {
        __dirname: '/synthetic/service',
        require: function (name) {
            if (name === 'webos-service') { return Service; }
            if (name === 'path') { return path; }
            if (name === 'child_process') {
                return {execFile: function (exe, args, opts, cb) {
                    calls.push({exe: exe, args: args, opts: opts}); complete = cb;
                }};
            }
            throw new Error('Unexpected dependency');
        }
    });
    assert.deepStrictEqual(Object.keys(handlers).sort(), ['activate', 'activateQuietly', 'status']);
    assert.strictEqual(calls.length, 0);
    return {
        calls: calls, replies: replies,
        call: function (method, payload) {
            handlers[method]({payload: payload, respond: function (reply) { replies.push(reply); }});
        },
        finish: function (error, stdout) { complete(error, stdout); }
    };
}
['status', 'activate', 'activateQuietly'].forEach(function (method) {
    var service = instance();
    [null, undefined, [], 'command', {command: 'reboot'}].forEach(function (payload) {
        service.call(method, payload);
        assert.strictEqual(service.replies.pop().returnValue, false);
    });
    assert.strictEqual(service.calls.length, 0);
    service.call(method, {});
    var call = service.calls[0];
    assert.strictEqual(call.exe, '/usr/bin/python');
    assert.strictEqual(call.args.join(','), '/synthetic/service/cx_audio.py,--' + method);
    assert.strictEqual(call.opts.timeout, method === 'status' ? 120000 : 240000);
    service.call('activate', {});
    assert.strictEqual(service.calls.length, 1);
    assert.strictEqual(service.replies.pop().returnValue, false);
    service.finish(null, '{"schema":2,"state":"ACTIVE","outcomeUnknown":false}');
    assert.strictEqual(service.replies.pop().environment.state, 'ACTIVE');
    service.call(method, {});
    service.finish(new Error('timeout'), '');
    var failure = service.replies.pop();
    assert.strictEqual(failure.returnValue, false);
    assert.strictEqual(failure.outcomeUnknown, true);
    service.call(method, {});
    assert.strictEqual(service.calls.length, 2);
    assert.strictEqual(service.replies.pop().outcomeUnknown, true);
});
var malformed = instance();
malformed.call('status', {});
malformed.finish(null, 'not JSON');
malformed.call('activate', {});
assert.strictEqual(malformed.calls.length, 1);
console.log('PASS: fixed methods, no startup work, payload rejection, concurrency and failure latch');
// Regression: an explicit preflight refusal must retain its reason and remain retryable.
var refusal = instance();
refusal.call('activate', {});
var exited = new Error('worker exited'); exited.code = 1;
refusal.finish(exited, JSON.stringify({schema: 2, state: 'REFUSED', code: 'IDLE_REQUIRED', outcomeUnknown: false}));
var rejected = refusal.replies.pop();
assert.strictEqual(rejected.outcomeUnknown, false);
assert.strictEqual(rejected.environment.code, 'IDLE_REQUIRED');
refusal.call('status', {});
assert.strictEqual(refusal.calls.length, 2, 'safe refusal must not latch the service');

['IDLE_REQUIRED', 'PREFLIGHT_FAILED'].forEach(function (code) {
    var service = instance(); service.call('activate', {});
    var timeout = new Error('timeout'); timeout.code = 1; timeout.killed = true;
    service.finish(timeout, JSON.stringify({schema: 2, state: 'REFUSED', code: code, outcomeUnknown: false}));
    assert.strictEqual(service.replies.pop().outcomeUnknown, true, 'killed worker cannot prove a safe refusal');
});
