USERS_JS = r'''
S.userNotes=S.userNotes||{};
function _usage(){var m={};((S.perUser24&&S.perUser24.users)||[]).forEach(function(u){m[u.username]=u});return m}
function sortUsers(list,usage){
  var s=S.userSort,sorted=list.slice();
  function tot(u){var x=usage[u.username];return x?(x.down||0)+(x.up||0):0}
  function on(u){var x=usage[u.username];return x&&x.sessions?1:0}
  sorted.sort(function(a,b){
    if(s==='name_desc')return b.username.localeCompare(a.username);
    if(s==='date_new')return (b.created_at||'').localeCompare(a.created_at||'')||a.username.localeCompare(b.username);
    if(s==='date_old')return (a.created_at||'').localeCompare(b.created_at||'')||a.username.localeCompare(b.username);
    if(s==='traffic')return tot(b)-tot(a)||a.username.localeCompare(b.username);
    if(s==='online')return on(b)-on(a)||tot(b)-tot(a)||a.username.localeCompare(b.username);
    return a.username.localeCompare(b.username)});
  return sorted}

function userMenu(e,u){
  var dis=u.enabled===false;
  openMenu(e,[
    {l:t('show_password'),icon:'eye',onClick:function(){revealPassword(u.username).catch(function(er){toast(er.message,true)})}},
    {l:t('copy_password'),icon:'copy',onClick:function(){copyUserPassword(u.username).catch(function(er){toast(er.message,true)})}},
    {l:t('change_password'),icon:'key',onClick:function(){S.modal={t:'chgpass',u:u.username,d:{np:genPassword(16)}};R()}},
    {l:t('note'),icon:'edit',onClick:function(){S.modal={t:'note',u:u.username,d:{note:S.userNotes[u.username]||''}};R()}},
    {l:t('config_toml'),icon:'file',onClick:function(){showCfg(u.username,'toml').catch(function(er){toast(er.message,true)})}},
    '-',
    {l:dis?t('btn_enable'):t('btn_disable'),icon:dis?'check':'power',onClick:function(){toggleUser(u.username).catch(function(er){toast(er.message,true)})}},
    {l:t('btn_del'),icon:'trash',danger:true,onClick:function(){deleteUser(u.username)}}],u.username)}

function renderUserRow(u,usage){
  var dis=u.enabled===false,x=usage[u.username],on=!!(x&&x.sessions>0),note=S.userNotes[u.username];
  var meta=[];
  if(dis)meta.push(h('span',{className:'pill rd'},t('user_disabled')));
  else if(on){
    meta.push(h('span',{className:'gn'},h('span',{className:'dot on'}),tf('sessions_n',{n:x.sessions})));
    if(x.ip)meta.push(h('span',{className:'mono'},((x.geo&&x.geo.flag)?x.geo.flag+' ':'')+x.ip));
  }else meta.push(h('span',null,x&&x.last_seen?tf('last_seen_n',{t:ago(x.last_seen)}):t('not_connected_24h')));
  if(x&&(x.down||x.up))meta.push(h('span',{title:t('traffic_24h')},ic('download','i-sm'),fmt((x.down||0)+(x.up||0))+' / 24'+(S.lang==='ru'?'ч':'h')));
  return h('div',{className:'u'+(dis?' dis':''),id:'u-'+u.username},
    h('div',{className:'av','aria-hidden':'true'},(u.username||'?').charAt(0).toUpperCase(),on?h('span',{className:'dot on'}):null),
    h('div',{className:'u-body grow'},
      h('div',{className:'u-n'},h('span',null,u.username)),
      note?h('button',{type:'button',className:'u-note',title:t('edit_note'),onClick:function(){S.modal={t:'note',u:u.username,d:{note:note}};R()}},note):null,
      h('div',{className:'u-meta'},meta)),
    h('div',{className:'u-acts'},
      btn(t('btn_qr'),{icon:'qr',sm:true,lblCls:'lbl-t',onClick:act(function(){return showCfg(u.username,'deeplink')})}),
      btn(t('more_actions'),{icon:'dots',sm:true,icOnly:true,onClick:function(e){userMenu(e,u)}})))}

function openAddUser(){S.modal={t:'add',d:{password:genPassword(16)}};R()}
function renderUsers(){
  var usage=_usage();
  var list=S.users||[];
  var f=(S.userFilter||'').toLowerCase().trim();
  var shown=f?list.filter(function(u){return u.username.toLowerCase().indexOf(f)>=0||(S.userNotes[u.username]||'').toLowerCase().indexOf(f)>=0}):list;
  shown=sortUsers(shown,usage);
  var onlineN=list.filter(function(u){var x=usage[u.username];return x&&x.sessions>0}).length;
  var sortOpts=[{v:'name_asc',l:t('sort_name_az')},{v:'name_desc',l:t('sort_name_za')},{v:'online',l:t('sort_online')},{v:'traffic',l:t('sort_traffic')},{v:'date_new',l:t('sort_date_new')},{v:'date_old',l:t('sort_date_old')}];
  return h('div',null,
    pageHead(t('nav_users'),tf('users_sub',{n:list.length,o:onlineN}),[
      btn(t('add_user'),{kind:'p',icon:'plus',onClick:openAddUser}),
      btn(t('more_actions'),{icon:'dots',icOnly:true,onClick:function(e){openMenu(e,[
        {l:t('export_csv'),icon:'download',onClick:function(){exportUsersCsv().catch(function(er){toast(er.message,true)})}},
        {l:t('import_csv'),icon:'upload',onClick:importCsv}])}})]),
    h('div',{className:'tools'},
      h('div',{className:'in-w grow'},ic('search'),h('input',{className:'in',type:'search',id:'user-search',placeholder:t('search_users'),'aria-label':t('search_users'),value:S.userFilter||'',onInput:function(e){S.userFilter=e.target.value;R()}})),
      h('select',{className:'in','aria-label':t('sort'),value:S.userSort,onChange:function(e){S.userSort=e.target.value;R()}},sortOpts.map(function(o){return h('option',{value:o.v,selected:o.v===S.userSort},o.l)}))),
    !S.users.length&&!S.status?h('div',null,skel(70,5)):
    shown.length?h('div',{className:'ulist'},shown.map(function(u){return renderUserRow(u,usage)})):
      card(null,empty('users',f?t('nothing_found'):t('no_users_yet'))))}
'''
