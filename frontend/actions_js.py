ACTIONS_JS = r'''
// ── Auth ───────────────────────────────────────────────────
async function checkAuth(){
  try{var r=await api('/auth-status');S.auth=r.authenticated;S.setup=r.setup_required;S.setupLocked=!!r.setup_locked;S.totp=!!r.totp;if(r.min_password_len)S.minPwLen=r.min_password_len}
  catch(e){S.auth=false}
  S.loading=false;R();
  if(S.auth){startRefreshTimers();_enterTab(S.tab);api('/version').then(function(v){S.version=v;R()}).catch(function(){})}}
async function doLogin(pw,code){
  if(!pw){toast(t('password')+': '+t('required'),true);return}
  try{await api('/login',{method:'POST',json:{password:pw,code:code||''}});S.auth=true;S.loading=false;R();startRefreshTimers();_enterTab(S.tab);api('/version').then(function(v){S.version=v;R()}).catch(function(){})}
  catch(e){toast(e.message,true);var el=document.getElementById(S.totp?'login-otp':'login-pw');if(el){el.value='';el.focus()}}}
async function doSetup(pw){
  if(!pw||pw.length<S.minPwLen){toast(tf('pw_too_short',{n:S.minPwLen}),true);return}
  try{await api('/setup',{method:'POST',json:{password:pw}});S.setup=false;await doLogin(pw)}catch(e){toast(e.message,true)}}
async function doLogout(){
  try{await api('/logout',{method:'POST'})}catch(e){}
  S.auth=false;S.modal=null;S.menu=null;stopRefreshTimers();R()}

// ── Loading ────────────────────────────────────────────────
function _safe(p,fallback){return api(p).catch(function(){return fallback===undefined?null:fallback})}
async function loadAll(){
  var r=await Promise.all([api('/status').catch(function(e){toast(e.message,true);return S.status}),api('/users').catch(function(){return null}),
    _safe('/monitoring/summary'),_safe('/pending-reload'),_safe('/restart-history'),_safe('/monitoring/online'),_safe('/panel-settings')]);
  S.status=r[0]||S.status;if(r[1])S.users=r[1].users;if(r[2])S.summary=r[2];if(r[3])S.pending=r[3];
  if(r[4])S.restartHistory=r[4].history;if(r[5])S.online=r[5];if(r[6])S.panelSettings=r[6].settings;
  if(S.status&&S.status.domain)document.title=S.status.domain+' · TrustTunnel';
  R()}
async function loadUsers(){
  var r=await Promise.all([api('/users').catch(function(e){toast(e.message,true);return null}),_safe('/user-notes'),_safe('/monitoring/per-user?hours=24'),_safe('/pending-reload'),S.status?null:_safe('/status')]);
  if(r[0])S.users=r[0].users;if(r[1])S.userNotes=r[1].notes||{};if(r[2])S.perUser24=r[2];if(r[3])S.pending=r[3];if(r[4])S.status=r[4];
  R()}
async function loadMonitorAll(){
  S.monLoading=true;R();
  var h_=S.monPeriod;
  var r=await Promise.all([_safe('/monitoring/history?hours='+h_),_safe('/monitoring/traffic?hours='+h_),_safe('/monitoring/conn-timeline?hours='+h_),
    _safe('/monitoring/online'),_safe('/monitoring/connections?hours='+h_),_safe('/monitoring/db-size'),_safe('/monitoring/per-user?hours='+h_),
    S.panelSettings?null:_safe('/panel-settings'),S.status?null:_safe('/status')]);
  S.history=r[0];S.traffic=r[1];S.connTimeline=r[2];S.online=r[3];S.conns=r[4];S.dbSize=r[5];S.perUser=r[6];
  if(r[7])S.panelSettings=r[7].settings;if(r[8])S.status=r[8];
  S.monLoading=false;R(drawMonitorCharts)}
async function loadSettings(){
  var r=await Promise.all([_safe('/settings'),_safe('/settings/structured'),_safe('/security/logins'),_safe('/telegram'),_safe('/panel-settings'),
    _safe('/sessions'),_safe('/totp'),_safe('/subscription'),_safe('/geo-status'),_safe('/pending-reload'),S.status?null:_safe('/status'),_safe('/cluster')]);
  if(r[0])S.settings=r[0];S.structuredSettings=r[1];S.loginSecurity=r[2];if(r[3])S.telegram=r[3].telegram;if(r[4])S.panelSettings=r[4].settings;
  S.sessions=r[5];S.totpOn=!!(r[6]&&r[6].enabled);S.subscription=r[7];S.geo=r[8];if(r[9])S.pending=r[9];if(r[10])S.status=r[10];S.cluster=r[11];
  S.settingsLoaded=true;R()}
async function loadLogs(quiet){
  if(!quiet){S.logsLoading=true;R()}
  try{var r=await api('/logs?lines='+S.logLines+'&source='+S.logSrc+'&level='+enc(S.logLevel)+'&q='+enc(S.logQ));S.logs=r.lines||[];S.logsErr=r.error||''}
  catch(e){if(!quiet)toast(e.message,true)}
  S.logsLoading=false;R(function(){if(S.logAuto){var el=document.getElementById('logview');if(el)el.scrollTop=el.scrollHeight}})}
async function refreshPending(){try{S.pending=await api('/pending-reload');R()}catch(e){}}
function _afterChange(){refreshPending();setTimeout(refreshPending,RELOAD_POLL_FIRST)}
var RELOAD_POLL_FIRST=6500;

// ── Users ──────────────────────────────────────────────────
async function addUser(u,p,note){
  u=(u||'').trim();
  if(!u){toast(t('username')+': '+t('required'),true);return}
  var r=await api('/users',{method:'POST',json:{username:u,password:p||''}});
  if(note){try{await api('/users/'+enc(r.username)+'/note',{method:'PUT',json:{note:note}});S.userNotes[r.username]=note}catch(e){toast(t('note_save_failed')+': '+e.message,true)}}
  S.modal={t:'created',u:r.username,p:r.password};R();
  loadUsers();_afterChange()}
async function toggleUser(u){
  var r=await api('/users/'+enc(u)+'/toggle',{method:'PUT'});
  var x=S.users.find(function(z){return z.username===u});if(x)x.enabled=r.enabled;
  toast(r.enabled?tf('user_enabled_n',{u:u}):tf('user_disabled_n',{u:u}));R();_afterChange()}
function deleteUser(u){
  confirmModal({title:t('delete_user'),msg:tf('delete_confirm_n',{u:u}),ok:t('btn_del'),danger:true,onOk:async function(){
    await api('/users/'+enc(u),{method:'DELETE'});toast(tf('deleted_n',{u:u}));S.modal=null;loadUsers();_afterChange()}})}
async function userPassword(u){return (await api('/users/'+enc(u)+'/password')).password}
async function revealPassword(u){var pw=await userPassword(u);S.modal={t:'pw',u:u,p:pw};R()}
async function copyUserPassword(u){var pw=await userPassword(u);copyText(pw,t('password_copied'))}
async function showCfg(u,f){var r=await api('/users/'+enc(u)+'/config?fmt='+enc(f||'deeplink'));S.modal={t:'cfg',u:u,c:r.config,f:r.format,qr:r.format==='deeplink'};R()}
async function saveNote(u,txt){
  txt=(txt||'').trim();
  await api('/users/'+enc(u)+'/note',{method:'PUT',json:{note:txt}});
  if(txt)S.userNotes[u]=txt;else delete S.userNotes[u];toast(t('note_saved'));S.modal=null;R()}
async function importCsv(){
  var inp=document.createElement('input');inp.type='file';inp.accept='.csv,text/csv';
  inp.onchange=function(){if(!inp.files[0])return;var rd=new FileReader();rd.onload=function(){
    api('/users/import',{method:'POST',json:{csv:rd.result}}).then(function(d){toast(tf('import_success',{count:d.added||0}));loadUsers();if(d.added)_afterChange()})
      .catch(function(e){toast(t('import_error')+': '+e.message,true)})};rd.readAsText(inp.files[0])};inp.click()}
async function exportUsersCsv(){
  var r=await fetch(A+'/users/export',{credentials:'same-origin',cache:'no-store'});
  if(r.status===401){onUnauthorized();return}
  if(!r.ok)throw new Error('HTTP '+r.status);
  download('users-'+((S.status&&S.status.domain)||'server')+'.csv',await r.text(),'text/csv')}

// ── Service ────────────────────────────────────────────────
async function applyReload(){
  try{await api('/apply-reload',{method:'POST',timeout:60000});toast(t('applied_ok'));S.modal=null}
  catch(e){S.modal=null;toast(e.message,true)}
  refreshPending();setTimeout(loadAll,1500)}
function confirmRestart(){
  var n=(S.status&&S.status.live&&S.status.live.sessions)||0;
  confirmModal({title:t('restart_vpn'),msg:n?tf('restart_confirm_n',{n:n}):t('restart_confirm'),ok:t('restart'),danger:true,onOk:async function(){
    await api('/service/restart',{method:'POST',timeout:60000});S.modal=null;toast(t('restarted_ok'));setTimeout(loadAll,1500)}})}
async function reloadTls(){var r=await api('/service/reload',{method:'POST'});toast(r.output||t('tls_reloaded'))}
async function startService(){await api('/service/start',{method:'POST'});toast(t('started_ok'));setTimeout(loadAll,2000)}
function renewCert(){
  confirmModal({title:t('renew_cert'),msg:t('renew_confirm'),ok:t('renew_cert'),onOk:async function(){
    var r=await api('/cert/renew',{method:'POST',timeout:240000});S.modal=null;toast(r.message,!r.ok);setTimeout(loadAll,1500)}})}
function chgAdmin(){S.modal={t:'chgadmin'};R()}
async function doChgAdmin(cur,p){
  if(!cur){toast(t('current_password')+': '+t('required'),true);return}
  if(!p||p.length<S.minPwLen){toast(tf('pw_too_short',{n:S.minPwLen}),true);return}
  await api('/change-password',{method:'POST',json:{current_password:cur,password:p}});
  S.modal=null;S.auth=false;stopRefreshTimers();toast(t('changed_relogin'));R()}
async function savePanel(patch,silent){
  var r=await api('/panel-settings',{method:'PUT',json:patch});S.panelSettings=Object.assign({},S.panelSettings,r.settings);
  if(!silent)toast(t('saved'));R();if('detailed_log' in patch||'apply_mode' in patch)refreshPending()}

// ── Polling ────────────────────────────────────────────────
var _timers={};
function startRefreshTimers(){
  stopRefreshTimers();
  _timers.dash=setInterval(function(){if(!S.auth||document.hidden||S.modal)return;if(S.tab==='dashboard')loadAll();else if(S.tab==='users')loadUsers();else refreshPending()},POLL_DASH_MS);
  _timers.mon=setInterval(function(){if(!S.auth||document.hidden||S.tab!=='monitor')return;loadMonitorAll()},POLL_MON_MS);
  _timers.pend=setInterval(function(){if(S.auth&&!document.hidden&&S.pending&&S.pending.pending&&S.pending.mode==='auto')refreshPending()},POLL_PENDING_MS);
  _timers.logs=setInterval(function(){if(S.auth&&!document.hidden&&S.tab==='logs'&&S.logAuto)loadLogs(true)},5000)}
function stopRefreshTimers(){for(var k in _timers)clearInterval(_timers[k]);_timers={}}
document.addEventListener('visibilitychange',function(){if(!document.hidden&&S.auth)_enterTab(S.tab)});
window.addEventListener('online',function(){S.online_=true;R();if(S.auth)_enterTab(S.tab)});
window.addEventListener('offline',function(){S.online_=false;R()});

// ── Idle logout (mirrors the server's sliding session) ─────
function _markActivity(){S.lastActivity=Date.now()}
['pointerdown','keydown','scroll'].forEach(function(ev){document.addEventListener(ev,_markActivity,{passive:true})});
setInterval(function(){var ttl=S.panelSettings&&S.panelSettings.session_ttl;if(S.auth&&ttl&&Date.now()-S.lastActivity>ttl*1000)doLogout()},60000);

// ── PWA ────────────────────────────────────────────────────
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();S.installEvt=e;R()});
window.addEventListener('appinstalled',function(){S.installEvt=null;R();toast(t('installed'))});
async function installApp(){var e=S.installEvt;if(!e)return;S.installEvt=null;e.prompt();try{await e.userChoice}catch(x){}R()}
if('serviceWorker' in navigator&&window.isSecureContext){
  window.addEventListener('load',function(){navigator.serviceWorker.register(BASE+'/sw.js',{scope:BASE+'/'}).catch(function(e){console.warn('SW registration failed',e)})})}
'''
