'use strict';
const byId = id => document.getElementById(id);
let run = null, state = 'waiting', timer = null, serial = Promise.resolve();
function render(value) {
  run = value.run; state = value.state;
  const counting = state === 'countdown';
  byId('timer').hidden = !counting;
  byId('skip').hidden = byId('apply').hidden = !counting;
  byId('start').hidden = counting;
  byId('seconds').textContent = value.remaining;
  byId('progress').value = value.remaining;
  if (counting) {
    byId('title').textContent = 'Your TV, ready to go.';
    byId('message').textContent = 'Your selected enhancements would be applied after the countdown.';
  } else if (state === 'skipped' || state === 'would_apply') {
    clearInterval(timer); timer = null;
    byId('title').textContent = state === 'skipped' ? 'Skipped for this boot.' : 'Preview complete.';
    byId('message').textContent = state === 'skipped' ? 'Nothing was applied. There would be no further prompt until the next fresh boot.' : 'This is where the selected enhancements would run.';
    byId('start').textContent = 'Preview another boot';
    byId('start').focus();
  }
}
async function post(action, expectedRun) {
  const response = await fetch('/event', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,run:expectedRun})});
  if (!response.ok) throw new Error('Preview connection failed');
  render(await response.json());
}
function send(action) {
  const expectedRun = run;
  serial = serial.then(() => post(action, expectedRun)).catch(() => {
    clearInterval(timer); timer = null; state = 'skipped';
    byId('timer').hidden = byId('skip').hidden = byId('apply').hidden = true;
    byId('start').hidden = false;
    byId('title').textContent = 'Preview stopped.';
    byId('message').textContent = 'The connection was lost. Nothing was applied.';
  });
  return serial;
}
byId('start').onclick = async () => {
  byId('start').disabled = true;
  clearInterval(timer); timer = null;
  byId('result').textContent = '';
  await send('new');
  if (document.hidden) { await send('hidden'); byId('start').disabled = false; return; }
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  await send('displayed');
  if (state === 'countdown') {
    byId('skip').focus();
    timer = setInterval(() => send(document.hidden ? 'hidden' : 'heartbeat'), 250);
  }
  byId('start').disabled = false;
};
byId('skip').onclick = () => send('skip');
byId('apply').onclick = () => send('apply');
document.addEventListener('visibilitychange', () => { if (document.hidden && state === 'countdown') send('hidden'); });
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' || event.keyCode === 461) { event.preventDefault(); if (state === 'countdown') send('skip'); }
  if (['ArrowLeft','ArrowRight'].includes(event.key)) {
    event.preventDefault();
    const buttons = [...document.querySelectorAll('button')].filter(button => !button.hidden && !button.disabled);
    const index = buttons.indexOf(document.activeElement);
    const next = (index + (event.key === 'ArrowRight' ? 1 : -1) + buttons.length) % buttons.length;
    if (buttons[next]) buttons[next].focus();
  }
});
byId('start').focus();
