SETTINGS_JS = r'''
// Edits are kept here until saved, so a background refresh never wipes them.
var _vpnEdits={core:{},http2:{},quic:{},metrics:{},forward:null,socks5_address:null};
function _resetVpnEdits(){_vpnEdits={core:{},http2:{},quic:{},metrics:{},forward:null,socks5_address:null}}
var _rulesEdits=null,_tgEdits={},_subEdits={};
function _setVpn(sec,k,v){(_vpnEdits[sec||'core']=_vpnEdits[sec||'core']||{})[k]=v}

function numIn(id,val,min,max,onChange,suffix){
  return h('div',{className:'in-g'},h('input',{className:'in',type:'number',id:id,inputmode:'numeric',min:String(min),max:String(max),value:String(val),onChange:function(e){var v=parseInt(e.target.value,10);if(isNaN(v)||v<min||v>max){toast(tf('range_err',{a:min,b:max}),true);e.target.value=String(val);return}onChange(v)}}),
    suffix?h('span',{className:'muted',style:{alignSelf:'center',whiteSpace:'nowrap'}},suffix):null)}

function secNav(){
  var secs=[['sec-apply','apply_changes_t'],['sec-panel','panel_t'],['sec-logging','logging_t'],['sec-cluster','servers_t'],['sec-security','security_t'],['sec-alerts','alerts_t'],['sec-sub','subscription_t'],['sec-vpn','vpn_settings'],['sec-rules','rules_settings'],['sec-raw','raw_toml']];
  return h('nav',{className:'chips','aria-label':t('sections')},secs.map(function(s){
    return h('a',{href:'#'+s[0],className:'chip',onClick:function(e){e.preventDefault();var el=document.getElementById(s[0]);if(el)el.scrollIntoView({behavior:'smooth',block:'start'})}},t(s[1]))}))}

function renderApplyCard(){
  var ps=S.panelSettings||{},mode=ps.apply_mode||'auto';
  var hours=[];for(var i=0;i<24;i++)hours.push(i);
  return card(t('apply_changes_t'),[
    seg([{v:'auto',l:t('mode_auto')},{v:'manual',l:t('mode_manual')},{v:'night',l:t('mode_night')}],mode,function(v){savePanel({apply_mode:v}).catch(function(e){toast(e.message,true)})},t('apply_changes_t')),
    h('p',{className:'hint',style:{marginTop:'10px'}},t('mode_'+mode+'_d')),
    mode==='night'?h('div',{className:'fld',style:{marginTop:'12px',maxWidth:'240px'}},h('label',{for:'night-h'},t('night_hour')),
      h('select',{className:'in',id:'night-h',value:String(ps.night_hour==null?4:ps.night_hour),onChange:function(e){savePanel({night_hour:parseInt(e.target.value,10)}).catch(function(er){toast(er.message,true)})}},
        hours.map(function(x){return h('option',{value:String(x),selected:x===(ps.night_hour==null?4:ps.night_hour)},String(x).padStart(2,'0')+':00')}))):null],
    {id:'sec-apply',icon:'clock',desc:t('apply_changes_d')})}

function renderPanelCard(){
  var ps=S.panelSettings||{};
  var ttl=[[900,'15 '+t('min_short')],[3600,'1 '+t('h_short')],[14400,'4 '+t('h_short')],[43200,'12 '+t('h_short')],[86400,'24 '+t('h_short')],[259200,'3 '+t('d_short')],[604800,'7 '+t('d_short')]];
  var cur=ps.session_ttl||86400;
  return card(t('panel_t'),[
    h('div',{className:'fgrid'},
      fld(t('session_timeout'),h('select',{className:'in',id:'ps-ttl',value:String(cur),onChange:function(e){savePanel({session_ttl:parseInt(e.target.value,10)}).catch(function(er){toast(er.message,true)})}},
        ttl.map(function(o){return h('option',{value:String(o[0]),selected:o[0]===cur},o[1])})),t('session_timeout_d'),'ps-ttl'),
      fld(t('client_name'),h('input',{className:'in',id:'ps-cname',maxLength:'64',placeholder:(S.status&&S.status.domain)||'',value:ps.client_name||'',
        onChange:function(e){savePanel({client_name:e.target.value.trim()}).catch(function(er){toast(er.message,true)})}}),t('client_name_hint'),'ps-cname'),
      fld(t('max_history_days'),numIn('ps-hist',ps.max_history_days||30,1,365,function(v){savePanel({max_history_days:v}).catch(function(er){toast(er.message,true)})},t('days')),null,'ps-hist'),
      fld(t('max_log_size'),numIn('ps-log',ps.max_log_mb||50,5,500,function(v){savePanel({max_log_mb:v}).catch(function(er){toast(er.message,true)})},'MB'),null,'ps-log')),
    h('div',{className:'sec-h',style:{margin:'4px 0 6px'}},t('certificate')),
    sw(ps.auto_renew_enabled!==false,function(v){savePanel({auto_renew_enabled:v}).catch(function(er){toast(er.message,true)})},t('cert_auto_renew'),tf('cert_auto_renew_d',{n:ps.auto_renew_days||10})),
    h('div',{className:'row-w',style:{marginTop:'6px'}},btn(t('renew_cert'),{sm:true,icon:'cert',onClick:renewCert}),
      h('span',{className:'hint'},t('renew_seamless')))],
    {id:'sec-panel',icon:'settings'})}

function renderLoggingCard(){
  var ps=S.panelSettings||{};
  return card(t('logging_t'),[
    sw(!!ps.detailed_log,function(v){
      var doIt=function(){return savePanel({detailed_log:v})};
      if(v)confirmModal({title:t('detailed_log'),msg:t('detailed_log_confirm'),ok:t('btn_enable'),onOk:async function(){await doIt();S.modal=null;R()}});
      else doIt().catch(function(er){toast(er.message,true)})},t('detailed_log'),t('detailed_log_d')),
    h('div',{className:'fgrid',style:{marginTop:'10px'}},
      fld(t('conn_retention'),numIn('ps-cret',ps.conn_retention_days||7,1,365,function(v){savePanel({conn_retention_days:v}).catch(function(er){toast(er.message,true)})},t('days')),t('conn_retention_d'),'ps-cret')),
    h('div',{className:'row-w'},btn(t('cleanup_now'),{sm:true,icon:'trash',onClick:act(async function(){var d=await api('/cleanup-logs',{method:'POST'});toast(d.cleaned&&d.cleaned.length?d.cleaned.join('; '):t('nothing_to_clean'))})}),
      S.geo?h('span',{className:'hint'},S.geo.files&&S.geo.files.city?tf('geo_db_ok',{d:ts2dt(S.geo.files.city.updated)}):t('geo_db_missing')):null)],
    {id:'sec-logging',icon:'logs',desc:t('logging_d')})}

function renderSecurityCard(){
  var s=S.loginSecurity||{},fails=s.recent_failures||[],banned=s.locked_out||[],ss=S.sessions||{sessions:[],devices:[]};
  var b=s.budget||{};
  return card(t('security_t'),[
    h('div',{className:'row',style:{alignItems:'flex-start',gap:'12px',padding:'4px 0 12px'}},
      ic('shield','i-lg'),
      h('div',{className:'grow'},h('div',{className:'sw-l'},t('totp_t'),' ',S.totpOn?h('span',{className:'pill gn'},t('enabled')):h('span',{className:'pill or'},t('disabled'))),
        h('div',{className:'sw-d'},S.totpOn?t('totp_on_d'):t('totp_off_d'))),
      S.totpOn?btn(t('btn_disable'),{sm:true,onClick:function(){S.modal={t:'totpoff',d:{}};R()}}):btn(t('btn_enable'),{sm:true,kind:'p',onClick:act(startTotp)})),
    h('div',{className:'sec-h',style:{margin:'10px 0 6px'}},t('sessions_t')),
    rtable('sess',[
      {l:t('device'),full:true,r:function(x){return h('span',{className:'row'},ic(/Mobile|Android|iPhone/i.test(x.ua)?'phone':'monitor','i-sm'),h('span',{className:'ellipsis'},uaShort(x.ua)),x.current?h('span',{className:'pill ac'},t('this_device')):null)}},
      {l:t('last_active'),r:function(x){return ago(x.last)}},
      {l:t('signed_in'),r:function(x){return ts2dt(x.created)}},
      {l:'',cls:'r',r:function(x){return x.current?null:btn(t('sign_out'),{sm:true,kind:'g',onClick:act(async function(){await api('/sessions/revoke',{method:'POST',json:{session:x.id}});S.sessions=await api('/sessions');R()})})}}],ss.sessions||[],5),
    h('div',{className:'row-w',style:{marginTop:'10px'}},btn(t('sign_out_others'),{sm:true,icon:'logout',onClick:function(){confirmModal({title:t('sign_out_others'),msg:t('sign_out_others_d'),ok:t('sign_out_others'),danger:true,onOk:async function(){var r=await api('/sessions/revoke',{method:'POST',json:{others:true}});S.modal=null;toast(tf('signed_out_n',{n:r.removed}));S.sessions=await api('/sessions');R()}})}})),
    h('div',{className:'sec-h',style:{margin:'18px 0 6px'}},t('trusted_devices')),
    h('p',{className:'hint',style:{marginBottom:'8px'}},t('trusted_devices_d')),
    (ss.devices||[]).length?rtable('devs',[
      {l:t('device'),full:true,r:function(x){return h('span',{className:'row'},ic(/Mobile|Android|iPhone/i.test(x.ua)?'phone':'monitor','i-sm'),h('span',{className:'ellipsis'},uaShort(x.ua)),x.current?h('span',{className:'pill ac'},t('this_device')):null)}},
      {l:t('last_active'),r:function(x){return ago(x.last)}},
      {l:'',cls:'r',r:function(x){return btn(t('forget'),{sm:true,kind:'g',onClick:act(async function(){await api('/sessions/revoke',{method:'POST',json:{device:x.id}});S.sessions=await api('/sessions');R()})})}}],ss.devices,5):h('p',{className:'hint'},'—'),
    h('div',{className:'sec-h',style:{margin:'18px 0 6px'}},t('login_attempts')),
    h('p',{className:'hint',style:{marginBottom:'8px'}},s.behind_proxy?tf('login_budget_d',{n:b.budget||10,s:b.period||60}):t('login_security_hint')),
    banned.length?h('div',{className:'row-w',style:{marginBottom:'8px'}},banned.map(function(x){return h('span',{className:'pill rd'},x.ip+' · '+t('until')+' '+new Date(x.until*1000).toLocaleTimeString())})):null,
    fails.length?rtable('fails',[
      {l:t('time'),r:function(f){return h('span',{className:'mono nowrap'},ts2dt(f.ts))}},
      {l:t('ip'),r:function(f){return h('span',{className:'mono'},f.ip||t('via_proxy'))}},
      {l:t('user_agent'),full:true,r:function(f){return h('span',{className:'dim'},uaShort(f.ua))}}],fails,5):h('p',{className:'hint gn'},t('no_failed_logins'))],
    {id:'sec-security',icon:'shield'})}
function uaShort(ua){
  if(!ua)return '—';
  var b=/Edg\//.test(ua)?'Edge':/OPR\//.test(ua)?'Opera':/Firefox\//.test(ua)?'Firefox':/Chrome\//.test(ua)?'Chrome':/Safari\//.test(ua)?'Safari':'';
  var o=/iPhone|iPad/.test(ua)?'iOS':/Android/.test(ua)?'Android':/Mac OS X/.test(ua)?'macOS':/Windows/.test(ua)?'Windows':/Linux/.test(ua)?'Linux':'';
  return (b||o)?[b,o].filter(Boolean).join(' · '):ua.slice(0,60)}
async function startTotp(){var r=await api('/totp/setup',{method:'POST'});S.modal={t:'totp',secret:r.secret,uri:r.uri,qr:true,d:{}};R()}

function _tg(k,def){return _tgEdits[k]!==undefined?_tgEdits[k]:((S.telegram&&S.telegram[k])!==undefined?S.telegram[k]:def)}
function renderAlertsCard(){
  var tg=S.telegram;if(!tg)return null;
  var on=!!_tg('enabled',false);
  function tsw(k,label,def){return sw(!!_tg(k,def),function(v){_tgEdits[k]=v;R()},label)}
  return card(t('alerts_t'),[
    tsw('enabled',t('telegram_enabled'),false),
    h('div',{className:'fgrid',style:{marginTop:'8px'}},
      fld(t('telegram_token')+(tg.bot_token_set?' · '+t('telegram_token_set'):''),h('input',{className:'in mono',id:'tg-token',type:'password',autocomplete:'off',placeholder:tg.bot_token_set?t('telegram_token_keep'):'123456:ABC-DEF…'}),null,'tg-token'),
      fld(t('telegram_chat'),h('input',{className:'in mono',id:'tg-chat',value:String(_tg('chat_id','')),placeholder:'-1001234567890',onInput:function(e){_tgEdits.chat_id=e.target.value}}),null,'tg-chat')),
    h('p',{className:'hint',style:{marginTop:'-4px',marginBottom:'8px'}},t('telegram_hint')),
    on?h('div',null,
      h('div',{className:'sec-h',style:{margin:'10px 0 2px'}},t('telegram_events')),
      tsw('alert_service_down',t('tg_alert_service_down'),true),
      tsw('alert_cert_expiring',t('tg_alert_cert_expiring'),true),
      tsw('alert_disk_full',t('tg_alert_disk_full'),true),
      tsw('alert_login_lockout',t('alert_login_lockout'),true),
      tsw('alert_peer_down',t('tg_alert_peer_down'),true)):null,
    null],
    {id:'sec-alerts',icon:'bell',acts:[
      btn(t('telegram_test'),{sm:true,onClick:act(async function(){await api('/telegram/test',{method:'POST'});toast(t('telegram_test_sent'))})}),
      btn(t('save'),{sm:true,kind:'p',onClick:act(async function(){
        var body=Object.assign({},_tgEdits);var tok=document.getElementById('tg-token');
        if(tok&&tok.value.trim())body.bot_token=tok.value.trim();
        var r=await api('/telegram',{method:'PUT',json:body});
        S.telegram=Object.assign({},S.telegram,r.telegram);if(body.bot_token)S.telegram.bot_token_set=body.bot_token!=='-';
        _tgEdits={};if(tok)tok.value='';toast(t('saved'));R()})})]})}

function renderSubCard(){
  var s=S.subscription;if(!s)return null;
  if(!s.supported)return card(t('subscription_t'),h('p',{className:'hint'},tf('sub_unsupported',{v:s.endpoint_version||'?'})),{id:'sec-sub',icon:'link'});
  var en=_subEdits.enabled!==undefined?_subEdits.enabled:s.enabled;
  var path=_subEdits.path!==undefined?_subEdits.path:s.path, name=_subEdits.name!==undefined?_subEdits.name:s.name;
  return card(t('subscription_t'),[
    sw(en,function(v){_subEdits.enabled=v;R()},t('sub_enable'),t('sub_enable_d')),
    h('div',{className:'fgrid',style:{marginTop:'8px'}},
      fld(t('sub_path'),h('input',{className:'in mono',id:'sub-path',value:path,onInput:function(e){_subEdits.path=e.target.value}}),t('sub_path_d'),'sub-path'),
      fld(t('sub_name'),h('input',{className:'in',id:'sub-name',maxLength:'64',value:name,placeholder:(S.status&&S.status.domain)||'',onInput:function(e){_subEdits.name=e.target.value}}),null,'sub-name')),
    s.enabled?h('div',{className:'row',style:{marginBottom:'6px'}},h('span',{className:'tag ellipsis grow'},s.url),btn(t('copy'),{sm:true,icon:'copy',icOnly:true,onClick:function(){copyText(s.url)}})):null,
    h('p',{className:'hint'},t('sub_clients_note'))],
    {id:'sec-sub',icon:'link',desc:t('subscription_d'),acts:[btn(t('save'),{sm:true,kind:'p',onClick:act(async function(){
      await api('/subscription',{method:'PUT',json:{enabled:en,path:path,name:name}});_subEdits={};S.subscription=await api('/subscription');toast(t('sub_saved'));R()})})]})}


var _clEdits={};
function renderClusterCard(){
  var c=S.cluster;if(!c)return null;
  var peers=_clEdits.peers!==undefined?_clEdits.peers:(c.peers||[]).join(' ');
  var health=c.health||{},ps=c.peer_sync||{};
  function savePeers(){return api('/cluster',{method:'PUT',json:{peers:peers}}).then(function(){_clEdits={};return reloadCluster()}).then(function(){toast(t('saved'))})}
  var rows=(c.peers||[]).map(function(p){var host=p.split('/')[0];return {p:p,h:health[host]||{},s:ps[p]||{}}});
  return card(t('servers_t'),[
    fld(t('peers_t'),h('div',{className:'in-g'},h('input',{className:'in mono',id:'cl-peers',placeholder:'s2.example.com',value:peers,onInput:function(e){_clEdits.peers=e.target.value}}),
      btn(t('save'),{kind:'p',onClick:act(savePeers)})),t('peers_hint'),'cl-peers'),
    rows.length?h('div',{style:{marginBottom:'10px'}},rows.map(function(r){
      var up=r.h.ok,syncOk=r.s.ok;
      return h('div',{className:'peer'},h('span',{className:'dot '+(r.h.checked?(up?'on':'off'):'')}),
        h('div',{className:'grow',style:{minWidth:0}},h('div',{className:'mono ellipsis'},r.p),
          h('div',{className:'hint'},r.h.checked?(up?tf('peer_up',{ms:r.h.ms}):tf('peer_down',{e:r.h.error||''})):t('peer_not_checked'),
            c.sync_enabled?(' · '+(r.s.checked?(syncOk?tf('peer_synced',{t:ago(r.s.last_ok),n:r.s.accounts}):tf('peer_sync_err',{e:r.s.error})):t('peer_not_synced'))):'')))})):null,
    h('div',{className:'sec-h',style:{margin:'14px 0 2px'}},t('sync_t')),
    c.paused?banner('e','alert',[h('b',null,t('sync_paused')),' ',t(c.paused.indexOf('remote')===0?'sync_paused_remote':c.paused==='rollback'?'sync_paused_rollback':'sync_paused_local')],[btn(t('sync_resume'),{sm:true,onClick:function(){confirmModal({title:t('sync_resume'),msg:t('sync_resume_d'),ok:t('sync_resume'),danger:true,onOk:async function(){await api('/cluster/resume',{method:'POST'});S.modal=null;await reloadCluster();toast(t('saved'))}})}})]):null,
    sw(c.sync_enabled,function(v){
      if(v&&!c.key_set){toast(t('sync_need_key'),true);return}
      var go_=function(){return api('/cluster',{method:'PUT',json:{sync_enabled:v}}).then(reloadCluster)};
      if(v)confirmModal({title:t('sync_enable'),msg:t('sync_enable_confirm'),ok:t('btn_enable'),onOk:async function(){await go_();S.modal=null;R()}});
      else go_().catch(function(e){toast(e.message,true)})},t('sync_enable'),t('sync_enable_d')),
    h('div',{className:'fld',style:{marginTop:'10px'}},h('label',{for:'cl-key'},t('cluster_key')),
      h('div',{className:'in-g'},h('input',{className:'in mono',id:'cl-key',type:'password',autocomplete:'off',spellcheck:'false',placeholder:c.key_set?t('cluster_key_set'):t('cluster_key_paste'),onInput:function(e){_clEdits.key=e.target.value}}),
        btn(t('save'),{onClick:act(async function(){if(!_clEdits.key){toast(t('cluster_key')+': '+t('required'),true);return}await api('/cluster',{method:'PUT',json:{key:_clEdits.key}});_clEdits.key=undefined;document.getElementById('cl-key').value='';await reloadCluster();toast(t('saved'))})})),
      h('div',{className:'hint'},t('cluster_key_d'))),
    h('div',{className:'row-w'},
      btn(c.key_set?t('cluster_key_copy'):t('cluster_key_new'),{sm:true,icon:c.key_set?'copy':'key',onClick:act(async function(){
        var k=c.key_set?(await api('/cluster/key')).key:(await api('/cluster/key',{method:'POST'})).key;copyText(k,t('cluster_key_copied'));await reloadCluster()})}),
      c.key_set?btn(t('cluster_key_rotate'),{sm:true,kind:'g',onClick:function(){confirmModal({title:t('cluster_key_rotate'),msg:t('cluster_key_rotate_d'),ok:t('cluster_key_rotate'),danger:true,onOk:async function(){var k=(await api('/cluster/key',{method:'POST'})).key;S.modal=null;copyText(k,t('cluster_key_copied'));await reloadCluster()}})}}):null,
      c.sync_enabled?btn(t('sync_now'),{sm:true,icon:'refresh',onClick:act(async function(){S.cluster=Object.assign(S.cluster,await api('/cluster/sync',{method:'POST'}));R();toast(t('sync_done'))})}):null),
    h('p',{className:'hint',style:{marginTop:'10px'}},tf('sync_stats',{n:c.accounts||0,me:c.me}))],
    {id:'sec-cluster',icon:'server',desc:t('servers_d')})}
async function reloadCluster(){S.cluster=await api('/cluster');R()}

function renderVpnCard(){
  var ss=S.structuredSettings;if(!ss)return null;
  var d=ss.vpn||{};
  var vpn=Object.assign({},d.core,_vpnEdits.core),h2=Object.assign({},d.http2,_vpnEdits.http2),q=Object.assign({},d.quic,_vpnEdits.quic),met=Object.assign({},d.metrics,_vpnEdits.metrics);
  var fwd=_vpnEdits.forward||d.forward||'direct',socks=_vpnEdits.socks5_address!=null?_vpnEdits.socks5_address:(d.socks5_address||'');
  function n(sec,obj,k,label,min,max,suf){return fld(label,numIn('v-'+sec+'-'+k,obj[k]!=null?obj[k]:0,min,max,function(v){_setVpn(sec,k,v)},suf),null,'v-'+sec+'-'+k)}
  function b(sec,obj,k,label,desc){return sw(!!obj[k],function(v){_setVpn(sec,k,v);R()},label,desc)}
  var sec=t('seconds');
  return card(t('vpn_settings'),[
    h('div',{className:'fgrid'},
      fld(t('listen_addr'),h('input',{className:'in mono',id:'v-listen',value:vpn.listen_address||'',onInput:function(e){_setVpn('core','listen_address',e.target.value)}}),null,'v-listen'),
      fld(t('auth_code'),h('select',{className:'in',id:'v-auth',value:String(vpn.auth_failure_status_code||407),onChange:function(e){_setVpn('core','auth_failure_status_code',parseInt(e.target.value,10));R()}},
        [407,405,404,403].map(function(c){return h('option',{value:String(c),selected:c===(vpn.auth_failure_status_code||407)},String(c))})),t('auth_code_d'),'v-auth')),
    b('core',vpn,'ipv6_available',t('ipv6'),t('tip_ipv6_available')),
    b('core',vpn,'allow_private_network_connections',t('allow_private'),t('tip_allow_private')),
    b('core',vpn,'speedtest_enable',t('speedtest'),t('tip_speedtest')),
    b('core',vpn,'ping_enable',t('ping'),t('tip_ping')),
    b('metrics',met,'per_client_metrics',t('per_client_metrics'),t('tip_per_client_metrics')),
    h('div',{className:'sec-h',style:{margin:'16px 0 8px'}},t('timeouts')),
    h('div',{className:'fgrid'},
      n('core',vpn,'tls_handshake_timeout_secs',t('timeout_tls'),1,120,sec),
      n('core',vpn,'client_listener_timeout_secs',t('timeout_listener'),10,86400,sec),
      n('core',vpn,'connection_establishment_timeout_secs',t('timeout_connect'),1,300,sec),
      n('core',vpn,'tcp_connections_timeout_secs',t('timeout_tcp'),60,2592000,sec),
      n('core',vpn,'udp_connections_timeout_secs',t('timeout_udp'),10,86400,sec)),
    h('div',{className:'sec-h',style:{margin:'8px 0 8px'}},t('routing')),
    h('div',{className:'row-w'},seg([{v:'direct',l:t('direct')},{v:'socks5',l:'SOCKS5'}],fwd,function(v){_vpnEdits.forward=v;if(v==='socks5'&&!socks)_vpnEdits.socks5_address='127.0.0.1:1080';R()}),
      fwd==='socks5'?h('input',{className:'in mono',id:'v-socks',style:{maxWidth:'240px'},value:socks,onInput:function(e){_vpnEdits.socks5_address=e.target.value}}):null),
    h('details',{className:'card',style:{marginTop:'14px',boxShadow:'none',background:'var(--sf2)'}},
      h('summary',null,ic('chev','i-sm'),t('protocol_settings')),
      h('div',{className:'sec-h',style:{margin:'0 0 8px'}},'HTTP/2'),
      h('div',{className:'fgrid'},
        n('http2',h2,'max_concurrent_streams',t('max_streams'),1,100000),
        n('http2',h2,'initial_connection_window_size',t('conn_window'),65535,2147483647),
        n('http2',h2,'initial_stream_window_size',t('stream_window'),65535,2147483647),
        n('http2',h2,'max_frame_size',t('frame_size'),16384,16777215),
        n('http2',h2,'header_table_size',t('header_table'),0,1048576)),
      h('div',{className:'sec-h',style:{margin:'8px 0 8px'}},'QUIC / HTTP/3'),
      h('div',{className:'fgrid'},
        n('quic',q,'initial_max_streams_bidi',t('max_streams')+' (bidi)',1,100000),
        n('quic',q,'initial_max_streams_uni',t('max_streams')+' (uni)',1,100000),
        n('quic',q,'recv_udp_payload_size',t('recv_payload'),1200,65535),
        n('quic',q,'send_udp_payload_size',t('send_payload'),1200,65535),
        n('quic',q,'initial_max_data',t('conn_window'),1048576,1073741824)),
      h('div',{className:'sec-h',style:{margin:'8px 0 8px'}},t('metrics_settings')),
      h('div',{className:'fgrid'},
        fld(t('metrics_addr'),h('input',{className:'in mono',id:'v-maddr',value:met.address||'',onInput:function(e){_setVpn('metrics','address',e.target.value)}}),t('tip_metrics_addr'),'v-maddr'),
        n('metrics',met,'request_timeout_secs',t('metrics_timeout'),1,60,sec)))],
    {id:'sec-vpn',icon:'server',desc:t('vpn_settings_d'),acts:[btn(t('save'),{sm:true,kind:'p',onClick:act(async function(){
      await api('/settings/vpn',{method:'PUT',json:{core:vpn,http2:h2,quic:q,metrics:met,forward:fwd,socks5_address:socks}});
      _resetVpnEdits();toast(t('settings_saved'));await loadSettings();refreshPending()})})]})}

function renderRulesCard(){
  var ss=S.structuredSettings;if(!ss)return null;
  var rules=_rulesEdits||(ss.rules||[]).slice();
  function edit(i,k,v){if(!_rulesEdits)_rulesEdits=rules.map(function(r){return Object.assign({},r)});_rulesEdits[i][k]=v}
  return card(t('rules_settings'),[
    rules.length?h('div',null,
      h('div',{className:'ruleg hd'},h('span',null,'CIDR'),h('span',null,t('client_random')),h('span',null,t('auth_key')),h('span',null,t('action')),h('span')),
      rules.map(function(r,i){return h('div',{className:'ruleg'},
        h('input',{className:'in mono',id:'rule-c-'+i,placeholder:'10.0.0.0/8','aria-label':'CIDR',value:r.cidr||'',onInput:function(e){edit(i,'cidr',e.target.value)}}),
        h('input',{className:'in mono',id:'rule-p-'+i,placeholder:'hex[/mask]','aria-label':t('client_random'),value:r.client_random_prefix||'',onInput:function(e){edit(i,'client_random_prefix',e.target.value)}}),
        h('input',{className:'in mono',id:'rule-k-'+i,placeholder:'hex key','aria-label':t('auth_key'),value:r.client_random_auth_key||'',onInput:function(e){edit(i,'client_random_auth_key',e.target.value)}}),
        h('select',{className:'in',id:'rule-a-'+i,'aria-label':t('action'),value:r.action||'deny',onChange:function(e){edit(i,'action',e.target.value);R()}},
          h('option',{value:'allow',selected:r.action==='allow'},t('allow')),h('option',{value:'deny',selected:r.action!=='allow'},t('deny'))),
        btn(t('delete'),{sm:true,kind:'g',icon:'trash',icOnly:true,onClick:function(){if(!_rulesEdits)_rulesEdits=rules.slice();_rulesEdits.splice(i,1);R()}}))})):
      empty('shield',t('no_rules')),
    h('p',{className:'hint',style:{marginTop:'10px'}},t('rules_d'))],
    {id:'sec-rules',icon:'shield',acts:[
      btn(t('add_rule'),{sm:true,icon:'plus',onClick:function(){if(!_rulesEdits)_rulesEdits=rules.slice();_rulesEdits.push({cidr:'',client_random_prefix:'',client_random_auth_key:'',action:'deny'});R()}}),
      btn(t('save'),{sm:true,kind:'p',onClick:act(async function(){await api('/settings/rules',{method:'PUT',json:{rules:_rulesEdits||rules}});_rulesEdits=null;toast(t('settings_saved'));await loadSettings();refreshPending()})})]})}

function renderHostsCard(){
  var hs=S.structuredSettings&&S.structuredSettings.hosts;if(!hs)return null;
  var all=[];['main_hosts','reverse_proxy_hosts','ping_hosts','speedtest_hosts','subscription_hosts'].forEach(function(k){(hs[k]||[]).forEach(function(x){all.push(Object.assign({type:k.replace('_hosts','')},x))})});
  return card(t('tls_hosts'),rtable('hosts',[
    {l:t('host_type'),r:function(x){return h('span',{className:'pill'},x.type)}},
    {l:t('hostname'),r:function(x){return h('span',{className:'mono'},x.hostname)}},
    {l:t('cert_path'),full:true,r:function(x){return h('span',{className:'mono dim'},x.cert_chain_path)}}],all),{icon:'cert',desc:t('tls_hosts_d')})}

function renderRawCard(){
  var s=S.settings||{};
  return h('details',{className:'card',id:'sec-raw'},
    h('summary',null,ic('chev','i-sm'),t('raw_toml')),
    banner('w','alert',t('raw_warn')),
    fld('vpn.toml',h('textarea',{className:'in mono',id:'raw-vpn',spellcheck:'false',style:{minHeight:'260px'}},s.vpn_toml||''),null,'raw-vpn'),
    btn(t('save')+' vpn.toml',{sm:true,onClick:act(async function(){await api('/settings/vpn_toml',{method:'PUT',json:{content:document.getElementById('raw-vpn').value}});toast(t('saved'));await loadSettings();refreshPending()})}),
    h('div',{style:{height:'16px'}}),
    fld('rules.toml',h('textarea',{className:'in mono',id:'raw-rules',spellcheck:'false',style:{minHeight:'140px'}},s.rules_toml||''),null,'raw-rules'),
    btn(t('save')+' rules.toml',{sm:true,onClick:act(async function(){await api('/settings/rules_toml',{method:'PUT',json:{content:document.getElementById('raw-rules').value}});toast(t('saved'));await loadSettings();refreshPending()})}),
    h('div',{style:{height:'16px'}}),
    fld('hosts.toml · '+t('read_only'),h('pre',{className:'code'},s.hosts_toml||'')))}

function renderSettings(){
  if(!S.settingsLoaded)return h('div',null,pageHead(t('nav_settings')),skel(150,4));
  return h('div',{style:{maxWidth:'980px'}},
    pageHead(t('nav_settings')),
    secNav(),
    renderApplyCard(),
    renderPanelCard(),
    renderLoggingCard(),
    renderSecurityCard(),
    renderClusterCard(),
    renderAlertsCard(),
    renderSubCard(),
    renderVpnCard(),
    renderRulesCard(),
    renderHostsCard(),
    renderRawCard())}
'''
