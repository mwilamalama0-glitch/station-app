/* Voice commands for passengers: say where you are going, pick seats, choose how to pay. */
(function(){
var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
var btn=document.getElementById("vz"),box=document.getElementById("vzp");
if(!btn||!box)return;
var tt=document.getElementById("vzt"),hh=document.getElementById("vzh"),sp=document.getElementById("vzs");
var towns=[];try{towns=JSON.parse(document.getElementById("vz-towns").textContent)||[]}catch(e){}
var rec=null,on=false,hideT=0;
try{if(localStorage.getItem("vzs")==="0")sp.checked=false}catch(e){}
sp.addEventListener("change",function(){try{localStorage.setItem("vzs",sp.checked?"1":"0")}catch(e){}});
var HELP='Try saying:<br>&bull; &ldquo;Lusaka to Kitwe tomorrow&rdquo;<br>&bull; &ldquo;Buses to Kabwe on Friday&rdquo;<br>&bull; &ldquo;Seat 3A and 3B&rdquo;<br>&bull; &ldquo;My name is Mary, my number is 0971234567&rdquo;<br>&bull; &ldquo;Continue&rdquo;, &ldquo;Pay with Tingg&rdquo;, &ldquo;Pay at the station&rdquo;<br>&bull; &ldquo;Find my ticket&rdquo;, &ldquo;Buses loading now&rdquo;';
function show(head,html,keep){clearTimeout(hideT);box.hidden=false;tt.textContent=head;hh.innerHTML=html||"";if(!keep)hideT=setTimeout(function(){if(!on)box.hidden=true},9000)}
function say(m){show(m,"");try{if(sp.checked&&(window.speechSynthesis||window.PTVoice)){if(window.StationMic)StationMic.say(m);else{speechSynthesis.cancel();speechSynthesis.speak(new SpeechSynthesisUtterance(m))}}}catch(e){}}
function pad(n){return (n<10?"0":"")+n}
function iso(d){return d.getFullYear()+"-"+pad(d.getMonth()+1)+"-"+pad(d.getDate())}
function add(d,n){var x=new Date(d.getTime());x.setDate(x.getDate()+n);return x}
var WD=["sunday","monday","tuesday","wednesday","thursday","friday","saturday"],MO=["january","february","march","april","may","june","july","august","september","october","november","december"];
function parseDate(t){var now=new Date();now.setHours(12,0,0,0);var m,d=null,i;
 if(/day after tomorrow|after tomorrow/.test(t))d=add(now,2);else if(/tomorrow/.test(t))d=add(now,1);else if(/\btoday\b|tonight|this evening|this morning/.test(t))d=now;
 else if((m=t.match(/\b(?:(\d{1,2})(?:st|nd|rd|th)?(?: of)? (january|february|march|april|may|june|july|august|september|october|november|december)|(january|february|march|april|may|june|july|august|september|october|november|december) (\d{1,2})(?:st|nd|rd|th)?)\b/))){
  var day=+(m[1]||m[4]),mo=MO.indexOf(m[2]||m[3]);d=new Date(now.getFullYear(),mo,day,12);if(d<add(now,-1))d=new Date(now.getFullYear()+1,mo,day,12)}
 else if((m=t.match(/\b(next |this |on )?(sunday|monday|tuesday|wednesday|thursday|friday|saturday)\b/))){
  var w=WD.indexOf(m[2]),diff=(w-now.getDay()+7)%7;if(m[1]==="next "&&diff===0)diff=7;if(m[1]==="next "&&diff>0&&diff<2)diff+=0;d=add(now,diff)}
 return d?iso(d):""}
function lev(a,b){var m=[],i,j;for(i=0;i<=a.length;i++){m[i]=[i]}for(j=0;j<=b.length;j++)m[0][j]=j;
 for(i=1;i<=a.length;i++)for(j=1;j<=b.length;j++)m[i][j]=Math.min(m[i-1][j]+1,m[i][j-1]+1,m[i-1][j-1]+(a[i-1]===b[j-1]?0:1));return m[a.length][b.length]}
function findTowns(t){var words=t.split(/\s+/),hits=[];
 towns.forEach(function(tn){var key=tn.toLowerCase().replace(/[^a-z]/g,""),n=tn.split(/\s+/).length,best=-1;
  for(var i=0;i<words.length;i++)for(var k=Math.max(1,n-1);k<=n+1&&i+k<=words.length;k++){var w=words.slice(i,i+k).join("").replace(/[^a-z]/g,"");
   if(!w)continue;var tol=key.length>=5?2:(key.length>=4?1:0);if(w===key||(tol&&w[0]===key[0]&&lev(w,key)<=tol&&Math.abs(w.length-key.length)<=tol)||(window.StationMic&&StationMic.sounds(w,key))){best=i;break}}
  if(best>-1)hits.push({name:tn,at:best,prev:(words[best-1]||""),prev2:(words[best-2]||"")})});
 hits.sort(function(a,b){return a.at-b.at});return hits}
function bestAlt(res){var best=res[0].transcript,sc=-1;for(var k=0;k<res.length;k++){var t=res[k].transcript,c=findTowns(t.toLowerCase()).length;if(c>sc){sc=c;best=t}}return best}
function pickTowns(t){var h=findTowns(t),from="",to="";
 h.forEach(function(x){if(/^(from|leaving|out)$/.test(x.prev)||x.prev==="of"&&x.prev2==="out")from=from||x.name;else if(/^(to|for|towards|into|reach)$/.test(x.prev))to=to||x.name});
 var rest=h.filter(function(x){return x.name!==from&&x.name!==to});
 if(!from&&!to){if(rest.length>=2){from=rest[0].name;to=rest[1].name}else if(rest.length===1)to=rest[0].name}
 else if(rest.length){if(!from)from=rest[0].name;else if(!to)to=rest[0].name}
 return {from:from,to:to}}
var NUM={zero:0,oh:0,o:0,one:1,two:2,three:3,four:4,five:5,six:6,seven:7,eight:8,nine:9};
function digits(t){var out="",w=t.split(/\s+/),mul=1;w.forEach(function(x){if(x==="double"){mul=2;return}if(x==="triple"){mul=3;return}
 var d=/^\d+$/.test(x)?x:(x in NUM?String(NUM[x]):"");if(d){for(var i=0;i<mul;i++)out+=d;mul=1}});return out}
function el(s){return document.querySelector(s)}
function fire(e){e.dispatchEvent(new Event("input",{bubbles:true}));e.dispatchEvent(new Event("change",{bubbles:true}))}
function setSel(name,val){var s=el('select[name="'+name+'"]');if(!s)return;for(var i=0;i<s.options.length;i++)if(s.options[i].text===val||s.options[i].value===val){s.selectedIndex=i;fire(s);return}}
function search(f,t,d,spoken){var q=[];if(f)q.push("from="+encodeURIComponent(f));if(t)q.push("to="+encodeURIComponent(t));if(d)q.push("date="+d);
 var form=el("form.sbar");
 say(spoken);
 if(form){setSel("from",f);setSel("to",t);var di=form.querySelector('input[name="date"]');if(di)di.value=d||"";setTimeout(function(){form.submit()},900)}
 else setTimeout(function(){location.href="/?"+(q.join("&")||"x=1")},900)}
function handle(raw){var t=(raw||"").toLowerCase().replace(/[.,!?]/g," ").replace(/\s+/g," ").trim();if(!t)return;
 show("Heard: \u201c"+raw+"\u201d","",true);
 var m;
 if(/^(help|what can i say|commands)/.test(t)){show("You can say:",HELP,true);return}
 if(/(stop|cancel|never mind|be quiet)/.test(t)&&t.length<20){try{speechSynthesis.cancel()}catch(e){}box.hidden=true;return}
 var bf=el("#bf"),pf=el(".pm-list");
 /* seats */
 if(bf&&(m=t.match(/\bseats?\b(.*)/)||t.match(/\b(\d{1,2}\s?[a-d])\b/))){
  var seats=[],re=/(\d{1,2})\s?-?\s?([a-d])\b/g,x,txt=(m[1]!==undefined?m[1]:t);if(!/\d/.test(txt))txt=t;
  txt=txt.replace(/\bto\b/g,"2").replace(/\bfor\b/g,"4").replace(/\bwon\b/g,"1");
  while((x=re.exec(txt)))seats.push(x[1]+x[2].toUpperCase());
  if(seats.length){var ok=[],bad=[],un=/\b(remove|unselect|clear|deselect)\b/.test(t);
   seats.forEach(function(s){var i=el('input[name="seat"][value="'+s+'"]');if(!i||i.disabled){bad.push(s);return}if(i.checked===un){i.checked=!un;fire(i)}ok.push(s)});
   say((ok.length?(un?"Removed seat ":"Selected seat ")+ok.join(" and ")+". ":"")+(bad.length?"Seat "+bad.join(" and ")+" is not available.":""));return}}
 /* details on the booking form */
 if(bf){
  if((m=t.match(/(?:my name is|name is|i am|i'm|call me) ([a-z' -]+?)(?: (?:and )?(?:my )?(?:number|phone|mobile)|$)/))){var ni=el('input[name="name"]');if(ni){ni.value=m[1].replace(/\b\w/g,function(c){return c.toUpperCase()});fire(ni);say("Name set to "+ni.value+".");if(!/number|phone|mobile/.test(t))return}}
  if(/(number|phone|mobile)/.test(t)){var dg=digits(t.replace(/.*(?:number|phone|mobile)( is)?/,""));if(dg.length>=9){var pi=el('input[name="phone"]');if(pi){pi.value=dg;fire(pi);say("Phone number set to "+dg.split("").join(" ")+".");return}}}
  if((m=t.match(/(?:pick(?:ed)? (?:me )?up|join|board|get on)(?: at| in| from)? (.+)/))||(m=t.match(/^(?:at |from )?(?:the )?(bus station|[a-z ]+)$/))&&/(station|at )/.test(t)){
   var want=(m[1]||"").replace(/^the /,"").trim(),labs=[].slice.call(document.querySelectorAll("label.pk")),hit=null;
   labs.forEach(function(l){var n=(l.querySelector("b")||{}).textContent||"";if(!hit&&n&&(n.toLowerCase().indexOf(want)>-1||want.indexOf(n.toLowerCase())>-1))hit=l});
   if(hit){var r=hit.querySelector("input");r.checked=true;fire(r);say("You will join at "+hit.querySelector("b").textContent+".");return}}
  if(/\b(continue|go to payment|proceed|book now|book it|next)\b/.test(t)){say("Continuing to payment.");setTimeout(function(){if(bf.requestSubmit)bf.requestSubmit();else bf.submit()},700);return}}
 /* payment page */
 if(pf){var form2=pf.closest("form");
  var choose=function(v,msg){var r=form2.querySelector('input[name="method"][value="'+v+'"]');if(!r)return false;r.checked=true;fire(r);say(msg);return true};
  if(/(pay at the station|pay later|at the station|reserve)/.test(t)){if(choose("later","Pay at the station selected. Say confirm to reserve."))return}
  if(/(tingg|mobile money|pay now|pay with|airtel|mtn|zamtel)/.test(t)){if(choose("tingg","Pay with Tingg selected. Say confirm to send the payment request to your phone."))return}
  if(/\b(confirm|yes|go ahead|submit|do it)\b/.test(t)){say("Confirming.");setTimeout(function(){if(form2.requestSubmit)form2.requestSubmit();else form2.submit()},600);return}}
 /* pages */
 if(/(find|open|show|get).*(ticket|booking)|my ticket|my booking/.test(t)){say("Opening find my ticket.");setTimeout(function(){location.href="/find"},700);return}
 if(/(loading|leaving now|line ?up|departures|boarding now)/.test(t)){say("Showing buses loading now.");var a=[].slice.call(document.querySelectorAll(".top a")).filter(function(x){return /lineup|loading/.test(x.getAttribute("href"))})[0];setTimeout(function(){a?location.href=a.getAttribute("href"):0},700);return}
 if(/(track|where is).*(bus)/.test(t)){var tl=[].slice.call(document.querySelectorAll("a")).filter(function(x){return /\/track\//.test(x.getAttribute("href")||"")})[0];if(tl){say("Opening the live map.");setTimeout(function(){location.href=tl.href},600)}else say("Open your ticket first, then say track my bus.");return}
 if(/(start my journey|scroll down|go down)/.test(t)){scrollBy({top:innerHeight*.8,behavior:"smooth"});return}
 if(/(scroll up|go up|top of the page)/.test(t)){scrollTo({top:0,behavior:"smooth"});return}
 if(/^(go back|back)$/.test(t)){history.back();return}
 if(/(home|book a ticket|start again|new search)/.test(t)&&!findTowns(t).length){say("Taking you to the booking page.");setTimeout(function(){location.href="/"},700);return}
 /* journey search */
 var tw=pickTowns(t);
 if(tw.from||tw.to){var d=parseDate(t);var nice=(tw.from?"from "+tw.from+" ":"")+(tw.to?"to "+tw.to:"")+(d?" on "+new Date(d+"T12:00").toLocaleDateString("en-GB",{weekday:"long",day:"numeric",month:"long"}):"");
  search(tw.from,tw.to,d,"Looking for buses "+nice.trim()+".");return}
 var d2=parseDate(t);if(d2&&/(travel|date|day|on|for)/.test(t)){var di=el('input[name="date"]');if(di){di.value=d2;fire(di);say("Date set.");return}}
 say("Sorry, I did not catch that. Say help to hear what you can say.");show("Sorry, I did not catch that.",HELP,true)}
window.StationVoice={handle:handle};
/* microphone */
btn.hidden=false;var hint=document.querySelector(".vzhint");if(hint)hint.hidden=false;
function stop(){on=false;btn.classList.remove("on");try{rec&&rec.stop()}catch(e){}}
btn.addEventListener("click",function(){
 if(on){stop();return}
 if(!window.isSecureContext){if(window.StationMic)StationMic.help("insecure");else show("Voice needs a secure address","Open this site with https:// (or on the computer running it) to use the microphone.");return}
 if(!SR){show("Voice is not supported here","Try Chrome or Edge, or type your search.");return}
 var go=function(){try{speechSynthesis.cancel()}catch(e){}
 rec=new SR();rec.lang=window.StationMic?StationMic.lang():"en-ZA";rec.interimResults=true;rec.maxAlternatives=5;rec.continuous=false;var fin="";
 rec.onstart=function(){on=true;btn.classList.add("on");show("Listening...",HELP,true)};
 rec.onresult=function(e){var s="";for(var i=e.resultIndex;i<e.results.length;i++){s+=e.results[i][0].transcript;if(e.results[i].isFinal)fin=bestAlt(e.results[i])}tt.textContent="\u201c"+(fin||s)+"\u201d"};
 rec.onerror=function(e){stop();if((e.error==="not-allowed"||e.error==="service-not-allowed")&&window.StationMic){box.hidden=true;StationMic.help("denied",go);return}var m=e.error==="not-allowed"||e.error==="service-not-allowed"?"Microphone is blocked. Allow it in your browser settings.":(e.error==="no-speech"?"I did not hear anything. Tap the microphone and try again.":"Voice error: "+e.error);show(m,"")};
 rec.onend=function(){var was=on;on=false;btn.classList.remove("on");if(fin)handle(fin);else if(was&&box.hidden===false&&/Listening/.test(tt.textContent))show("I did not hear anything.","")};
 try{rec.start()}catch(e){stop()}};
 if(window.StationMic){StationMic.unlock();StationMic.ensure(go)}else go()});
document.addEventListener("keydown",function(e){if(e.key==="Escape"&&on)stop()});
})();
