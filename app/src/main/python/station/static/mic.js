/* Microphone + speaker permission helper shared by the voice search and the chat assistant. */
(function () {
  var granted = false, card = null, retry = null;
  function el(h) { var d = document.createElement('div'); d.innerHTML = h; return d.firstChild; }
  function ua() { var u = navigator.userAgent || ''; return /iPhone|iPad|iPod/.test(u) ? 'ios' : /Android/.test(u) ? 'android' : 'desktop'; }
  function steps() {
    var k = ua();
    if (k === 'ios') return ['Open <b>Settings</b> on your phone, then <b>Safari</b> (or your browser), then <b>Microphone</b>.', 'Set this website to <b>Allow</b>.', 'Come back here and tap <b>Try again</b>.'];
    if (k === 'android') return ['Tap the <b>padlock</b> (or the settings icon) left of the web address.', 'Tap <b>Permissions</b>, then <b>Microphone</b>, then <b>Allow</b>.', 'Tap <b>Try again</b> below. If nothing changes, reload the page.'];
    return ['Click the <b>padlock</b> (or settings icon) left of the web address.', 'Turn <b>Microphone</b> to <b>Allow</b> (Site settings).', 'Click <b>Try again</b> below. If nothing changes, reload the page.'];
  }
  function fallbackCopy(t) { var i = document.createElement('textarea'); i.value = t; i.style.position = 'fixed'; i.style.opacity = '0'; document.body.appendChild(i); i.select(); try { document.execCommand('copy'); } catch (e) {} i.remove(); }
  function hide() { if (card) { card.remove(); card = null; } }
  function speakTest() {
    try { say('Hello! The speaker is working. Can you hear me nicely?', null, 'test'); return true; } catch (e) { return false; }
  }
  function help(kind, again) {
    hide(); retry = again || retry;
    var title, body;
    if (kind === 'insecure') {
      var host = location.hostname, https = 'https://' + host + ':5443' + location.pathname;
      title = 'Chrome needs a secure address for the microphone';
      body = '<p>This page is on a plain <b>http</b> address, so Chrome will not even ask for the microphone. Pick one:</p><ol>' +
        '<li><b>Best:</b> <a href="' + https + '" class="mfa">open the secure (https) version</a>. If it says &ldquo;Your connection is not private&rdquo;, tap <b>Advanced</b>, then <b>Proceed</b>, then tap the mic and choose <b>Allow</b>. (On the PC, start <b>start-station-phone.bat</b> for this address.)</li>' +
        '<li>Or use the internet link from <b>start-station-internet.bat</b>, which is already https.</li>' +
        '<li>Or in Chrome: copy <b>chrome://flags/#unsafely-treat-insecure-origin-as-secure</b> (button below), paste it in a new tab, type <b>' + location.origin + '</b> in the box, set <b>Enabled</b>, tap <b>Relaunch</b>.</li></ol>';
    }
    else if (kind === 'nomic') { title = 'No microphone found'; body = '<p>Plug in or enable a microphone, then tap <b>Try again</b>. You can also just type.</p>'; }
    else { title = 'Allow the microphone'; body = '<p>Your browser has blocked the microphone for this site. To talk to the assistant:</p><ol>' + steps().map(function (s) { return '<li>' + s + '</li>'; }).join('') + '</ol>'; }
    card = el('<div class="mfx" role="dialog" aria-label="' + title + '"><b>' + title + '</b>' + body + '<div class="mfb">' + (kind === 'insecure' ? '<button type="button" data-a="flag">Copy Chrome flag address</button><button type="button" data-a="origin">Copy this address</button>' : '<button type="button" data-a="again">Try again</button>') + '<button type="button" data-a="spk">Test speaker</button><button type="button" data-a="x" class="g">Close</button></div><small id="mfm"></small></div>');
    card.addEventListener('click', function (e) {
      var a = e.target.getAttribute && e.target.getAttribute('data-a'); if (!a) return;
      if (a === 'flag' || a === 'origin') { var txt = a === 'flag' ? 'chrome://flags/#unsafely-treat-insecure-origin-as-secure' : location.origin, m = card.querySelector('#mfm'); var done = function () { m.textContent = 'Copied: ' + txt; }; try { navigator.clipboard.writeText(txt).then(done, function () { fallbackCopy(txt); done(); }); } catch (er) { fallbackCopy(txt); done(); } }
      else if (a === 'x') hide();
      else if (a === 'spk') { card.querySelector('#mfm').textContent = speakTest() ? 'Playing a test sound... if you hear nothing, turn up the volume or check silent mode.' : 'Speaker test is not supported in this browser.'; }
      else if (a === 'again') { var r = retry; granted = false; ensure(function () { hide(); if (r) r(); }); }
    });
    document.body.appendChild(card);
  }
  function watch() {
    try { navigator.permissions.query({ name: 'microphone' }).then(function (p) { p.onchange = function () { if (p.state === 'granted') { granted = true; if (card) { hide(); if (retry) retry(); } } }; }); } catch (e) {}
  }
  function ensure(ok) {
    if (!window.isSecureContext) { help('insecure'); return; }
    if (granted || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { ok(); return; }
    retry = ok;
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (s) {
      s.getTracks().forEach(function (t) { t.stop(); }); granted = true; hide(); ok();
    }).catch(function (e) { help(e && e.name === 'NotFoundError' ? 'nomic' : 'denied', ok); });
  }
  /* speakers need no permission, but browsers only allow sound after a tap: do a silent "unlock" on the first tap */
  function unlock() {
    try { if (window.speechSynthesis && !unlock.done) { unlock.done = 1; var u = new SpeechSynthesisUtterance(' '); u.volume = 0; speechSynthesis.speak(u); } } catch (e) {}
  }
  /* a warm, friendly speaking voice: best natural English voice available, gentle pace, saved choice */
  var PREF = [/natural.*(aria|jenny|libby|sonia|natasha|clara|neerja)/i, /(aria|jenny|libby|sonia|natasha|clara|neerja).*(online|natural)/i, /google uk english female/i, /samantha|karen|moira|tessa|serena|fiona|ava|allison/i, /zira|hazel|susan|female/i, /google us english/i];
  function voices() { try { return (speechSynthesis.getVoices() || []).filter(function (v) { return /^en/i.test(v.lang); }); } catch (e) { return []; } }
  function pick() {
    var list = voices(), saved = ''; try { saved = localStorage.getItem('stvoice') || ''; } catch (e) {}
    if (saved) for (var i = 0; i < list.length; i++) if (list[i].name === saved) return list[i];
    for (var j = 0; j < PREF.length; j++) for (var k = 0; k < list.length; k++) if (PREF[j].test(list[k].name)) return list[k];
    for (var m = 0; m < list.length; m++) if (/en-(za|zm|gb)/i.test(list[m].lang)) return list[m];
    return list[0] || null;
  }
  function friendly(t) {
    return t.replace(/\*\*/g, '').replace(/^- /gm, '').replace(/\bK(\d+(?:,\d{3})*(?:\.\d+)?)/g, '$1 kwacha').replace(/\b0?(\d{1,2}):00\b/g, function (m, h) { h = +h; return (h % 12 || 12) + (h < 12 ? ' AM' : ' PM'); }).replace(/\b0?(\d{1,2}):(\d{2})\b/g, function (m, h, mi) { h = +h; return (h % 12 || 12) + ' ' + mi + (h < 12 ? ' AM' : ' PM'); }).replace(/\s*[\u00b7|]\s*/g, ', ').replace(/\n+/g, '. ').replace(/:\./g, ':').replace(/\s+/g, ' ').trim();
  }
  function utter(text) {
    var u = new SpeechSynthesisUtterance(friendly(text)), v = pick();
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'en-GB';
    u.rate = 0.95; u.pitch = 1.08; u.volume = 1; return u;
  }
  /* speak sentence by sentence with short breaths and a lift on questions: far less robotic than one long utterance */
  var gen = 0;
  var audio = null;
  function neural(text, key, done) {
    var btn = document.getElementById('cb'); if (!btn || btn.dataset.tts !== '1') return false;
    var my = ++gen;
    fetch('/assistant/speak', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': btn.dataset.csrf }, body: JSON.stringify(key ? { k: key } : { t: text }) })
      .then(function (r) { if (r.status !== 200) throw 0; return r.blob(); })
      .then(function (b) {
        if (my !== gen) return;
        if (audio) { try { audio.pause(); } catch (e) {} }
        audio = new Audio(URL.createObjectURL(b)); audio.onended = function () { if (done) done(); };
        audio.onerror = function () { browser(text, done); };
        var pr = audio.play(); if (pr && pr.catch) pr.catch(function () { browser(text, done); });
      })
      .catch(function () { if (my === gen) browser(text, done); });
    return true;
  }
  function say(text, done, key) { if (!neural(text, key, done)) browser(text, done); }
  function browser(text, done) {
    var my = ++gen, parts = friendly(text).match(/[^.!?]+[.!?]*/g) || [], i = 0, v = pick();
    try { speechSynthesis.cancel(); } catch (e) {}
    (function next() {
      if (my !== gen) return;
      var t = (parts[i++] || '').trim();
      if (!t) { if (done) done(); return; }
      var u = new SpeechSynthesisUtterance(t);
      if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'en-GB';
      var q = /\?$/.test(t), ex = /!$/.test(t);
      u.rate = ex ? 1.0 : 0.96; u.pitch = q ? 1.18 : ex ? 1.12 : 1.04 + (i % 2) * 0.04; u.volume = 1;
      var fin = false, go = function () { if (fin) return; fin = true; setTimeout(next, /,$/.test(t) ? 60 : 170); };
      u.onend = u.onerror = go; setTimeout(go, 9000);
      try { speechSynthesis.speak(u); } catch (e) { go(); }
    })();
  }
  function stopSay() { gen++; try { if (audio) audio.pause(); } catch (e) {} try { speechSynthesis.cancel(); } catch (e) {} }
  try { if (window.speechSynthesis) speechSynthesis.onvoiceschanged = function () {}; speechSynthesis.getVoices(); } catch (e) {}
  /* accent support: pick the recogniser's English model, and match town names by how they SOUND */
  var LANGS = [['en-ZA', 'South Africa (best for Zambia)'], ['en-KE', 'Kenya'], ['en-NG', 'Nigeria'], ['en-GB', 'UK'], ['en-IN', 'India'], ['en-US', 'US']];
  function lang() { try { return localStorage.getItem('stlang') || 'en-ZA'; } catch (e) { return 'en-ZA'; } }
  function setLang(v) { try { localStorage.setItem('stlang', v); } catch (e) {} }
  function lev(a, b) { var m = [], i, j; for (i = 0; i <= a.length; i++) m[i] = [i]; for (j = 0; j <= b.length; j++) m[0][j] = j; for (i = 1; i <= a.length; i++) for (j = 1; j <= b.length; j++) m[i][j] = Math.min(m[i - 1][j] + 1, m[i][j - 1] + 1, m[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); return m[a.length][b.length]; }
  function skel(w) {
    w = w.toLowerCase().replace(/[^a-z]/g, ''); w = w.replace(/^m(?=[pb])|^n(?=[dg])/, '');
    [['ph', 'f'], ['ck', 'k'], ['sh', 'c'], ['ch', 'c'], ['x', 'ks'], ['c', 'k'], ['q', 'k'], ['w', 'u']].forEach(function (p) { w = w.split(p[0]).join(p[1]); });
    w = w.charAt(0) + w.slice(1).replace(/[aeiouy]/g, ''); var m = { r: 'l', z: 's', v: 'f', d: 't', b: 'p', g: 'k', j: 'c' };
    return w.replace(/[rzvdbgj]/g, function (c) { return m[c]; }).replace(/(.)\1+/g, '$1');
  }
  function sounds(w, key) {
    if (w === key) return true; if (w.length < 4) return false; var sw = skel(w), sk = skel(key); if (sk.length < 3 || sw.charAt(0) !== sk.charAt(0)) return false;
    return (sw === sk && Math.abs(w.length - key.length) <= 3) || (1 - lev(sw, sk) / Math.max(sw.length, sk.length)) >= 0.8 && Math.abs(w.length - key.length) <= 3;
  }
  watch();
  window.StationMic = { LANGS: LANGS, lang: lang, setLang: setLang, sounds: sounds, say: say, stopSay: stopSay, utter: utter, voices: voices, pick: pick, ensure: ensure, help: help, unlock: unlock, test: speakTest };
})();
