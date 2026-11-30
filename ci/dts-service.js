'use strict';
// Packaged only with the private, pinned Activator payload. Never runs work at startup.
var Service = require('webos-service');
var childProcess = require('child_process');
var path = require('path');
var service = new Service('@SERVICE_ID@');
var busy = false;
var uncertain = false;

function registerFixed(method, timeout) {
    service.register(method, function (message) {
        var payload = message.payload;
        if (!payload || typeof payload !== 'object' || Array.isArray(payload) || Object.keys(payload).length !== 0) {
            message.respond({returnValue: false, errorText: 'This fixed operation accepts only an empty object.'});
            return;
        }
        if (busy || uncertain) {
            message.respond({returnValue: false, outcomeUnknown: uncertain, errorText: 'Operation running or outcome unknown. Fully reboot before retrying.'});
            return;
        }
        busy = true;
        try {
            childProcess.execFile('/usr/bin/python', [path.join(__dirname, 'cx_audio.py'), '--' + method],
                {timeout: timeout, maxBuffer: 32768}, function (error, stdout) {
                    busy = false;
                    var response = {returnValue: !error};
                    var environment;
                    try { environment = JSON.parse(stdout); }
                    catch (parseError) { environment = null; }
                    // A normal exit with a v2 refusal proves the worker reached its own
                    // failure classifier. Killed/timed-out workers never earn this exception.
                    var safeCodes = ['IDLE_REQUIRED', 'PREFLIGHT_FAILED', 'INCOMPATIBLE',
                        'REPAIR_REQUIRED', 'APP_REOPEN_REQUIRED'];
                    var safeRefusal = environment && environment.schema === 2 &&
                        environment.state === 'REFUSED' && environment.outcomeUnknown === false &&
                        safeCodes.indexOf(environment.code) !== -1 && error &&
                        error.code === 1 && !error.killed && !error.signal;
                    response.environment = environment;
                    if (safeRefusal) {
                        response.returnValue = false;
                        response.outcomeUnknown = false;
                    } else if (error || !environment || environment.schema !== 2 ||
                            ['ACTIVE', 'INACTIVE', 'REPAIR_REQUIRED'].indexOf(environment.state) === -1 ||
                            environment.outcomeUnknown !== false) {
                        response.returnValue = false;
                        uncertain = true;
                        response.outcomeUnknown = true;
                        response.errorText = 'Activation outcome unavailable. Fully reboot before retrying.';
                    }
                    message.respond(response);
                });
        } catch (error) {
            busy = false;
            uncertain = true;
            message.respond({returnValue: false, outcomeUnknown: true, errorText: 'Worker unavailable. Fully reboot before retrying.'});
        }
    });
}
registerFixed('status', 120000);
registerFixed('activate', 240000);
registerFixed('activateQuietly', 240000);
