(function(){
var calm=matchMedia("(prefers-reduced-motion:reduce)").matches;
/* tap ripple on buttons */
if(!calm)document.addEventListener("pointerdown",function(e){var b=e.target.closest(".btn");if(!b||b.disabled)return;var r=b.getBoundingClientRect(),s=Math.max(r.width,r.height)*1.6,d=document.createElement("span");d.className="rip";d.style.cssText="width:"+s+"px;height:"+s+"px;left:"+(e.clientX-r.left-s/2)+"px;top:"+(e.clientY-r.top-s/2)+"px";b.appendChild(d);setTimeout(function(){d.remove()},650)});
/* working state on submit buttons (also stops double taps) */
document.addEventListener("submit",function(e){var f=e.target;if(e.defaultPrevented||f.dataset.noload!==undefined)return;var b=e.submitter||f.querySelector("button.btn:not(.ghost)");if(!b||b.dataset.noload!==undefined)return;setTimeout(function(){b.classList.add("loading");b.setAttribute("aria-busy","true");b.style.pointerEvents="none"},0);setTimeout(function(){b.classList.remove("loading");b.style.pointerEvents=""},12000)});
window.addEventListener("pageshow",function(){document.querySelectorAll(".btn.loading").forEach(function(b){b.classList.remove("loading");b.style.pointerEvents=""})});
/* messages fade away after a few seconds */
document.querySelectorAll(".flash.ok").forEach(function(f){setTimeout(function(){f.classList.add("gone")},6500)});
/* little pop when a number changes */
window.bump=function(el){if(calm||!el)return;el.classList.remove("bump");void el.offsetWidth;el.classList.add("bump")};
})();
/* dropdown lists with a small picture next to every choice */
(function(){
var NS="http://www.w3.org/2000/svg";
function icon(n){return '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-'+n+'"/></svg>'}
function pick(sel,o){var n=sel.name||"",t=(o.text||"").toLowerCase();
 if(n=="from"||n=="to"||n=="pickup")return o.value===""?"search":"pin";
 if(n=="route_id"||n=="route")return "road";
 if(n=="trip"||n=="trip_id"||n=="bus_id")return "bus";
 if(n=="target")return "qr";if(n=="role")return t.indexOf("admin")>-1?"lock":"users";
 if(/cash/.test(t))return "cash";if(/tingg|mobile|momo|airtel|mtn|zamtel|phone|sms/.test(t))return "phone";
 if(/card|bank/.test(t))return "card";if(/later|station|counter/.test(t))return "station";
 if(/refund/.test(t))return "cash";if(/parcel|luggage/.test(t))return "parcel";
 if(/^(yes|on|enabled|show|allow)|\byes\b|\bon\b/.test(t))return "check";
 if(/^(no|off|disabled|hide)|\boff\b|\bno\b/.test(t))return "x";
 if(/paid|valid|confirm|board|done|active|open|ok/.test(t))return "check";
 if(/wait|hold|pending|load/.test(t))return "clock";if(/cancel|expire|void|closed|inactive/.test(t))return "x";
 if(/ticket|seat/.test(t))return "ticket";
 return "dot"}
var open=null;
function close(){if(!open)return;open.box.classList.remove("open");open.list.remove();open.btn.setAttribute("aria-expanded","false");open=null}
function build(sel){
 if(sel.multiple||sel.size>1||sel.dataset.plain!==undefined||sel.closest(".dd"))return;
 var box=document.createElement("div");box.className="dd";if(sel.style.width)box.style.width=sel.style.width;
 sel.parentNode.insertBefore(box,sel);box.appendChild(sel);sel.tabIndex=-1;
 var btn=document.createElement("button");btn.type="button";btn.className="ddb";btn.setAttribute("aria-haspopup","listbox");btn.setAttribute("aria-expanded","false");
 box.insertBefore(btn,sel);
 if(sel.getAttribute("style")&&/font-size/.test(sel.getAttribute("style")))btn.style.fontSize=sel.style.fontSize;
 if(/padding/.test(sel.getAttribute("style")||""))btn.style.padding=sel.style.padding,btn.style.minWidth="0";
 function label(){var o=sel.options[sel.selectedIndex];btn.innerHTML='<span class="ib">'+icon(o?pick(sel,o):"dot")+'</span><span class="lbl"></span><svg class="car" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>';btn.querySelector(".lbl").textContent=o?o.text:"";btn.disabled=sel.disabled}
 label();sel.addEventListener("change",label);
 if(sel.form)sel.form.addEventListener("reset",function(){setTimeout(label,0)});
 function show(){
  if(open&&open.box===box){close();return}close();label();
  var list=document.createElement("div");list.className="ddl";list.setAttribute("role","listbox");var hi=sel.selectedIndex;
  Array.prototype.forEach.call(sel.options,function(o,i){if(o.hidden)return;var d=document.createElement("div");d.className="o"+(i==sel.selectedIndex?" sel":"");d.setAttribute("role","option");d.dataset.i=i;d.style.animationDelay=Math.min(i,14)*18+"ms";
   d.innerHTML='<span class="ib">'+icon(pick(sel,o))+'</span><span class="t"></span>';d.querySelector(".t").textContent=o.text;
   d.addEventListener("mousedown",function(e){e.preventDefault()});
   d.addEventListener("click",function(){choose(i)});list.appendChild(d)});
  var si=null;
  if(sel.options.length>8&&sel.dataset.nosearch===undefined){si=document.createElement("input");si.type="search";si.className="dds";si.placeholder="Search...";si.setAttribute("aria-label","Search the list");si.autocomplete="off";list.insertBefore(si,list.firstChild);
   function vis(){return Array.prototype.filter.call(list.querySelectorAll(".o"),function(c){return c.style.display!="none"})}
   function hl(c){Array.prototype.forEach.call(list.querySelectorAll(".o"),function(x){x.classList.toggle("hi",x===c)});if(c){open.hi=+c.dataset.i;c.scrollIntoView({block:"nearest"})}}
   si.addEventListener("input",function(){var q=si.value.trim().toLowerCase();Array.prototype.forEach.call(list.querySelectorAll(".o"),function(c){c.style.display=!q||c.textContent.toLowerCase().indexOf(q)>-1?"":"none"});var v=vis();hl(v[0]||null)});
   si.addEventListener("keydown",function(e){var v=vis(),cur=list.querySelector(".o.hi"),k=v.indexOf(cur);
    if(e.key=="ArrowDown"){e.preventDefault();hl(v[Math.min(v.length-1,k+1)])}
    else if(e.key=="ArrowUp"){e.preventDefault();hl(v[Math.max(0,k-1)])}
    else if(e.key=="Enter"){e.preventDefault();if(cur)choose(+cur.dataset.i)}
    else if(e.key=="Escape"){e.preventDefault();close();btn.focus()}
    else if(e.key=="Tab"){close()}
    e.stopPropagation()})}
  document.body.appendChild(list);
  var r=btn.getBoundingClientRect(),vh=innerHeight,below=vh-r.bottom-12,above=r.top-12,up=below<220&&above>below;
  list.style.minWidth=Math.max(r.width,200)+"px";list.style.maxWidth=Math.min(innerWidth-16,420)+"px";
  list.style.maxHeight=Math.max(140,Math.min(340,(up?above:below)))+"px";
  var left=Math.min(r.left,innerWidth-list.offsetWidth-8);list.style.left=Math.max(8,left)+"px";
  if(up){list.classList.add("up");list.style.bottom=(vh-r.top+6)+"px"}else list.style.top=(r.bottom+6)+"px";
  box.classList.add("open");btn.setAttribute("aria-expanded","true");open={box:box,list:list,btn:btn,sel:sel,hi:hi};
  var cur=list.querySelector(".sel");if(cur)cur.scrollIntoView({block:"nearest"});if(si&&!matchMedia("(pointer:coarse)").matches)si.focus();
 }
 function choose(i){var ch=sel.selectedIndex!=i;sel.selectedIndex=i;close();label();btn.focus();if(ch){sel.dispatchEvent(new Event("input",{bubbles:true}));sel.dispatchEvent(new Event("change",{bubbles:true}))}}
 function move(d){var n=sel.options.length,i=open?open.hi:sel.selectedIndex;do{i+=d}while(i>=0&&i<n&&sel.options[i].disabled);if(i<0||i>=n)return;
  if(open){open.hi=i;Array.prototype.forEach.call(open.list.children,function(c){c.classList.toggle("hi",+c.dataset.i===i)});var c=open.list.querySelector(".hi");if(c)c.scrollIntoView({block:"nearest"})}else choose(i)}
 btn.addEventListener("click",show);
 btn.addEventListener("keydown",function(e){
  if(e.key=="ArrowDown"){e.preventDefault();if(!open)show();move(1)}
  else if(e.key=="ArrowUp"){e.preventDefault();if(!open)show();move(-1)}
  else if(e.key=="Enter"&&open){e.preventDefault();choose(open.hi)}
  else if(e.key=="Escape"&&open){e.preventDefault();close()}
  else if(e.key=="Tab"&&open){close()}
  else if(e.key.length==1&&/\S/.test(e.key)){var k=e.key.toLowerCase(),n=sel.options.length,s=(open?open.hi:sel.selectedIndex);for(var j=1;j<=n;j++){var i=(s+j)%n;if(sel.options[i].text.toLowerCase().indexOf(k)==0){if(open){open.hi=i;Array.prototype.forEach.call(open.list.children,function(c){c.classList.toggle("hi",+c.dataset.i===i)});var c=open.list.querySelector(".hi");if(c)c.scrollIntoView({block:"nearest"})}else choose(i);break}}}
 });
}
document.addEventListener("mousedown",function(e){if(open&&!open.list.contains(e.target)&&!open.box.contains(e.target))close()});
addEventListener("resize",close);addEventListener("scroll",function(e){if(open&&!open.list.contains(e.target))close()},true);
function run(){Array.prototype.forEach.call(document.querySelectorAll("select:not([data-native])"),build)}
if(document.readyState=="loading")document.addEventListener("DOMContentLoaded",run);else run();
})();

/* the bus stops now and then: some passengers get off, others climb aboard, and the windows show who is on */
(function(){var f=document.querySelector(".bgfx");if(!f||!f.querySelector(".cbus")||matchMedia("(prefers-reduced-motion:reduce)").matches)return;
var pp=[].slice.call(f.querySelectorAll(".pp")),wp=[].slice.call(f.querySelectorAll(".wp")),occ=[0,0,0,0],tm=[];
function later(fn,ms){tm.push(setTimeout(fn,ms))}
function plan(){var full=occ.filter(Boolean).length,leave=[],board=[],i;
 if(!full){board=[0,1,2,3]}else{for(i=0;i<4&&leave.length<2;i++)if(occ[i])leave.push(i);var free=[];for(i=0;i<4;i++)if(!occ[i]||leave.indexOf(i)>-1)free.push(i);board=free.slice(0,2)}
 return {leave:leave,board:board}}
function halt(){var pl=plan(),k=0;
 pp.forEach(function(e){e.className.baseVal=e.className.baseVal.replace(/ ?(in|out|off)/g,"")+" off"});
 pl.leave.forEach(function(w,n){var e=pp[k++];e.setAttribute("class","pp p"+k+" out");var dl=n*.9;e.style.animationDelay=dl+"s";later(function(){wp[w].classList.remove("on");occ[w]=0},(dl+.7)*1000)});
 var base=pl.leave.length?2.0:0;
 pl.board.forEach(function(w,n){var e=pp[k++];e.setAttribute("class","pp p"+k+" in");var dl=base+n*.9;e.style.animationDelay=dl+"s";later(function(){wp[w].classList.add("on");occ[w]=1},(dl+3.75)*1000)});
 f.classList.add("halt");later(go,8200)}
function go(){f.classList.remove("halt");later(halt,16000)}
later(halt,9000)})();

/* installable app: register the helper and offer the Install button where the phone allows it */
(function(){if("serviceWorker" in navigator&&(location.protocol==="https:"||location.hostname==="localhost"))navigator.serviceWorker.register("/sw.js").catch(function(){});
var ev=null,b=document.getElementById("inst");
addEventListener("beforeinstallprompt",function(e){e.preventDefault();ev=e;if(b)b.hidden=false});
if(b)b.addEventListener("click",function(){if(!ev)return;ev.prompt();ev.userChoice.finally(function(){ev=null;b.hidden=true})});
addEventListener("appinstalled",function(){if(b)b.hidden=true});
})();

try{if(window.PT&&PT.connect){var x=document.querySelectorAll('.appsrv');for(var i=0;i<x.length;i++)x[i].classList.add('inapp')}}catch(e){}

function PTmode(){var b=document.body;b.classList.toggle('lm');document.cookie='mode='+(b.classList.contains('lm')?'light':'dark')+';path=/;max-age=31536000;samesite=lax'}
(function(){
function jget(k){try{return JSON.parse(localStorage.getItem(k)||"[]")}catch(e){return[]}}
var sb=document.querySelector("form.sbar");
if(sb){sb.addEventListener("submit",function(){try{var f=new FormData(sb),o={f:f.get("from")||"",t:f.get("to")||"",d:f.get("date")||"",v:f.get("via")||""};if(!o.f&&!o.t)return;var l=jget("ptrecent").filter(function(x){return !(x.f==o.f&&x.t==o.t&&x.v==o.v)});l.unshift(o);localStorage.setItem("ptrecent",JSON.stringify(l.slice(0,5)))}catch(e){}})}
var rc=document.getElementById("recent");
if(rc){var l=jget("ptrecent");if(l.length){var today=new Date().toISOString().slice(0,10),names={"":"Any","direct":"One way","return":"Return","connect":"Connection"};
rc.innerHTML="<h3>Your last searches</h3><div class='rc-row'></div>";var row=rc.querySelector(".rc-row");
l.forEach(function(x){var a=document.createElement("a");a.className="rc";var q="?from="+encodeURIComponent(x.f)+"&to="+encodeURIComponent(x.t)+"&date="+(x.d>=today?x.d:today)+(x.v?"&via="+x.v:"");a.href=q;
a.innerHTML="<b></b><span></span>";a.querySelector("b").textContent=(x.f||"Any town")+" \u279c "+(x.t||"Any town");a.querySelector("span").textContent=names[x.v||""];row.appendChild(a)});rc.hidden=false}}
var bar=document.querySelector(".sortbar"),list=document.getElementById("rlist");
if(bar&&list){bar.addEventListener("click",function(e){var b=e.target.closest("[data-sort]");if(!b)return;bar.querySelectorAll("[data-sort]").forEach(function(c){c.classList.toggle("on",c===b)});
var k=b.dataset.sort,items=[].slice.call(list.querySelectorAll(":scope > .res"));
var val={dep:function(r){return r.dataset.dep||""},fare:function(r){return parseFloat(r.dataset.fare)||0},dur:function(r){var d=parseFloat(r.dataset.dur)||0;return d?d:1e9},left:function(r){return -(parseFloat(r.dataset.left)||0)}}[k];
items.sort(function(a,b){var x=val(a),y=val(b);return x<y?-1:x>y?1:0});items.forEach(function(r){list.appendChild(r)})})}
})();
(function(){var sb=document.querySelector("form.sbar");if(!sb)return;var rd=sb.querySelector(".sf-rd");if(!rd)return;function t(){var r=sb.querySelector("input[name=via]:checked");rd.style.display=(r&&r.value==="return")?"":"none"}sb.addEventListener("change",t);t()})();
function PTlang(c){document.cookie='lang='+c+';path=/;max-age=31536000;samesite=lax';try{sessionStorage.setItem('ptstep','1')}catch(e){}location.reload()}
function PTsetmode(m){document.body.classList.toggle('lm',m==='light');document.cookie='mode='+m+';path=/;max-age=31536000;samesite=lax';PTmarkmode()}
function PTmarkmode(){var l=document.body.classList.contains('lm');document.querySelectorAll('.wl-m').forEach(function(b){b.classList.toggle('on',(b.dataset.m==='light')===l)})}
function PTstep(d){var w=document.getElementById('welcome');if(!w)return;var n=(d==='end')?6:(PTcur+d);PTshow(Math.max(0,Math.min(6,n)))}
var PTcur=0;
function PTshow(n){var w=document.getElementById('welcome');if(!w)return;PTcur=n;try{sessionStorage.setItem('ptstep',n)}catch(e){}w.querySelectorAll('.wl-s').forEach(function(s){s.classList.toggle('on',+s.dataset.s===n)});w.querySelectorAll('.wl-dots i').forEach(function(d,i){d.classList.toggle('on',i<=n)});w.classList.toggle('first',n===0);w.classList.toggle('last',n===6);var st=w.querySelector('.wl-steps');if(st)st.scrollTop=0}
function PTwelcome(){try{sessionStorage.removeItem('ptstep')}catch(e){}document.cookie='welcome=1;path=/;max-age=31536000;samesite=lax';var w=document.getElementById('welcome');if(w)w.remove();document.body.classList.remove('wl-open')}
(function(){if(document.getElementById('welcome')){document.body.classList.add('wl-open');PTmarkmode();var n=0;try{n=+sessionStorage.getItem('ptstep')||0}catch(e){}PTshow(n)}})();

/* page banner pictures change by themselves (slow cross-fade) */
(function(){var w=document.querySelectorAll('.pgb-i.slides,.hero-img.slides');if(!w.length)return;var calm=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
w.forEach(function(box){var im=box.querySelectorAll('img');if(im.length<2||calm)return;var i=0;im.forEach(function(x,n){if(x.classList.contains('on'))i=n});
setInterval(function(){if(document.hidden)return;im[i].classList.remove('on');i=(i+1)%im.length;im[i].classList.add('on')},5500)})})();

/* v1.90 bus-app extras: swap, recent searches, time chips, badges, seat bar, countdown */
(function(){
var $=function(s,r){return (r||document).querySelector(s)},$$=function(s,r){return [].slice.call((r||document).querySelectorAll(s))};
function ls(k,v){try{if(v===undefined)return JSON.parse(localStorage.getItem(k)||"null");localStorage.setItem(k,JSON.stringify(v))}catch(e){return null}}
/* 1. swap + recent searches on the search form */
var sb=$("#sb");
if(sb&&$("select[name=from]",sb)&&$("select[name=to]",sb)){
 var fs=$("select[name=from]",sb),ts=$("select[name=to]",sb),sfs=fs.closest(".sf"),sts=ts.closest(".sf");
 function setv(s,v){var ok=false;[].forEach.call(s.options,function(o){if(o.value===v||o.text===v)ok=true});s.value=ok?v:"";s.dispatchEvent(new Event("change",{bubbles:true}))}
 var sw=document.createElement("button");sw.type="button";sw.className="swap";sw.setAttribute("aria-label","Swap From and To");sw.innerHTML='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4v16M7 20l-3-3M7 20l3-3M17 20V4M17 4l-3 3M17 4l3 3"/></svg>';
 sts.parentNode.insertBefore(sw,sts);
 sw.onclick=function(){var a=fs.value,b=ts.value;setv(fs,b);setv(ts,a);sw.classList.add("spin");setTimeout(function(){sw.classList.remove("spin")},400)};
 sb.addEventListener("submit",function(){if(!fs.value||!ts.value)return;var r=(ls("ptrecent")||[]).filter(function(x){return !(x.f===fs.value&&x.t===ts.value)});r.unshift({f:fs.value,t:ts.value});ls("ptrecent",r.slice(0,4))});
 var rc=ls("ptrecent")||[];
 if(rc.length){var w=document.createElement("div");w.className="recent";w.innerHTML='<span>Recent</span>';
  rc.forEach(function(x){var b=document.createElement("button");b.type="button";b.className="chip";b.textContent=x.f+" \u2192 "+x.t;b.onclick=function(){setv(fs,x.f);setv(ts,x.t);sb.scrollIntoView({behavior:"smooth",block:"center"})};w.appendChild(b)});
  sb.parentNode.insertBefore(w,sb)}
}
/* 2. results: time-of-day chips and Cheapest / Fastest badges */
var rl=$("#rlist"),sbar=$(".sortbar");
if(rl&&sbar){
 var cks=$$(".f-time");
 if(cks.length){var tc=document.createElement("div");tc.className="tchips";tc.innerHTML='<span>Leaves</span>';
  [["m","Morning","5-12"],["a","Afternoon","12-5"],["e","Evening","5-9"],["n","Night","9-5"]].forEach(function(x){var b=document.createElement("button");b.type="button";b.className="chip";b.dataset.k=x[0];b.innerHTML=x[1]+' <small>'+x[2]+'</small>';
   b.onclick=function(){var c=cks.filter(function(c){return c.value===x[0]})[0];if(c){c.checked=!c.checked;c.dispatchEvent(new Event("change",{bubbles:true}));b.classList.toggle("on",c.checked)}};tc.appendChild(b)});
  sbar.parentNode.insertBefore(tc,sbar.nextSibling);
  cks.forEach(function(c){c.addEventListener("change",function(){var b=$('.tchips .chip[data-k="'+c.value+'"]');if(b)b.classList.toggle("on",c.checked)})});
  var rs0=$("#f-reset");if(rs0)rs0.addEventListener("click",function(){$$(".tchips .chip").forEach(function(b){b.classList.remove("on")})})}
 var rs=$$(".res");
 if(rs.length>1){var mf=1e12,md=1e12;rs.forEach(function(r){var f=+r.dataset.fare,d=+r.dataset.dur;if(f<mf)mf=f;if(d>0&&d<md)md=d});
  rs.forEach(function(r){var box=$(".r-co",r);if(!box)return;var add=function(t,c){var s=document.createElement("em");s.className="rbd "+c;s.textContent=t;box.appendChild(s)};
   if(+r.dataset.fare===mf)add("Cheapest","c");if(md<1e12&&+r.dataset.dur===md)add("Fastest","f")})}
}
/* 3. seat page: sticky summary bar */
var bf=$("#bf");
if(bf&&bf.dataset.fare!==undefined&&$$("input[name=seat]",bf).length){
 var bar=document.createElement("div");bar.className="sbk";bar.hidden=true;bar.innerHTML='<div><small></small><b></b></div><button type="button" class="btn">Continue</button>';document.body.appendChild(bar);
 var fare=parseFloat(bf.dataset.fare)||0,part=bf.dataset.part==="1",cur=bf.dataset.cur||"K";
 function upd(){var s=$$("input[name=seat]:checked",bf).map(function(c){return c.value.replace(/^EX/,"+")});
  bar.hidden=!s.length;if(!s.length){document.body.classList.remove("hasbar");return}
  $("small",bar).textContent=s.length+(s.length>1?" seats: ":" seat: ")+s.join(", ");
  var per=fare;if(part&&typeof LEG!=="undefined"){var pk=bf.querySelector("input[name=pickup]:checked")||bf.querySelector("select[name=pickup]"),v=pk?pk.value:"",b0=(/^\d+$/.test(v)&&LEG.pts[v]!=null)?LEG.pts[v]:0,d=document.getElementById("drop"),dv=d?d.value:"end",e=(dv==="end")?LEG.total:LEG.pts[dv];per=(e!=null&&e>b0+.5)?(e-b0):0}
  $("b",bar).textContent=per?cur+(per*s.length).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2}):"Price shown at payment";document.body.classList.add("hasbar")}
 bf.addEventListener("change",upd);upd();
 $(".btn",bar).onclick=function(){var n=$("input[name=name]",bf),p=$("input[name=phone]",bf);if(n&&p&&n.value.trim()&&p.value.trim()&&bf.reportValidity()){bf.requestSubmit()}else{var d=$("#dt");if(d)d.scrollIntoView({behavior:"smooth",block:"start"});if(n&&!n.value.trim())setTimeout(function(){n.focus({preventScroll:true})},500)}}
}
/* 4. ticket: countdown to departure */
var cd=$("#cdn");
if(cd){var m=(cd.dataset.dep||"").match(/(\d+)-(\d+)-(\d+)[ T](\d+):(\d+)/);
 if(m){var dep=new Date(+m[1],+m[2]-1,+m[3],+m[4],+m[5]).getTime();
  function tick(){var ms=dep-Date.now(),h=3600000;cd.hidden=false;
   if(ms<-6*h){cd.hidden=true;return}
   if(ms<0){cd.innerHTML='<b>Your bus has left</b>';cd.classList.add("late");return}
   if(ms<30*60000){cd.innerHTML='<small>Boarding time</small><b>Departs in '+Math.max(1,Math.round(ms/60000))+' min</b>';cd.classList.add("soon");return}
   var d=Math.floor(ms/(24*h)),hh=Math.floor(ms%(24*h)/h),mm=Math.floor(ms%h/60000);
   cd.innerHTML='<small>Your bus leaves in</small><b>'+(d?d+'d ':'')+hh+'h '+mm+'m</b>'}
  tick();setInterval(tick,30000)}}
})();
document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest(".of-cp");if(!b)return;var c=b.dataset.c;function ok(){b.textContent="Copied";setTimeout(function(){b.textContent="Copy"},1600)}
 try{if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(c).then(ok,ok);return}}catch(x){}
 var i=document.createElement("input");i.value=c;document.body.appendChild(i);i.select();try{document.execCommand("copy")}catch(x){}i.remove();ok()});
/* v1.97 easier booking: day chips and same-town check on the search card */
(function(){var sb=document.querySelector("form.sbar");if(!sb)return;var di=sb.querySelector("input[name=date]");
if(di&&!sb.querySelector(".dchips")){var box=document.createElement("div");box.className="dchips";
function iso(n){var d=new Date();d.setDate(d.getDate()+n);var m=d.getMonth()+1,x=d.getDate();return d.getFullYear()+"-"+(m<10?"0":"")+m+"-"+(x<10?"0":"")+x}
[["Today",0],["Tomorrow",1],["In 2 days",2]].forEach(function(a){var b=document.createElement("button");b.type="button";b.textContent=a[0];b.dataset.v=iso(a[1]);b.onclick=function(){di.value=b.dataset.v;sync()};box.appendChild(b)});
di.parentNode.appendChild(box);function sync(){[].forEach.call(box.children,function(b){b.className=(di.value===b.dataset.v)?"on":""})}di.addEventListener("change",sync);sync()}
var msg=document.createElement("div");msg.className="sb-err";msg.hidden=true;sb.insertBefore(msg,sb.querySelector("button.btn.big"));
sb.addEventListener("submit",function(e){var f=sb.querySelector("[name=from]").value,t=sb.querySelector("[name=to]").value;
if(f&&t&&f===t){e.preventDefault();msg.hidden=false;msg.textContent="You chose the same town twice. Please choose a different town to travel to.";return}
if(!f||!t){e.preventDefault();msg.hidden=false;msg.textContent=!f?"Please choose the town you are leaving from.":"Please choose the town you are going to.";return}
msg.hidden=true})})();
/* v1.97 print and save: inside the phone app this opens the phone's print screen (print or Save as PDF) */
function PTprint(){try{if(window.PT&&PT.print){PT.print();return false}}catch(e){}window.print();return false}
