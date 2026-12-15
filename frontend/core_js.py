PREAMBLE_JS = r'''
// BASE is injected by the server: '' when the panel is served at the root, or
// '/prefix' when it sits behind the endpoint's reverse proxy.
if(typeof BASE==='undefined')var BASE='';
var LOGO_ICON=BASE+'/static/icon-192.png';
var LOGO_FULL=BASE+'/static/logo-full.png';
var LOGO_FULL_DARK=BASE+'/static/logo-full-dark.png';
var A=BASE+'/api';
var POLL_DASH_MS=30000;
var POLL_MON_MS=60000;
var POLL_PENDING_MS=4000;
var TOAST_MS=4200;
var REQUEST_TIMEOUT_MS=25000;
var FOCUS_DELAY_MS=60;
'''
CORE_JS = r'''
function t(k){var d=T[S.lang]||T.en;return d[k]!=null?d[k]:(T.en[k]!=null?T.en[k]:k)}
function tf(k,o){var s=t(k);for(var x in o)s=s.split('{'+x+'}').join(o[x]);return s}
var TABS=['dashboard','monitor','users','settings','logs'];
function _tabFromHash(){var m=(location.hash||'').match(/^#\/(\w+)/);return m&&TABS.indexOf(m[1])>=0?m[1]:'dashboard'}
var S={auth:false,setup:false,setupLocked:false,totp:false,minPwLen:12,loading:true,tab:_tabFromHash(),
  status:null,users:[],settings:{},history:null,traffic:null,conns:null,online:null,summary:null,
  toasts:[],modal:null,menu:null,dbSize:null,connTimeline:null,perUser:null,perUser24:null,loginSecurity:null,
  telegram:null,monPeriod:24,pending:null,userFilter:'',userSort:'name_asc',monLoading:false,
  structuredSettings:null,panelSettings:null,sessions:null,totpOn:false,subscription:null,version:null,geo:null,
  logs:null,logsLoading:false,logSrc:'endpoint',logLevel:'',logQ:'',logLines:500,logAuto:false,
  lang:_ls('tt_lang')||((navigator.language||'').toLowerCase().indexOf('ru')===0?'ru':'en'),
  theme:_ls('tt_theme')||'system',online_:navigator.onLine!==false,installEvt:null,lastActivity:Date.now()};
function _ls(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}
function setLang(l){S.lang=l;_ls('tt_lang',l);document.documentElement.lang=l;R()}
function setTheme(th){S.theme=th;_ls('tt_theme',th);applyTheme();_resetCharts();R(function(){if(S.tab==='monitor')drawMonitorCharts()})}
function applyTheme(){document.documentElement.setAttribute('data-theme',S.theme);document.documentElement.lang=S.lang}

function _errMsg(d,r){
  var det=d&&d.detail;
  if(typeof det==='string')return det;
  if(Array.isArray(det)&&det.length){var f=det[0];return (f&&(f.msg||f.detail))||r.statusText||('HTTP '+r.status)}
  if(det&&typeof det==='object')return det.msg||det.detail||('HTTP '+r.status);
  return r.statusText||('HTTP '+r.status)}

function onUnauthorized(){
  if(!S.auth)return;
  S.auth=false;S.modal=null;S.menu=null;S.status=null;S.users=[];
  stopRefreshTimers();
  toast(t('session_expired'),true);checkAuth()}

// The endpoint's reverse proxy (1.1.0+) forwards request headers but drops the
// request body, so every POST would hang waiting for bytes that never arrive.
// The payload therefore travels base64url-encoded in x-tt-b* headers, which the
// panel turns back into a body before routing. Works with or without a proxy.
var TX_CHUNK=1500;          // chars per header
var TX_INLINE_MAX=16;       // headers before falling back to /api/_tx
var TX_PART=4000;           // chars per /api/_tx part

function _txEncode(s){
  var bytes=new TextEncoder().encode(s),bin='';
  for(var i=0;i<bytes.length;i++)bin+=String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')}
function _txSplit(s,size){var out=[];for(var i=0;i<s.length;i+=size)out.push(s.slice(i,i+size));return out}
// Never split between the halves of a surrogate pair.
function _txSplitText(s,size){
  var out=[],i=0;
  while(i<s.length){
    var end=Math.min(i+size,s.length);
    if(end<s.length){var c=s.charCodeAt(end-1);if(c>=0xD800&&c<=0xDBFF)end--}
    out.push(s.slice(i,end));i=end}
  return out}
async function _txUpload(body){
  var parts=_txSplitText(body,TX_PART);
  var id=(await api('/_tx/new')).id;
  for(var i=0;i<parts.length;i++)await api('/_tx',{method:'POST',body:JSON.stringify({id:id,seq:i,total:parts.length,data:parts[i]})});
  return id}

async function api(p,o){
  o=o||{};
  var opts={credentials:'same-origin',cache:'no-store'};
  for(var k in o)if(k!=='headers'&&k!=='body'&&k!=='json')opts[k]=o[k];
  var hdr={'Content-Type':'application/json'};
  if(o.headers)for(var hk in o.headers)hdr[hk]=o.headers[hk];
  var method=(o.method||'GET').toUpperCase();
  var body=o.json!==undefined?JSON.stringify(o.json):o.body;
  if(body!=null&&method!=='GET'&&method!=='HEAD'){
    var chunks=_txSplit(_txEncode(String(body)),TX_CHUNK);
    if(chunks.length<=TX_INLINE_MAX){
      hdr['X-Tt-B']=String(chunks.length);
      for(var ci=0;ci<chunks.length;ci++)hdr['X-Tt-B'+ci]=chunks[ci];
    }else hdr['X-Tt-U']=await _txUpload(String(body));
  }
  opts.headers=hdr;
  var ctrl=new AbortController();
  var timer=setTimeout(function(){ctrl.abort()},o.timeout||REQUEST_TIMEOUT_MS);
  var r;
  try{r=await fetch(A+p,Object.assign({},opts,{signal:ctrl.signal}))}
  catch(err){clearTimeout(timer);throw new Error(err&&err.name==='AbortError'?t('request_timeout'):t('network_error'))}
  clearTimeout(timer);
  var d={},txt='';
  try{txt=await r.text()}catch(e){}
  if(txt){try{d=JSON.parse(txt)}catch(e){d={}}}
  if(r.status===401&&p.indexOf('/auth-status')!==0&&p.indexOf('/login')!==0&&p.indexOf('/totp/disable')!==0&&p.indexOf('/change-password')!==0){onUnauthorized();throw new Error(t('session_expired'))}
  if(!r.ok){var er=new Error(_errMsg(d,r));er.status=r.status;throw er}
  return d}

// ── Toasts ──────────────────────────────────────────────────
var _toastId=0;
function toast(m,e){
  var id=++_toastId;
  S.toasts.push({id:id,m:m,e:!!e});
  if(S.toasts.length>3)S.toasts.shift();
  _paintToasts();
  setTimeout(function(){S.toasts=S.toasts.filter(function(x){return x.id!==id});_paintToasts()},e?TOAST_MS+2500:TOAST_MS)}
function _paintToasts(){
  var host=document.getElementById('toast-host');if(!host)return;
  host.replaceChildren.apply(host,S.toasts.map(function(x){
    return h('div',{className:'toast '+(x.e?'err':'ok'),role:x.e?'alert':'status'},ic(x.e?'alert':'check'),h('div',null,x.m))}))}

// ── Formatting ──────────────────────────────────────────────
function fmt(b){if(b==null||isNaN(b))return '0 B';var u=S.lang==='ru'?['Б','КБ','МБ','ГБ','ТБ']:['B','KB','MB','GB','TB'];var i=0;b=+b;while(b>=1024&&i<4){b/=1024;i++}return (i===0?b:b<10?b.toFixed(2):b<100?b.toFixed(1):b.toFixed(0))+' '+u[i]}
function num(n){return (n==null?0:n).toLocaleString(S.lang==='ru'?'ru-RU':'en-US')}
function ts2t(ts,spanHours){
  var d=new Date(ts*1000);var hh=String(d.getHours()).padStart(2,'0'),mm=String(d.getMinutes()).padStart(2,'0');
  if(spanHours!=null&&spanHours<=24)return hh+':'+mm;
  if(spanHours!=null&&spanHours>24*31)return d.toLocaleDateString(S.lang==='ru'?'ru-RU':'en-US',{day:'numeric',month:'short'});
  return d.getDate()+'.'+(d.getMonth()+1)+' '+hh+':00'}
function ts2dt(ts){return new Date(ts*1000).toLocaleString(S.lang==='ru'?'ru-RU':'en-US',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}
function ago(ts){if(!ts)return '—';var d=Math.max(0,Math.floor(Date.now()/1000-ts));if(d<60)return tf('ago_s',{n:d});if(d<3600)return tf('ago_m',{n:Math.floor(d/60)});if(d<86400)return tf('ago_h',{n:Math.floor(d/3600)});return tf('ago_d',{n:Math.floor(d/86400)})}
function fmtUptime(sec){if(!sec)return '—';var d=Math.floor(sec/86400),h_=Math.floor((sec%86400)/3600),m=Math.floor((sec%3600)/60);var u=S.lang==='ru'?['д','ч','м']:['d','h','m'];if(d>0)return d+u[0]+' '+h_+u[1];if(h_>0)return h_+u[1]+' '+m+u[2];return m+u[2]}
function enc(s){return encodeURIComponent(s)}
function geoText(g){if(!g)return '';var ru=S.lang==='ru';var city=(ru&&g.city_ru)||g.city||'',country=(ru&&g.country_ru)||g.country||'';if(country==='Local')return t('local_net');return [city,country].filter(Boolean).join(', ')}

function copyText(txt,msg){
  function ok(){toast(msg||t('copied'))}
  if(navigator.clipboard&&window.isSecureContext)return navigator.clipboard.writeText(txt).then(ok).catch(function(){_copyFallback(txt)&&ok()});
  if(_copyFallback(txt))ok();return Promise.resolve()}
function _copyFallback(txt){
  try{var ta=document.createElement('textarea');ta.value=txt;ta.setAttribute('readonly','');ta.style.position='fixed';ta.style.opacity='0';
    document.body.appendChild(ta);ta.select();var ok=document.execCommand('copy');document.body.removeChild(ta);
    if(!ok)toast(t('copy_failed'),true);return ok}catch(e){toast(t('copy_failed'),true);return false}}
function genPassword(n){var a='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789',out='',r=new Uint32Array(n||16);crypto.getRandomValues(r);for(var i=0;i<r.length;i++)out+=a[r[i]%a.length];return out}
function download(name,text,type){var b=new Blob([text],{type:type||'text/plain'});var u=URL.createObjectURL(b);var a=document.createElement('a');a.href=u;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u)},1000)}

// Run an async action with the button showing a spinner, re-enabled after.
function busy(btn,fn){
  if(!btn||btn.disabled)return Promise.resolve(btn?undefined:fn());
  var kids=Array.prototype.slice.call(btn.childNodes),w=btn.offsetWidth;
  btn.disabled=true;btn.style.minWidth=w+'px';btn.replaceChildren(h('span',{className:'spin'}));
  return Promise.resolve().then(fn).finally(function(){if(btn.isConnected){btn.disabled=false;btn.style.minWidth='';btn.replaceChildren.apply(btn,kids)}})}
function act(fn){return function(e){var b=e&&e.currentTarget;return busy(b,function(){return Promise.resolve(fn(b)).catch(function(er){toast(er.message,true)})})}}

// ── Small components ────────────────────────────────────────
function btn(label,o){o=o||{};var cls='btn'+(o.kind?' btn-'+o.kind:'')+(o.sm?' btn-sm':'')+(o.icOnly?' btn-ic':'')+(o.block?' btn-block':'')+(o.cls?' '+o.cls:'');
  return h('button',{type:'button',className:cls,onClick:o.onClick,disabled:!!o.disabled,title:o.title||(o.icOnly?label:null),'aria-label':o.icOnly?label:null,id:o.id||null},
    o.icon?ic(o.icon,o.sm?'i-sm':''):null,o.icOnly?null:(o.lblCls?h('span',{className:o.lblCls},label):label))}
function seg(opts,val,onChange,label,cls){
  return h('div',{className:'seg'+(cls?' '+cls:''),role:'group','aria-label':label||null},opts.map(function(o){
    return h('button',{type:'button','aria-pressed':String(o.v===val),title:o.title||null,'aria-label':o.aria||null,onClick:function(){if(o.v!==val)onChange(o.v)}},o.icon?ic(o.icon,'i-sm'):null,o.l||null)}))}
function sw(on,onChange,label,desc,o){o=o||{};
  return h('button',{type:'button',className:'sw',role:'switch','aria-checked':String(!!on),disabled:!!o.disabled,id:o.id||null,onClick:function(e){onChange(!on,e.currentTarget)}},
    h('span',{className:'sw-t'}),h('span',{className:'grow'},h('div',{className:'sw-l'},label),desc?h('div',{className:'sw-d'},desc):null))}
function fld(label,control,hint,id){return h('div',{className:'fld'},label?h('label',{for:id||null},label):null,control,hint?h('div',{className:'hint'},hint):null)}
// pairs: [[label,value],...]; each pair is its own row (see .kv in the CSS)
function kv(pairs,o){return h('dl',Object.assign({className:'kv'},o||{}),pairs.map(function(p){return h('div',null,h('dt',null,p[0]),h('dd',null,p[1]))}))}
function card(title,body,o){o=o||{};
  return h('section',{className:'card'+(o.cls?' '+o.cls:''),id:o.id||null,'aria-label':title||null},
    title||o.acts?h('div',{className:'card-h'},o.icon?ic(o.icon,'i-sm'):null,title?h('h2',null,title):null,o.acts?h('div',{className:'acts'},o.acts):null):null,
    o.desc?h('p',{className:'card-d'},o.desc):null,body)}
function pageHead(title,sub,acts){return h('div',{className:'ph'},h('div',null,h('h1',null,title),sub?h('div',{className:'sub'},sub):null),acts?h('div',{className:'acts'},acts):null)}
function banner(kind,icon,body,acts,cls){return h('div',{className:'ban ban-'+kind+(cls?' '+cls:''),role:kind==='e'?'alert':'status'},ic(icon),h('div',{className:'grow'},body),acts?h('div',{className:'acts'},acts):null)}
function empty(icon,text){return h('div',{className:'empty'},ic(icon),h('div',null,text))}
function skel(hgt,n){var a=[];for(var i=0;i<(n||1);i++)a.push(h('div',{className:'skel',style:{height:hgt+'px',marginBottom:'12px'}}));return a}

// Responsive table: cols [{k,l,cls,full,r(row)}]; on phones each row becomes a card.
var _moreState={};
function rtable(key,cols,rows,limit){
  var open=!!_moreState[key],shown=(limit&&!open)?rows.slice(0,limit):rows;
  var tbl=h('div',{className:'rt-w'},h('table',{className:'rt'},
    h('thead',null,h('tr',null,cols.map(function(c){return h('th',{className:c.cls||null,scope:'col'},c.l)}))),
    h('tbody',null,shown.map(function(row){return h('tr',null,cols.map(function(c){
      var v=c.r?c.r(row):row[c.k];return h('td',{className:((c.cls||'')+(c.full?' full':'')).trim()||null,'data-l':c.l||null},(v==null||v==='')&&c.l?'—':v)}))}))));
  if(!limit||rows.length<=limit)return tbl;
  return h('div',null,tbl,h('div',{className:'more'},btn(open?t('show_less'):tf('show_all',{n:rows.length}),{sm:true,kind:'g',onClick:function(){_moreState[key]=!open;R()}})))}

// ── Menus (popover on desktop, bottom sheet on phones) ─────
function openMenu(e,items,title){
  var r=e.currentTarget.getBoundingClientRect();
  S.menu={items:items,title:title||null,top:r.bottom+6,right:Math.max(8,window.innerWidth-r.right),anchor:e.currentTarget};R(function(){var f=document.querySelector('.menu button');if(f)f.focus()})}
function closeMenu(){var a=S.menu&&S.menu.anchor;S.menu=null;R();if(a&&a.isConnected)a.focus()}
function renderMenu(){
  var m=S.menu;
  var top=Math.min(m.top,window.innerHeight-(m.items.length*44+20));
  return [h('div',{className:'menu-scrim',onClick:closeMenu}),
    h('div',{className:'menu',role:'menu',style:{top:Math.max(8,top)+'px',right:m.right+'px'},onKeydown:_menuKeys},
      m.title?h('div',{className:'mh'},m.title):null,
      m.items.map(function(it){
        if(it==='-')return h('hr');
        return h('button',{type:'button',role:'menuitem',className:it.danger?'danger':null,onClick:function(e){S.menu=null;R();it.onClick(e)}},it.icon?ic(it.icon):null,it.l)}))]}
function _menuKeys(e){
  var b=Array.prototype.slice.call(document.querySelectorAll('.menu button'));var i=b.indexOf(document.activeElement);
  if(e.key==='ArrowDown'){e.preventDefault();(b[i+1]||b[0]).focus()}
  else if(e.key==='ArrowUp'){e.preventDefault();(b[i-1]||b[b.length-1]).focus()}}

// ── Router ──────────────────────────────────────────────────
function go(tab){if(location.hash!=='#/'+tab)location.hash='#/'+tab;else _enterTab(tab)}
window.addEventListener('hashchange',function(){_enterTab(_tabFromHash())});
function _enterTab(tab){
  S.tab=tab;S.menu=null;window.scrollTo(0,0);
  if(!S.auth){R();return}
  if(tab==='monitor')loadMonitorAll();
  else if(tab==='logs')loadLogs();
  else if(tab==='settings')loadSettings();
  else if(tab==='users')loadUsers();
  else loadAll();
  R();
  var main=document.getElementById('main');if(main)main.focus({preventScroll:true})}
// Handlers live in el.__h and are invoked through one stable dispatcher per
// event type. Re-rendering then only swaps the function in __h — no listener
// churn, and a patched node never keeps a stale closure.
function _bindHandler(e,type,fn){
  e.__h=e.__h||{};
  var had=(e.__h[type]!==undefined);
  e.__h[type]=fn;
  if(!had){
    e.addEventListener(type,function(ev){
      var f=e.__h&&e.__h[type];
      if(f)return f.call(e,ev);
    });
  }
}

var _PROPS={checked:1,selected:1,disabled:1};

function h(t,a){
  var e=document.createElement(t);
  e.__a=a||{};
  var deferValue=null;
  if(a){
    var keys=Object.keys(a);
    for(var ki=0;ki<keys.length;ki++){
      var k=keys[ki],v=a[k];
      // null/undefined/false mean "no such attribute" (never the string "null")
      if(v==null||(v===false&&k.substr(0,2)!=='on'))continue;
      if(k==='style'&&typeof v==='object')Object.assign(e.style,v);
      else if(k.substr(0,2)==='on')_bindHandler(e,k.slice(2).toLowerCase(),v);
      else if(k==='className')e.className=v;
      else if(k==='value'){deferValue=v}
      else if(_PROPS[k]){if(v!==false&&v!=null)e[k]=v}
      else e.setAttribute(k,v);
    }
  }
  for(var i=2;i<arguments.length;i++){
    var x=arguments[i];
    if(Array.isArray(x)){for(var j=0;j<x.length;j++)appendNode(e,x[j])}
    else{appendNode(e,x)}
  }
  if(deferValue!==null){e.value=deferValue;e.__val=deferValue}
  return e}

function appendNode(e,x){if(x==null||x===false||x===undefined)return;if(typeof x==='number')x=String(x);if(typeof x==='string')e.appendChild(document.createTextNode(x));else if(x.nodeType)e.appendChild(x);else if(Array.isArray(x)){for(var i=0;i<x.length;i++)appendNode(e,x[i])}}


// ─── Incremental DOM update ──────────────────────────────
function _sameNode(a,b){
  if(a.nodeType!==b.nodeType)return false;
  if(a.nodeType===3)return true;
  if(a.nodeName!==b.nodeName)return false;
  // an explicit id is treated as identity, so slots never get swapped
  if(a.id||b.id)return a.id===b.id;
  return true}

function _patchAttrs(oldEl,newEl){
  var oa=oldEl.__a||{}, na=newEl.__a||{};
  // styles set inline by h()
  if(na.style&&typeof na.style==='object'){
    var sk=Object.keys(na.style);
    for(var i=0;i<sk.length;i++){
      if(oldEl.style[sk[i]]!==newEl.style[sk[i]])oldEl.style[sk[i]]=newEl.style[sk[i]];
    }
  }
  if(oldEl.className!==newEl.className)oldEl.className=newEl.className;
  // attributes present on the new node
  var na2=newEl.attributes;
  for(var j=0;j<na2.length;j++){
    var at=na2[j];
    if(at.name==='style'||at.name==='class')continue;
    if(oldEl.getAttribute(at.name)!==at.value)oldEl.setAttribute(at.name,at.value);
  }
  // attributes that disappeared. A <canvas> is owned by Chart.js once a chart
  // is attached: it sets width/height to the backing-store size, and the
  // vnode never carries them. Stripping them reset the bitmap to 300x150 on
  // every refresh, and CSS stretched that into a blurry, cropped chart.
  var isCanvas=oldEl.tagName==='CANVAS';
  var oa2=oldEl.attributes;
  for(var k=oa2.length-1;k>=0;k--){
    var an=oa2[k].name;
    if(an==='style'||an==='class')continue;
    if(isCanvas&&(an==='width'||an==='height'))continue;
    // <details open> belongs to the user, like a typed value.
    if(oldEl.tagName==='DETAILS'&&an==='open')continue;
    if(!newEl.hasAttribute(an))oldEl.removeAttribute(an);
  }
  // real properties
  var pk=Object.keys(_PROPS);
  for(var p=0;p<pk.length;p++){
    var name=pk[p];
    if(name in na || name in oa){
      var want=(name in na)?(na[name]===false||na[name]==null?false:na[name]):false;
      if(oldEl[name]!==want)oldEl[name]=want;
    }
  }
  // swap handlers in place — the dispatcher stays attached
  if(newEl.__h){
    var hk=Object.keys(newEl.__h);
    for(var hi=0;hi<hk.length;hi++)_bindHandler(oldEl,hk[hi],newEl.__h[hk[hi]]);
  }
  if(oldEl.__h){
    var ok=Object.keys(oldEl.__h);
    for(var oi=0;oi<ok.length;oi++){
      if(!newEl.__h||newEl.__h[ok[oi]]===undefined)oldEl.__h[ok[oi]]=null;
    }
  }
  // never fight the user for the field they are typing in
  if(newEl.__val!==undefined&&document.activeElement!==oldEl&&oldEl.value!==newEl.__val){
    oldEl.value=newEl.__val;
  }
  oldEl.__a=na;
}

function _patch(parent,oldNode,newNode){
  if(!oldNode&&!newNode)return;
  if(!oldNode){parent.appendChild(newNode);return}
  if(!newNode){parent.removeChild(oldNode);return}
  if(!_sameNode(oldNode,newNode)){parent.replaceChild(newNode,oldNode);return}
  if(oldNode.nodeType===3){
    if(oldNode.nodeValue!==newNode.nodeValue)oldNode.nodeValue=newNode.nodeValue;
    return;
  }
  if(oldNode.nodeType!==1)return;
  // Icons are immutable: same icon and class, keep; otherwise swap the node.
  if(oldNode.namespaceURI===_SVGNS){
    if(oldNode.__icon!==newNode.__icon||oldNode.getAttribute('class')!==newNode.getAttribute('class'))parent.replaceChild(newNode,oldNode);
    return}
  // a canvas keeps its Chart.js instance only if we leave the element alone
  if(oldNode.nodeName==='CANVAS'){_patchAttrs(oldNode,newNode);return}
  _patchAttrs(oldNode,newNode);
  var oldKids=[],newKids=[],n;
  for(n=0;n<oldNode.childNodes.length;n++)oldKids.push(oldNode.childNodes[n]);
  for(n=0;n<newNode.childNodes.length;n++)newKids.push(newNode.childNodes[n]);
  var max=Math.max(oldKids.length,newKids.length);
  for(var i=0;i<max;i++)_patch(oldNode,oldKids[i],newKids[i]);
}

function patchInto(container,newChildren){
  var oldKids=[],i;
  for(i=0;i<container.childNodes.length;i++)oldKids.push(container.childNodes[i]);
  var max=Math.max(oldKids.length,newChildren.length);
  for(i=0;i<max;i++)_patch(container,oldKids[i],newChildren[i]);
}


// ── Render loop ────────────────────────────────────────────
function _captureFocus(){var a=document.activeElement;if(!a||!a.id)return null;var f={id:a.id,st:null,en:null};try{f.st=a.selectionStart;f.en=a.selectionEnd}catch(e){}return f}
function _restoreFocus(f){if(!f)return;var el=document.getElementById(f.id);if(!el)return;try{el.focus({preventScroll:true});if(f.st!=null&&el.setSelectionRange)el.setSelectionRange(f.st,f.en)}catch(e){}}
function isEditing(){var a=document.activeElement;if(!a)return false;var tg=(a.tagName||'').toLowerCase();return tg==='input'||tg==='textarea'||tg==='select'||a.isContentEditable===true}
function Rbg(cb){R(cb)}
var _rTimer=null,_rCallbacks=[];
function R(cb){if(cb)_rCallbacks.push(cb);if(_rTimer)return;_rTimer=requestAnimationFrame(function(){_rTimer=null;_doRender();var cbs=_rCallbacks.slice();_rCallbacks=[];for(var i=0;i<cbs.length;i++){try{cbs[i]()}catch(e){console.error('render callback failed:',e)}}})}
function _slots(){
  var root=document.getElementById('root');
  var ids=['modal-slot','menu-slot','app-slot'],got={};
  ids.forEach(function(id){got[id]=document.getElementById(id)});
  if(!got['modal-slot']||!got['menu-slot']||!got['app-slot']){
    // Fixed slots keep positions stable, so a modal appearing never makes the
    // patcher mistake the app subtree for the modal subtree.
    root.replaceChildren();
    ids.forEach(function(id){var d=document.createElement('div');d.id=id;root.appendChild(d);got[id]=d})}
  return got}
function _doRender(){
  var s=_slots();var focus=_captureFocus();
  try{
    patchInto(s['modal-slot'],S.modal?[renderModal()]:[]);
    patchInto(s['menu-slot'],S.menu?renderMenu():[]);
    var body;
    if(S.loading)body=h('div',{className:'center'},h('div',{className:'spin'}),t('loading'));
    else if(!S.auth)body=renderLogin();
    else body=renderApp();
    patchInto(s['app-slot'],[body]);
    if(focus&&document.activeElement!==document.getElementById(focus.id))_restoreFocus(focus);
    if(S.modal&&S.modal.qr)paintQr();
    if(S.tab==='monitor'&&window.Chart)drawMonitorCharts();
    document.body.style.overflow=(S.modal||(S.menu&&window.innerWidth<=640))?'hidden':'';
  }catch(err){
    console.error('render error:',err);
    s['app-slot'].replaceChildren(h('div',{className:'center'},ic('alert','i-lg'),h('b',null,t('render_error')),h('pre',{className:'code'},String(err&&err.message||err))))}}

function logo(cls){return [h('img',{src:LOGO_FULL,alt:'TrustTunnel',className:'logo-l '+(cls||'')}),h('img',{src:LOGO_FULL_DARK,alt:'TrustTunnel',className:'logo-d '+(cls||'')})]}

// ── Login ──────────────────────────────────────────────────
function prefsControls(){
  return [seg([{v:'en',l:'EN'},{v:'ru',l:'RU'}],S.lang,setLang,t('language')),
    seg([{v:'light',icon:'sun',aria:t('theme_light'),title:t('theme_light')},{v:'dark',icon:'moon',aria:t('theme_dark'),title:t('theme_dark')},{v:'system',icon:'monitor',aria:t('theme_system'),title:t('theme_system')}],S.theme,setTheme,t('theme'),'seg-ic')]}
function renderLogin(){
  if(S.setupLocked)return h('div',{className:'login'},h('div',{className:'login-c'},logo(),h('h1',null,t('setup_locked_title')),h('p',null,t('setup_locked_msg'))));
  var isS=S.setup;
  var submit=function(e){
    if(e)e.preventDefault();
    var pw=(document.getElementById('login-pw')||{}).value||'';
    var code=(document.getElementById('login-otp')||{}).value||'';
    var b=document.getElementById('login-btn');
    busy(b,function(){return isS?doSetup(pw):doLogin(pw,code)})};
  return h('div',{className:'login'},h('form',{className:'login-c',onSubmit:submit,'aria-labelledby':'login-h'},
    logo(),
    h('h1',{id:'login-h'},isS?t('initial_setup'):t('sign_in_title')),
    h('p',null,isS?tf('create_admin_pw_n',{n:S.minPwLen}):t('enter_admin_pw')),
    fld(null,h('input',{className:'in',type:'password',id:'login-pw',autocomplete:isS?'new-password':'current-password',placeholder:t('password'),'aria-label':t('password'),required:'',autofocus:''})),
    (!isS&&S.totp)?fld(null,h('input',{className:'in otp',id:'login-otp',inputmode:'numeric',autocomplete:'one-time-code',maxlength:'6',pattern:'[0-9]*',placeholder:'000000','aria-label':t('totp_code')}),t('totp_login_hint')):null,
    h('button',{type:'submit',className:'btn btn-p btn-block',id:'login-btn'},isS?t('create_password'):t('sign_in')),
    h('div',{className:'login-f'},prefsControls())))}

// ── Shell ──────────────────────────────────────────────────
var NAV=[{id:'dashboard',icon:'home'},{id:'monitor',icon:'activity'},{id:'users',icon:'users'},{id:'settings',icon:'settings'},{id:'logs',icon:'logs'}];
function navLabel(id){return t('nav_'+id)}
function accountMenu(e){
  var items=[];
  if(S.installEvt)items.push({l:t('install_app'),icon:'install',onClick:installApp});
  items.push({l:t('change_admin_pw'),icon:'key',onClick:chgAdmin});
  items.push({l:(S.lang==='ru'?'English':'Русский'),icon:'globe',onClick:function(){setLang(S.lang==='ru'?'en':'ru')}});
  items.push({l:t('theme')+': '+t('theme_'+S.theme),icon:S.theme==='light'?'sun':S.theme==='dark'?'moon':'monitor',onClick:function(){setTheme(S.theme==='light'?'dark':S.theme==='dark'?'system':'light')}});
  items.push('-');
  items.push({l:t('logout'),icon:'logout',danger:true,onClick:doLogout});
  openMenu(e,items,(S.status&&S.status.domain)||null)}
function srvChip(){
  var s=S.status,up=s&&s.service&&s.service.active;
  return h('div',{className:'srv',title:up?t('online'):t('offline')},h('span',{className:'dot '+(s?(up?'on':'off'):'')}),h('b',{className:'ellipsis'},(s&&s.domain)||'…'))}
function renderApp(){
  var pend=S.pending&&S.pending.pending;
  return h('div',{className:'shell'},
    h('aside',{className:'side','aria-label':t('navigation')},
      h('div',{className:'brand'},logo()),
      srvChip(),
      h('nav',{className:'nav'},NAV.map(function(n){
        return h('a',{href:'#/'+n.id,'aria-current':S.tab===n.id?'page':null},ic(n.icon),navLabel(n.id),
          n.id==='users'&&S.users.length?h('span',{className:'count'},String(S.users.length)):null,
          n.id==='settings'&&pend?h('span',{className:'count',style:{background:'var(--or-bg)',color:'var(--or)'}},'!'):null)})),
      h('div',{className:'side-foot'},
        S.installEvt?btn(t('install_app'),{icon:'install',sm:true,kind:'g',onClick:installApp}):null,
        h('div',{className:'side-prefs'},prefsControls()),
        h('div',{className:'side-acct'},btn(t('change_admin_pw'),{icon:'key',sm:true,kind:'g',onClick:chgAdmin,title:t('change_admin_pw'),lblCls:'ellipsis'}),btn(t('logout'),{icon:'logout',sm:true,kind:'g',icOnly:true,onClick:doLogout})),
        h('div',{className:'ver'},'panel '+((S.version&&S.version.panel)||'')+(S.version&&S.version.endpoint?' · endpoint '+S.version.endpoint:'')))),
    h('div',{className:'main'},
      h('header',{className:'top'},
        h('img',{src:LOGO_ICON,alt:'',className:'mark'}),
        h('div',{className:'grow',style:{minWidth:0}},h('div',{className:'top-t ellipsis'},(S.status&&S.status.domain)||'TrustTunnel'),
          h('div',{className:'top-s row'},h('span',{className:'dot '+(S.status&&S.status.service?(S.status.service.active?'on':'off'):'')}),
            S.status&&S.status.service?(S.status.service.active?t('online'):t('offline')):'…')),
        btn(t('menu'),{icon:'more',icOnly:true,kind:'g',onClick:accountMenu})),
      h('main',{className:'content',id:'main',tabindex:'-1'},
        !S.online_?banner('e','alert',t('offline_banner')):null,
        pend?renderPending():null,
        h('div',{className:'page',id:'pg-'+S.tab},
          S.tab==='dashboard'?renderDash():S.tab==='monitor'?renderMonitor():S.tab==='users'?renderUsers():S.tab==='settings'?renderSettings():renderLogs()))),
    h('nav',{className:'bnav','aria-label':t('navigation')},NAV.map(function(n){
      return h('a',{href:'#/'+n.id,'aria-current':S.tab===n.id?'page':null,'aria-label':navLabel(n.id)},ic(n.icon),t('nav_short_'+n.id),n.id==='settings'&&pend?h('span',{className:'badge-dot'}):null)})))}

function _pendingDetail(d){
  return (d||'').split(', ').filter(Boolean).map(function(p){
    var i=p.indexOf(':'),k=i>=0?p.slice(0,i):p,v=i>=0?p.slice(i+1):'';var key='reason_'+k;var lbl=t(key)!==key?t(key):k;return v?lbl+' '+v:lbl}).join(' · ')}
function renderPending(){
  var p=S.pending;
  var when=p.mode==='auto'?t('pending_auto'):p.mode==='night'?tf('pending_night',{h:String(p.night_hour).padStart(2,'0')+':00'}):t('pending_manual');
  return banner('w','clock',[h('b',null,t('pending_title')),' ',h('span',{className:'dim'},_pendingDetail(p.detail)),h('div',{className:'muted',style:{marginTop:'2px'}},when+(p.sessions?' · '+tf('pending_sessions',{n:p.sessions}):''))],
    [btn(t('apply_now'),{kind:'p',sm:true,icon:'restart',onClick:function(e){confirmApply(e)}})],'pending')}
function confirmApply(){
  var n=(S.pending&&S.pending.sessions)||0;
  confirmModal({title:t('apply_now'),msg:n?tf('apply_confirm_n',{n:n}):t('apply_confirm'),ok:t('apply_now'),danger:false,onOk:function(){return applyReload()}})}
'''
