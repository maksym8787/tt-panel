DASHBOARD_JS = r'''
function meter(label,pct,text){
  pct=Math.max(0,Math.min(100,pct||0));
  var lvl=pct>=90?'bad':pct>=70?'warn':'';
  return h('div',{className:'meter'},h('div',{className:'meter-l'},label),
    h('div',{className:'bar '+lvl,role:'progressbar','aria-valuenow':String(Math.round(pct)),'aria-valuemin':'0','aria-valuemax':'100','aria-label':label},h('i',{style:{width:pct+'%'}})),
    h('div',{className:'meter-v'},text))}
function kpi(icon,label,value,sub,cls){
  return h('div',{className:'card kpi'+(cls?' '+cls:'')},h('div',{className:'kpi-l'},ic(icon),label),h('div',{className:'kpi-v'},value),sub!=null?h('div',{className:'kpi-s'},sub):null)}

function renderDash(){
  var s=S.status;
  if(!s)return h('div',null,pageHead(t('nav_dashboard')),h('div',{className:'g kpis'},skel(110,4)),skel(180),skel(160));
  var l=s.live||{},cert=s.certificate,sm=S.summary,up=s.service&&s.service.active;
  var on=S.online&&S.online.online_users?S.online.online_users.filter(function(u){return !u.unauth}).length:null;
  var days=cert?cert.days:null;
  var alerts=[];
  if(!up)alerts.push(banner('e','alert',[h('b',null,t('alert_service_down')),' ',t('alert_service_down_hint')],[btn(t('start'),{kind:'p',sm:true,icon:'power',onClick:act(startService)})]));
  if(days!=null&&days<7)alerts.push(banner('w','cert',tf('alert_cert_expiring',{days:days}),[btn(t('renew_cert'),{sm:true,onClick:renewCert})]));
  if(s.vps&&s.vps.disk_pct>=90)alerts.push(banner('e','server',tf('alert_disk_full_n',{p:s.vps.disk_pct})));

  var today=sm&&sm.today,week=sm&&sm.week;
  var acts=[btn(t('add_user'),{kind:'p',icon:'plus',onClick:openAddUser})];
  return h('div',null,
    pageHead(t('nav_dashboard'),s.domain,acts),
    alerts,
    h('div',{className:'g kpis'},
      kpi('power',t('service'),up?t('online'):t('offline'),up?tf('uptime_n',{t:fmtUptime(s.service.uptime_seconds)}):t('not_running'),up?'ok':'bad'),
      kpi('users',t('online_now'),on==null?String(l.sessions||0):String(on),
        on==null?t('sessions_l'):tf('online_sub',{s:num(l.sessions||0),u:num(s.users_count||0)})),
      kpi('download',t('traffic_today'),fmt(today?today.down:0),'↑ '+fmt(today?today.up:0)),
      kpi('cert',t('certificate'),days!=null?tf('days_n',{n:days}):'—',cert&&cert.iso?new Date(cert.iso).toLocaleDateString(S.lang==='ru'?'ru-RU':'en-US',{day:'numeric',month:'long',year:'numeric'}):t('no_cert'),
        days==null?'':days<7?'bad':days<20?'warn':'ok')),
    h('div',{className:'g g2'},
      card(t('resources'),s.vps?h('div',null,
        meter('CPU',s.vps.cpu_pct,s.vps.cpu_pct+'%'),
        meter('RAM',s.vps.ram_pct,s.vps.ram_used_mb+' / '+s.vps.ram_total_mb+' MB'),
        meter(t('disk'),s.vps.disk_pct,s.vps.disk_used_gb+' / '+s.vps.disk_total_gb+' GB')):null,{icon:'cpu'}),
      card(t('traffic'),h('div',{className:'g g2',style:{margin:0}},
        h('div',null,h('div',{className:'lbl muted'},t('today')),
          h('div',{className:'kpi-v',style:{fontSize:'19px',marginTop:'6px'}},h('span',{className:'gn'},'↓ '),fmt(today?today.down:0)),
          h('div',{className:'kpi-s'},'↑ '+fmt(today?today.up:0)+' · '+tf('peak_n',{n:today?today.peak_sessions:0}))),
        h('div',null,h('div',{className:'lbl muted'},t('this_week')),
          h('div',{className:'kpi-v',style:{fontSize:'19px',marginTop:'6px'}},h('span',{className:'gn'},'↓ '),fmt(week?week.down:0)),
          h('div',{className:'kpi-s'},'↑ '+fmt(week?week.up:0)+' · '+tf('peak_n',{n:week?week.peak_sessions:0})))),{icon:'activity'})),
    h('div',{className:'g g2'},
      card(t('server_info'),h('dl',{className:'kv'},
        h('dt',null,t('domain')),h('dd',null,s.domain||'—'),
        h('dt',null,'IP'),h('dd',null,s.ip||'—'),
        h('dt',null,'TrustTunnel'),h('dd',null,(S.version&&S.version.endpoint)||'—'),
        h('dt',null,t('panel_version')),h('dd',null,(S.version&&S.version.panel)||'—'),
        h('dt',null,t('service_uptime')),h('dd',null,fmtUptime(s.service&&s.service.uptime_seconds)),
        h('dt',null,t('server_uptime')),h('dd',null,fmtUptime(s.vps&&s.vps.uptime_seconds)),
        h('dt',null,t('mem_cpu')),h('dd',null,(l.memory_mb||0)+' MB · '+(l.tcp_sockets||0)+' TCP / '+(l.udp_sockets||0)+' UDP')),{icon:'server'}),
      card(t('controls'),h('div',{className:'col',style:{gap:'8px'}},
        h('div',{className:'row-w'},
          btn(t('restart_vpn'),{icon:'restart',onClick:confirmRestart}),
          btn(t('reload_tls'),{icon:'refresh',onClick:act(reloadTls),title:t('reload_tls_hint')}),
          btn(t('renew_cert'),{icon:'cert',onClick:renewCert})),
        h('p',{className:'hint'},t('controls_hint'))),{icon:'zap'})),
    card(t('restart_history'),S.restartHistory&&S.restartHistory.length?rtable('rh',[
      {l:t('restart_time'),r:function(x){return h('span',{className:'mono nowrap'},x.ts||'—')}},
      {l:t('restart_reason'),r:function(x){var k='reason_'+x.reason;return x.reason==='rollback'?h('span',{className:'pill rd'},t(k)):(t(k)!==k?t(k):x.reason)}},
      {l:t('detail'),full:true,r:function(x){return h('span',{className:'dim'},_pendingDetail(x.detail||''))}}],
      S.restartHistory,6):empty('clock',t('no_restart_history')),{icon:'clock'}))}
'''
