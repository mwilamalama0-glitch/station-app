/* Chat assistant with voice: type or talk, replies can be spoken, hands-free mode keeps listening. */
(function () {
  var $ = function (i) { return document.getElementById(i); };
  var btn = $('cb'), panel = $('cbp'); if (!btn || !panel) return;
  btn.hidden = false;
  var msgs = $('cbm'), chips = $('cbc'), inp = $('cbi'), mic = $('cbmic'), spk = $('cbs'), hf = $('cbh');
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition, rec = null, listening = false, busy = false;
  var KEY = 'cbhist', hist = [];
  try { hist = JSON.parse(sessionStorage.getItem(KEY) || '[]'); } catch (e) {}
  try { spk.checked = localStorage.getItem('cbspk') !== '0'; } catch (e) {}
  if (!SR) { mic.style.display = 'none'; hf.parentNode.style.display = 'none'; }
  function esc(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function md(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/^- (.*)$/gm, '<li>$1</li>').replace(/(<li>.*<\/li>\n?)+/g, function (m) { return '<ul>' + m.replace(/\n/g, '') + '</ul>'; }).replace(/\n/g, '<br>'); }
  function plain(s) { return s.replace(/\*\*/g, '').replace(/^- /gm, '').replace(/\bK(\d)/g, 'Kwacha $1').replace(/·/g, ',').replace(/\n+/g, '. '); }
  function add(who, html, links) {
    var d = document.createElement('div'); d.className = 'cbb ' + who; d.innerHTML = html;
    if (links && links.length) { var l = document.createElement('div'); l.className = 'cbl'; links.forEach(function (k) { var a = document.createElement('a'); a.href = k.u; a.textContent = k.t; l.appendChild(a); }); d.appendChild(l); }
    msgs.appendChild(d); msgs.scrollTop = msgs.scrollHeight; return d;
  }
  function save() { try { sessionStorage.setItem(KEY, JSON.stringify(hist.slice(-30))); } catch (e) {} }
  function setChips(list) { chips.innerHTML = ''; (list || []).slice(0, 6).forEach(function (c) { var b = document.createElement('button'); b.type = 'button'; b.textContent = c; b.onclick = function () { send(c); }; chips.appendChild(b); }); }
  function speak(text, done, key) {
    if (!spk.checked || !(window.speechSynthesis || window.PTVoice)) { if (done) done(); return; }
    try { if (window.StationMic) StationMic.say(text, done, key); else { speechSynthesis.cancel(); var u = new SpeechSynthesisUtterance(plain(text)); u.lang = 'en-GB'; u.onend = u.onerror = function () { if (done) done(); }; speechSynthesis.speak(u); } } catch (e) { if (done) done(); }
  }
  function stopMic() { listening = false; mic.classList.remove('on'); if (rec) { try { rec.abort(); } catch (e) {} } }
  function listen() {
    if (!SR || listening || busy) return;
    if (window.StationMic) { StationMic.unlock(); StationMic.ensure(startRec); } else startRec();
  }
  var misses = 0;
  function startRec() {
    if (listening || busy) return;
    if (window.StationMic) StationMic.stopSay(); else try { speechSynthesis.cancel(); } catch (e) {}
    rec = new SR(); rec.lang = window.StationMic ? StationMic.lang() : 'en-ZA'; rec.interimResults = true; rec.maxAlternatives = 5; var final = '', alts = [];
    rec.onstart = function () { listening = true; mic.classList.add('on'); inp.placeholder = 'Listening...'; };
    rec.onresult = function (e) { var t = ''; for (var i = e.resultIndex; i < e.results.length; i++) { t += e.results[i][0].transcript; if (e.results[i].isFinal) { final = e.results[i][0].transcript; alts = []; for (var a = 1; a < e.results[i].length; a++) alts.push(e.results[i][a].transcript); } } inp.value = t; };
    rec.onerror = function (e) { if (e.error === 'language-not-supported' && window.StationMic && StationMic.setting() !== 'auto') { StationMic.setLang('en-US'); } listening = false; mic.classList.remove('on'); inp.placeholder = 'Type or tap the mic...'; if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { hf.checked = false; if (window.StationMic) StationMic.help('denied', startRec); else add('bot', 'I need microphone permission. Allow it in the browser, or type your question.'); } };
    rec.onend = function () { var was = listening; listening = false; mic.classList.remove('on'); inp.placeholder = 'Type or tap the mic...'; var t = (final || inp.value || '').trim(); if (t) { misses = 0; send(t, alts); } else if (was && ++misses <= 2) add('bot', 'I did not catch that. Speak a little slower and say the town names clearly, for example <b>Lusaka to Kitwe</b>. If it keeps missing you, try another accent in the list below, or type.'); if (!t && hf.checked && panel.hidden === false && was && misses <= 2) setTimeout(listen, 600); else if (!t && misses > 2) hf.checked = false; };
    try { rec.start(); } catch (e) {}
  }
  function send(text, alts) {
    text = (text || '').trim(); if (!text || busy) return; busy = true; inp.value = ''; setChips([]);
    add('me', esc(text)); hist.push({ w: 'me', t: text }); save();
    var typing = add('bot', '<span class="cbd"><i></i><i></i><i></i></span>');
    fetch('/assistant/ask', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': btn.dataset.csrf }, body: JSON.stringify({ q: text, alts: alts || [] }) })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        typing.remove(); busy = false; add('bot', md(j.text || ''), j.links); setChips(j.chips); hist.push({ w: 'bot', t: j.text, l: j.links, c: j.chips }); save();
        speak(j.say || j.text || '', function () { if (hf.checked && !panel.hidden) setTimeout(listen, 400); });
      })
      .catch(function () { typing.remove(); busy = false; add('bot', 'I could not reach the server. Check your connection and try again.'); });
  }
  function greeting() {
    var h = new Date().getHours(), part = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening', co = btn.dataset.name;
    var bem = h < 12 ? 'Mwashibukeni' : 'Mwaiseni', nya = h < 12 ? 'Mwadzuka bwanji' : 'Muli bwanji';
    return {
      html: '<b>' + part + '!</b> <small>(' + bem + ' / ' + nya + ')</small><br>Welcome to ' + esc(co) + '. I\'m your travel assistant. I can find buses and fares, show pick-up points, explain payment, and check your ticket. Where would you like to go today? You can also <b>tap the mic and talk</b>.',
      say: part + '! Welcome to ' + co + '. Where would you like to travel today?'
    };
  }
  function teaser() {
    var seen = false; try { seen = sessionStorage.getItem('cbtz') === '1'; } catch (e) {}
    if (seen || !panel.hidden) return;
    var t = document.createElement('div'); t.className = 'cbt'; t.innerHTML = '<b>' + greeting().html.split('<br>')[0].split(' <small>')[0].replace(/<\/?b>/g, '') + '</b> Need help booking a seat? <button type="button" aria-label="Dismiss">&times;</button>';
    t.onclick = function (e) { if (e.target.tagName !== 'BUTTON') open(); t.remove(); }; t.querySelector('button').onclick = function (e) { e.stopPropagation(); t.remove(); };
    document.body.appendChild(t); btn.classList.add('wave'); setTimeout(function () { btn.classList.remove('wave'); }, 3500); setTimeout(function () { t.remove(); }, 14000);
    try { sessionStorage.setItem('cbtz', '1'); } catch (e) {}
  }
  setTimeout(teaser, 4000);
  function open() {
    document.querySelectorAll('.cbt').forEach(function (n) { n.remove(); });
    panel.hidden = false; btn.classList.add('open');
    if (!msgs.children.length) {
      if (hist.length) hist.forEach(function (h) { add(h.w, h.w === 'me' ? esc(h.t) : md(h.t), h.l); });
      else { var g = greeting(); add('bot', g.html); setTimeout(function () { speak(g.say, null, 'greet'); }, 350); }
      setChips(['Buses to Kitwe tomorrow', 'Fares', 'How do I pay?', 'Pick-up points', 'Refund policy', 'Find my ticket']);
    }
    inp.focus();
  }
  function close() { panel.hidden = true; btn.classList.remove('open'); stopMic(); try { speechSynthesis.cancel(); } catch (e) {} }
  btn.onclick = function () { panel.hidden ? open() : close(); };
  $('cbx').onclick = close;
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !panel.hidden) close(); });
  $('cbf').onsubmit = function (e) { e.preventDefault(); stopMic(); send(inp.value); };
  var vsel = $('cbv');
  function fillVoices() {
    if (!vsel || !window.StationMic) return; var l = StationMic.voices(); if (!l.length) { vsel.style.display = 'none'; return; }
    var cur = StationMic.pick(); vsel.innerHTML = ''; l.forEach(function (v) { var o = document.createElement('option'); o.value = v.name; o.textContent = v.name.replace(/Microsoft |Google /, '').replace(/ - .*$/, '').slice(0, 26); if (cur && v.name === cur.name) o.selected = true; vsel.appendChild(o); });
  }
  if (vsel) { vsel.onchange = function () { try { localStorage.setItem('stvoice', vsel.value); } catch (e) {} speak('Hello! This is how I sound. Is this voice friendly enough?', null, 'voicetest'); }; fillVoices(); try { speechSynthesis.addEventListener('voiceschanged', fillVoices); } catch (e) {} }
  var lsel = $('cbl');
  if (lsel && window.StationMic) { StationMic.LANGS.forEach(function (l) { var o = document.createElement('option'); o.value = l[0]; o.textContent = 'Hears: ' + l[1]; if (l[0] === StationMic.setting()) o.selected = true; lsel.appendChild(o); }); lsel.onchange = function () { StationMic.setLang(lsel.value); add('bot', lsel.value === 'auto' ? 'Okay, I will learn how you speak and pick the best accent setting by myself. Tap the mic and talk.' : 'Okay, I will listen for <b>' + esc(lsel.options[lsel.selectedIndex].text.replace('Hears: ', '')) + '</b> English. Tap the mic and try again.'); }; }
  var greeted = false;
  function micGreet() {
    /* pressing the mic starts a voice conversation: greet out loud first, then listen */
    if (!SR || listening || busy) return;
    if (!window.StationMic) { listen(); return; }
    StationMic.unlock();
    StationMic.ensure(function () {
      var h = new Date().getHours(), part = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
      var greeted0 = greeted; var line = greeted ? 'I\'m listening. Go ahead.' : part + '! I\'m your travel assistant. I\'m listening. Where would you like to travel?';
      greeted = true; spk.checked = true; try { localStorage.setItem('cbspk', '1'); } catch (e) {}
      add('bot', '<b>' + esc(line.split('!')[0]) + (line.indexOf('!') > -1 ? '!' : '') + '</b>' + esc(line.indexOf('!') > -1 ? line.slice(line.indexOf('!') + 1) : ''));
      var fired = false, go = function () { if (fired) return; fired = true; startRec(); };
      speak(line, go, greeted0 ? 'listen2' : 'listen'); setTimeout(go, 7000);
    });
  }
  mic.onclick = function () { if (listening) { stopMic(); } else { micGreet(); } };
  spk.onchange = function () { try { localStorage.setItem('cbspk', spk.checked ? '1' : '0'); } catch (e) {} if (!spk.checked) try { speechSynthesis.cancel(); } catch (e) {} };
  hf.onchange = function () { if (hf.checked) { spk.checked = true; if (!listening) listen(); } else stopMic(); };
  /* phones: keep the chat inside what is really visible (address bar, on-screen keyboard) */
  function fit() { var v = window.visualViewport; if (!v) return; document.documentElement.style.setProperty('--vvh', Math.round(v.height) + 'px'); document.documentElement.style.setProperty('--vvh-h', Math.round(v.height * 0.92) + 'px'); if (!panel.hidden) { panel.style.transform = 'translateY(' + Math.round(-(window.innerHeight - v.height - v.offsetTop)) + 'px)'; msgs.scrollTop = msgs.scrollHeight; } }
  if (window.visualViewport) { visualViewport.addEventListener('resize', fit); visualViewport.addEventListener('scroll', fit); } window.addEventListener('orientationchange', function () { setTimeout(fit, 250); }); fit();
  inp.addEventListener('focus', function () { setTimeout(function () { fit(); msgs.scrollTop = msgs.scrollHeight; }, 300); });
  window.StationChat = { send: send, open: open };
})();
