INIT_JS = r'''
// ── Logs ───────────────────────────────────────────────────
var _logQTimer=null;
function renderLogs(){
  var lv=[{v:'',l:t('lvl_all')},{v:'ERROR',l:t('lvl_error')},{v:'WARN',l:t('lvl_warn')},{v:'INFO',l:t('lvl_info')},{v:'DEBUG',l:t('lvl_debug')}];
  var rows=S.logs||[];
  return h('div',null,
    pageHead(t('nav_logs'),null,[
      seg([{v:'endpoint',l:'TrustTunnel'},{v:'panel',l:t('panel_word')}],S.logSrc,function(v){S.logSrc=v;loadLogs()},t('log_source')),
      btn(t('refresh'),{icon:'refresh',icOnly:true,onClick:act(function(){return loadLogs()})}),
      btn(t('copy'),{icon:'copy',icOnly:true,onClick:function(){copyText(rows.map(function(x){return x.t}).join('\n'))}})]),
    h('div',{className:'row-w',style:{marginBottom:'10px'}},
      seg(lv,S.logLevel,function(v){S.logLevel=v;loadLogs()},t('log_level'),'seg-fill'),
      h('div',{className:'in-w grow',style:{minWidth:'180px'}},ic('search'),h('input',{className:'in',type:'search',id:'log-q',placeholder:t('log_search'),'aria-label':t('log_search'),value:S.logQ,
        onInput:function(e){S.logQ=e.target.value;clearTimeout(_logQTimer);_logQTimer=setTimeout(function(){loadLogs(true)},350)}})),
      h('select',{className:'in',style:{width:'auto'},'aria-label':t('log_lines'),value:String(S.logLines),onChange:function(e){S.logLines=parseInt(e.target.value,10);loadLogs()}},
        [200,500,1000,2000].map(function(n){return h('option',{value:String(n),selected:n===S.logLines},tf('n_lines',{n:n}))})),
      h('div',{style:{minWidth:'170px'}},sw(S.logAuto,function(v){S.logAuto=v;R();if(v)loadLogs(true)},t('auto_refresh')))),
    S.logsLoading&&!S.logs?skel(400):
    h('div',{className:'logs',id:'logview',role:'log','aria-live':'off'},
      rows.length?rows.map(function(x){
        var m=x.t.match(/^(\S+)\s+\S+\s+[^:]+:\s?([\s\S]*)$/);var ts=m?m[1].replace('T',' ').slice(5,19):'',txt=m?m[2]:x.t;
        txt=txt.replace(/^\d{2}:\d{2}:\d{2}\.\d+\s+\[ThreadId\(\d+\)\]\s+/,'').replace(/^\[(TRACE|DEBUG|INFO|WARN|WARNING|ERROR)\]\s*/,'');
        return h('div',{className:'ll'+(x.l==='ERROR'?' e':'')},h('span',{className:'lt'},ts),h('span',{className:'lv lv-'+(x.l||'INFO')},x.l||'·'),h('span',{className:'tx'},txt))}):
      h('div',{className:'empty'},S.logsErr||t(S.logQ||S.logLevel?'no_log_matches':'empty_log'))),
    S.logSrc==='endpoint'&&S.panelSettings&&!S.panelSettings.detailed_log?h('p',{className:'hint',style:{marginTop:'8px'}},t('logs_info_level')):null)}

// ── Modals ─────────────────────────────────────────────────
// Field values live in S.modal.d so a background re-render cannot wipe them.
function mIn(key,attrs){
  var m=S.modal;m.d=m.d||{};var a=Object.assign({},attrs);
  a.value=m.d[key]!=null?m.d[key]:'';a.onInput=function(e){m.d[key]=e.target.value};
  return h(attrs.tag||'input',a)}
function dv(key){return (S.modal&&S.modal.d&&S.modal.d[key])||''}
function closeModal(){var f=S.modal&&S.modal.ret;S.modal=null;R();if(f&&f.isConnected)f.focus()}
function confirmModal(o){S.modal={t:'confirm',o:o,ret:document.activeElement};R()}
function mHead(title,sub){return h('div',{className:'md-h'},h('div',{className:'grow'},h('h2',{id:'md-title'},title),sub?h('div',{className:'sub'},sub):null),btn(t('close'),{icon:'x',icOnly:true,kind:'g',cls:'x',onClick:closeModal}))}
function mFoot(){return h('div',{className:'md-f'},Array.prototype.slice.call(arguments))}
function pwField(key,id,label,auto){
  return fld(label,h('div',{className:'in-g'},mIn(key,{className:'in mono',id:id,autocomplete:auto||'off',spellcheck:'false'}),
    btn(t('generate'),{icon:'wand',icOnly:true,onClick:function(){S.modal.d[key]=genPassword(16);R()}}),
    btn(t('copy'),{icon:'copy',icOnly:true,onClick:function(){if(dv(key))copyText(dv(key))}})),null,id)}

function renderModal(){
  var m=S.modal,c;
  if(m.t==='add'){
    c=[mHead(t('add_vpn_user')),
      h('form',{onSubmit:function(e){e.preventDefault();busy(document.getElementById('md-ok'),function(){return addUser(dv('username'),dv('password'),dv('note').trim()).catch(function(er){toast(er.message,true)})})}},
        fld(t('username'),mIn('username',{className:'in',id:'md-user',autocomplete:'off',autocapitalize:'off',spellcheck:'false',placeholder:t('username_placeholder'),required:'',pattern:'[A-Za-z0-9_\\-]{1,64}'}),t('username_rules'),'md-user'),
        pwField('password','md-pass',t('password')),
        fld(t('note'),mIn('note',{className:'in',id:'md-note',maxLength:'200',placeholder:t('note_placeholder')}),null,'md-note'),
        mFoot(btn(t('cancel'),{onClick:closeModal}),h('button',{type:'submit',className:'btn btn-p',id:'md-ok'},ic('plus'),t('create'))))];
    _focusOnce('md-user');
  }else if(m.t==='created'){
    c=[mHead(tf('user_created_n',{u:m.u}),t('user_created_sub')),
      h('dl',{className:'kv',style:{marginBottom:'14px'}},h('dt',null,t('username')),h('dd',null,m.u),h('dt',null,t('password')),h('dd',null,m.p)),
      mFoot(btn(t('copy_password'),{icon:'copy',onClick:function(){copyText(m.p,t('password_copied'))}}),
        btn(t('config_toml'),{icon:'file',onClick:act(function(){return showCfg(m.u,'toml')})}),
        btn(t('btn_qr'),{icon:'qr',kind:'p',onClick:act(function(){return showCfg(m.u,'deeplink')})}))];
  }else if(m.t==='cfg'){
    var isQr=m.f==='deeplink';
    c=[mHead(tf('config_for_n',{u:m.u})),
      h('div',{style:{marginBottom:'14px'}},seg([{v:'deeplink',l:t('qr_link'),icon:'qr'},{v:'toml',l:'TOML',icon:'file'}],m.f,function(v){showCfg(m.u,v).catch(function(er){toast(er.message,true)})})),
      isQr?h('div',{className:'qr-box'},h('div',{className:'qr',id:'qr-t','aria-label':t('qr_code'),role:'img'}),h('p',{className:'hint',style:{textAlign:'center',maxWidth:'360px'}},t('qr_hint'))):
        h('pre',{className:'code'},m.c),
      mFoot(isQr?null:btn(t('download'),{icon:'download',onClick:function(){download(m.u+'.toml',m.c,'application/toml')}}),
        btn(isQr?t('copy_link'):t('copy'),{icon:'copy',kind:'p',onClick:function(){copyText(m.c)}}))];
  }else if(m.t==='pw'){
    c=[mHead(tf('password_of',{u:m.u})),h('div',{className:'secret'},m.p),
      mFoot(btn(t('close'),{onClick:closeModal}),btn(t('copy'),{icon:'copy',kind:'p',onClick:function(){copyText(m.p,t('password_copied'))}}))];
  }else if(m.t==='chgpass'){
    c=[mHead(tf('change_password_n',{u:m.u}),t('change_password_sub')),
      pwField('np','md-np',t('new_password')),
      mFoot(btn(t('cancel'),{onClick:closeModal}),btn(t('change'),{kind:'p',id:'md-ok',onClick:act(async function(){
        if(!dv('np')){toast(t('password')+': '+t('required'),true);return}
        await api('/users/'+enc(m.u),{method:'PUT',json:{password:dv('np')}});S.modal={t:'pw',u:m.u,p:dv('np').trim()};toast(t('changed'));R();_afterChange()})}))];
  }else if(m.t==='note'){
    c=[mHead(tf('note_for_n',{u:m.u})),
      fld(null,mIn('note',{tag:'textarea',className:'in',id:'md-note',maxLength:'200',placeholder:t('note_placeholder'),style:{minHeight:'90px'}}),t('note_hint'),'md-note'),
      mFoot(btn(t('cancel'),{onClick:closeModal}),btn(t('save'),{kind:'p',onClick:act(function(){return saveNote(m.u,dv('note'))})}))];
    _focusOnce('md-note');
  }else if(m.t==='confirm'){
    var o=m.o;
    c=[mHead(o.title||t('confirm')),h('p',{className:'dim',style:{lineHeight:'1.55'}},o.msg||''),
      mFoot(btn(t('cancel'),{onClick:closeModal}),btn(o.ok||t('confirm'),{kind:o.danger?'d':'p',id:'md-ok',onClick:act(function(){return Promise.resolve(o.onOk())})}))];
    _focusOnce('md-ok');
  }else if(m.t==='chgadmin'){
    c=[mHead(t('change_admin_pw'),tf('pw_too_short',{n:S.minPwLen})),
      h('form',{onSubmit:function(e){e.preventDefault();busy(document.getElementById('md-ok'),function(){return doChgAdmin(dv('cur'),dv('np')).catch(function(er){toast(er.message,true)})})}},
        h('input',{type:'text',autocomplete:'username',value:'admin',className:'sr',tabindex:'-1','aria-hidden':'true',readOnly:''}),
        fld(t('current_password'),mIn('cur',{className:'in',id:'md-cur',type:'password',autocomplete:'current-password'}),null,'md-cur'),
        fld(t('new_admin_password'),mIn('np',{className:'in',id:'md-new',type:'password',autocomplete:'new-password',minLength:String(S.minPwLen)}),null,'md-new'),
        mFoot(btn(t('cancel'),{onClick:closeModal}),h('button',{type:'submit',className:'btn btn-p',id:'md-ok'},t('change'))))];
    _focusOnce('md-cur');
  }else if(m.t==='totp'){
    c=[mHead(t('totp_setup'),t('totp_setup_sub')),
      h('div',{className:'qr-box'},h('div',{className:'qr',id:'qr-t',role:'img','aria-label':t('qr_code')}),h('div',{className:'secret',style:{width:'100%'}},m.secret.replace(/(.{4})/g,'$1 ').trim())),
      h('p',{className:'hint',style:{margin:'12px 0'}},t('totp_setup_hint')),
      fld(t('totp_code'),mIn('code',{className:'in otp',id:'md-otp',inputmode:'numeric',autocomplete:'one-time-code',maxlength:'6',placeholder:'000000'}),null,'md-otp'),
      mFoot(btn(t('cancel'),{onClick:closeModal}),btn(t('btn_enable'),{kind:'p',onClick:act(async function(){
        await api('/totp/enable',{method:'POST',json:{code:dv('code')}});S.totpOn=true;S.modal=null;toast(t('totp_enabled'));R()})}))];
  }else if(m.t==='totpoff'){
    c=[mHead(t('totp_disable'),t('totp_disable_sub')),
      fld(t('password'),mIn('pw',{className:'in',id:'md-pw',type:'password',autocomplete:'current-password'}),null,'md-pw'),
      fld(t('totp_code'),mIn('code',{className:'in otp',id:'md-otp',inputmode:'numeric',autocomplete:'one-time-code',maxlength:'6',placeholder:'000000'}),null,'md-otp'),
      mFoot(btn(t('cancel'),{onClick:closeModal}),btn(t('btn_disable'),{kind:'d',onClick:act(async function(){
        await api('/totp/disable',{method:'POST',json:{password:dv('pw'),code:dv('code')}});S.totpOn=false;S.modal=null;toast(t('totp_disabled'));R()})}))];
    _focusOnce('md-pw');
  }
  return h('div',{className:'scrim',onClick:function(e){if(e.target===e.currentTarget)closeModal()}},
    h('div',{className:'md'+(m.t==='cfg'||m.t==='totp'?' md-wide':''),role:m.t==='confirm'?'alertdialog':'dialog','aria-modal':'true','aria-labelledby':'md-title',onKeydown:_trapFocus},c||[]))}

function paintQr(){
  var el=document.getElementById('qr-t'),m=S.modal;if(!el||!m)return;
  var text=m.t==='totp'?m.uri:m.c;
  if(el.__qr===text)return;
  el.replaceChildren();el.__qr=text;
  if(window.QRCode)new QRCode(el,{text:text,width:520,height:520,correctLevel:QRCode.CorrectLevel.M,colorDark:'#0b0f17',colorLight:'#ffffff'});
  else el.textContent=t('qr_not_loaded')}

function _focusOnce(id){if(!S.modal||S.modal._focused)return;S.modal._focused=true;if(!S.modal.ret)S.modal.ret=document.activeElement;setTimeout(function(){var el=document.getElementById(id);if(el)el.focus()},FOCUS_DELAY_MS)}
function _trapFocus(e){
  if(e.key!=='Tab')return;
  var f=Array.prototype.filter.call(e.currentTarget.querySelectorAll('button,input:not(.sr),select,textarea,a[href],[tabindex]:not([tabindex="-1"])'),function(x){return !x.disabled&&x.offsetParent!==null});
  if(!f.length)return;var first=f[0],last=f[f.length-1];
  if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
  else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}}
document.addEventListener('keydown',function(e){if(e.key!=='Escape')return;if(S.menu){closeMenu();return}if(S.modal)closeModal()});

// ── Start ──────────────────────────────────────────────────
applyTheme();
if(!location.hash)history.replaceState(null,'','#/'+S.tab);
checkAuth();
'''
