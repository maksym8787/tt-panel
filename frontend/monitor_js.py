MONITOR_JS = r'''
var charts={};
function _css(v){return getComputedStyle(document.documentElement).getPropertyValue(v).trim()}
function _alpha(hex,a){var c=hex.replace('#','');if(c.length===3)c=c.split('').map(function(x){return x+x}).join('');var n=parseInt(c,16);return 'rgba('+(n>>16&255)+','+(n>>8&255)+','+(n&255)+','+a+')'}
function _resetCharts(){for(var k in charts){try{charts[k].destroy()}catch(e){}}charts={}}
function baseOpts(o){
  o=o||{};
  var tick=_css('--tx3'),grid=_css('--chart-grid'),tx=_css('--tx'),tx2=_css('--tx2'),sf=_css('--sf'),bd=_css('--bd');
  var font=_css('--f')||'system-ui',mono=_css('--m')||'monospace';
  var opts={responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},
    plugins:{legend:{display:o.legend!==false,align:'end',labels:{color:tx2,font:{family:font,size:12},boxWidth:8,boxHeight:8,usePointStyle:true,padding:14}},
      tooltip:{backgroundColor:sf,borderColor:bd,borderWidth:1,titleColor:tx,bodyColor:tx2,titleFont:{family:font,size:12,weight:'600'},bodyFont:{family:mono,size:12},padding:10,cornerRadius:10,boxPadding:4,
        callbacks:o.tooltipLabel?{label:o.tooltipLabel}:{}}},
    scales:{x:{ticks:{color:tick,font:{family:mono,size:11},maxTicksLimit:o.xTicks||7,maxRotation:0,autoSkip:true,autoSkipPadding:14,
      // multi-day ranges: the axis shows the date, the tooltip keeps the hour
      callback:function(v){var l=String(this.getLabelForValue(v));return S.monPeriod>24?l.split(' ')[0]:l}},grid:{display:false},border:{display:false}},
      y:{beginAtZero:true,ticks:{color:tick,font:{family:mono,size:11},maxTicksLimit:5,callback:o.yCallback||undefined},grid:{color:grid},border:{display:false}}}};
  if(o.y1)opts.scales.y1={position:'right',beginAtZero:true,ticks:{color:tick,font:{family:mono,size:11},maxTicksLimit:5,callback:o.y1Callback||undefined},grid:{display:false},border:{display:false}};
  return opts}
function ds(label,data,color,o){o=o||{};return Object.assign({label:label,data:data,borderColor:color,backgroundColor:_alpha(color,o.fillA!=null?o.fillA:.12),fill:o.fill!==false,tension:.35,pointRadius:0,pointHoverRadius:4,borderWidth:2},o.extra||{})}
function updateChart(key,canvas,cfg){
  if(!canvas)return;
  var ch=charts[key];
  if(ch&&ch.canvas===canvas&&canvas.isConnected){
    ch.data.labels=cfg.data.labels;
    cfg.data.datasets.forEach(function(d,i){if(ch.data.datasets[i])ch.data.datasets[i].data=d.data;else ch.data.datasets.push(d)});
    ch.data.datasets.length=cfg.data.datasets.length;ch.update('none');return}
  if(ch){try{ch.destroy()}catch(e){}}
  charts[key]=new Chart(canvas,cfg)}
function clearChart(key){if(charts[key]){try{charts[key].destroy()}catch(e){}delete charts[key]}}
function fmtRate(bps){var u=S.lang==='ru'?['бит/с','Кбит/с','Мбит/с','Гбит/с']:['bps','Kbps','Mbps','Gbps'];var i=0;while(bps>=1000&&i<3){bps/=1000;i++}return (bps<10&&i>0?bps.toFixed(1):Math.round(bps))+' '+u[i]}

function drawMonitorCharts(){
  if(!window.Chart||S.tab!=='monitor')return;
  var span=S.monPeriod;
  var snap=S.history&&S.history.snapshots||[];
  var acc=_css('--ac'),gn=_css('--gn'),or=_css('--or'),vi=_css('--vi'),cy=_css('--cy');
  var c1=document.getElementById('ch-sessions');
  if(snap.length&&c1)updateChart('sess',c1,{type:'line',data:{labels:snap.map(function(x){return ts2t(x.ts,span)}),datasets:[ds(t('active_sessions'),snap.map(function(x){return x.sessions}),acc)]},options:baseOpts({legend:false})});
  else clearChart('sess');
  var tr=S.traffic&&S.traffic.hourly||[];var c2=document.getElementById('ch-traffic');
  if(tr.length&&c2){
    var step=tr.length>1?Math.max(60,tr[1].ts-tr[0].ts):3600;
    updateChart('traffic',c2,{type:'line',data:{labels:tr.map(function(x){return ts2t(x.ts,span)}),datasets:[
      ds('↓ '+t('download'),tr.map(function(x){return (x.down||0)*8/step}),gn),ds('↑ '+t('upload'),tr.map(function(x){return (x.up||0)*8/step}),or,{fillA:.06})]},
      options:baseOpts({yCallback:fmtRate,tooltipLabel:function(c){return c.dataset.label+': '+fmtRate(c.raw)}})})}
  else clearChart('traffic');
  var c3=document.getElementById('ch-res');
  if(snap.length&&c3){
    var cpu=snap.map(function(x,i){if(!i)return 0;var dt=x.ts-snap[i-1].ts;return dt>0?Math.max(0,Math.min(100,(x.cpu-snap[i-1].cpu)/dt*100)):0});
    updateChart('res',c3,{type:'line',data:{labels:snap.map(function(x){return ts2t(x.ts,span)}),datasets:[
      ds(t('memory')+' MB',snap.map(function(x){return Math.round(x.mem/1048576)}),vi,{extra:{yAxisID:'y'}}),
      ds('CPU %',cpu,cy,{fill:false,extra:{yAxisID:'y1'}})]},options:baseOpts({y1:true,y1Callback:function(v){return v+'%'}})})}
  else clearChart('res');
  var tl=S.connTimeline&&S.connTimeline.timeline||[];var c4=document.getElementById('ch-conns');
  if(tl.length&&c4){
    updateChart('conns',c4,{type:'bar',data:{labels:tl.map(function(x){return ts2t(x.ts,span)}),datasets:[
      {label:t('connections'),data:tl.map(function(x){return x.connections}),backgroundColor:_alpha(vi,.45),borderRadius:4,order:2},
      ds(t('unique_ips_label'),tl.map(function(x){return x.unique_ips}),cy,{fill:false,extra:{type:'line',yAxisID:'y1',order:1}})]},options:baseOpts({y1:true})})}
  else clearChart('conns')}

function chartCard(id,title,has,icon){return card(title,has?h('div',{className:'chart'},h('canvas',{id:id,role:'img','aria-label':title})):empty('activity',t('no_data_period')),{icon:icon})}

function userCell(name,on){return h('span',{className:'row',style:{fontWeight:'600'}},h('span',{className:'dot '+(on?'on':'')}),h('span',{className:'ellipsis'},name))}
function ipCell(ip,g){return ip?h('span',{className:'mono nowrap'},(g&&g.flag?g.flag+' ':'')+ip):'—'}

function renderOnline(){
  var o=S.online;if(!o)return null;
  var rows=o.online_users||[];
  var users=rows.filter(function(u){return !u.unauth}).length;
  var body=rows.length?rtable('online',[
    {l:t('username'),full:true,r:function(u){return u.unauth?h('span',{className:'row muted',title:t('unauth_session_d')},h('span',{className:'dot'}),h('i',null,t('unauth_session'))):userCell(u.username,true)}},
    {l:t('ip_address'),r:function(u){return ipCell(u.ip,u.geo)}},
    {l:t('location'),r:function(u){return geoText(u.geo)||'—'}},
    {l:t('isp'),r:function(u){return h('span',{className:'dim'},(u.geo&&u.geo.isp)||'—')}},
    {l:t('sessions'),cls:'r',r:function(u){return String(u.sessions)}}],rows,10)
    :empty('users',o.available===false?t('per_user_disabled'):t('no_active_conn'));
  var recent=(o.recently_active||[]);
  return card(t('online_users'),[body,recent.length?h('div',{style:{marginTop:'14px'}},h('div',{className:'lbl muted',style:{marginBottom:'8px'}},t('recently_active')),
    h('div',{className:'row-w'},recent.slice(0,24).map(function(u){return h('span',{className:'pill',title:u.ip||''},u.username+' · '+ago(u.last_seen))}))):null],
    {icon:'users',acts:h('span',{className:'pill gn'},tf('n_online',{n:users}))})}

function renderPerUser(){
  var pu=S.perUser;if(!pu)return null;
  var rows=(pu.users||[]).slice().sort(function(a,b){return (b.down+b.up)-(a.down+a.up)});
  if(!rows.length)return card(t('per_user_traffic'),empty('activity',pu.available?t('no_data_period'):t('per_user_disabled')),{icon:'download'});
  var max=Math.max.apply(null,rows.map(function(u){return (u.down||0)+(u.up||0)}))||1;
  return card(t('per_user_traffic'),[
    !pu.available?banner('w','alert',t('per_user_stale')):null,
    rtable('peruser',[
      {l:t('username'),full:true,r:function(u){return userCell(u.username,(u.sessions||0)>0)}},
      {l:t('download'),cls:'r',r:function(u){return h('span',{className:'gn mono'},fmt(u.down))}},
      {l:t('upload'),cls:'r',r:function(u){return h('span',{className:'or mono'},fmt(u.up))}},
      {l:t('share'),r:function(u){return h('div',{className:'bar',style:{minWidth:'80px'}},h('i',{style:{width:Math.max(2,((u.down||0)+(u.up||0))/max*100)+'%',background:'var(--ac)'}}))}},
      {l:t('last_seen'),r:function(u){return (u.sessions||0)>0?h('span',{className:'gn'},t('now')):ago(u.last_seen)}}],rows,8)],{icon:'download'})}

function renderConnLog(){
  var ps=S.panelSettings||{};
  if(!ps.detailed_log){
    return card(t('connection_log'),banner('i','info',[h('b',null,t('conn_log_off')),' ',t('conn_log_off_hint')],[btn(t('open_settings'),{sm:true,onClick:function(){go('settings');setTimeout(function(){var el=document.getElementById('sec-logging');if(el)el.scrollIntoView({behavior:'smooth'})},400)}})]),{icon:'logs'})}
  var rows=S.conns&&S.conns.connections||[];
  var top=S.conns&&S.conns.top_destinations||[];
  return h('div',{className:'g g2'},
    card(t('connection_log'),rows.length?rtable('connlog',[
      {l:t('time'),r:function(c){return h('span',{className:'mono nowrap'},ts2dt(c.ts))}},
      {l:t('ip'),r:function(c){return h('span',{className:'mono'},c.ip||'—')}},
      {l:t('destination'),full:true,r:function(c){return h('span',{className:'mono dim',style:{overflowWrap:'anywhere'}},c.dst||'—')}}],rows,12):empty('logs',t('no_conn_data')),{icon:'logs'}),
    card(t('top_destinations'),top.length?rtable('topdst',[
      {l:t('domain'),full:true,r:function(d){return h('span',{className:'mono',style:{overflowWrap:'anywhere'}},d.dst)}},
      {l:t('connections'),cls:'r',r:function(d){return num(d.count)}}],top,10):empty('globe',t('no_conn_data')),{icon:'globe'}))}

function renderMonitor(){
  var periods=[{v:1,l:t('p_1h')},{v:24,l:t('p_24h')},{v:168,l:t('p_7d')},{v:720,l:t('p_30d')},{v:8760,l:t('p_1y')}];
  var head=pageHead(t('nav_monitor'),null,[seg(periods,S.monPeriod,function(v){S.monPeriod=v;loadMonitorAll()},t('period'))]);
  if(S.monLoading&&!S.history)return h('div',null,head,h('div',{className:'charts'},skel(270,4)));
  var snap=S.history&&S.history.snapshots||[],tr=S.traffic&&S.traffic.hourly||[],tl=S.connTimeline&&S.connTimeline.timeline||[];
  var detailed=S.panelSettings&&S.panelSettings.detailed_log;
  return h('div',null,head,
    h('div',{className:'charts'},
      chartCard('ch-traffic',t('network_traffic'),tr.length,'download'),
      chartCard('ch-sessions',t('active_sessions'),snap.length,'users'),
      chartCard('ch-res',t('cpu_memory'),snap.length,'cpu'),
      detailed?chartCard('ch-conns',t('user_connections'),tl.length,'activity'):null),
    renderOnline(),
    renderPerUser(),
    renderConnLog(),
    h('div',{className:'row-w muted',style:{fontSize:'12px',marginTop:'12px',justifyContent:'space-between'}},
      S.dbSize?h('span',{className:'mono'},t('db_size')+': '+S.dbSize.db_mb+' MB'):null,
      h('span',null,t('geo_attr_pre'),h('a',{href:'https://db-ip.com',target:'_blank',rel:'noopener noreferrer'},'DB-IP'))))}
'''
