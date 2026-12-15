ICONS_JS = r'''
// Inline SVG icons (24x24, stroke). Built with createElementNS so the strict
// CSP (no inline HTML, no data: scripts) is never involved.
var ICONS={
  home:'M3 10.5 12 3l9 7.5|M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5',
  activity:'M3 12h4l3-8 4 16 3-8h4',
  users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2|c9,7,4|M22 21v-2a4 4 0 0 0-3-3.87|M16 3.13a4 4 0 0 1 0 7.75',
  settings:'c12,12,3|M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z',
  logs:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z|M14 2v6h6|M8 13h8|M8 17h8|M8 9h2',
  more:'c12,5,1|c12,12,1|c12,19,1',
  dots:'c5,12,1|c12,12,1|c19,12,1',
  plus:'M12 5v14|M5 12h14',
  x:'M18 6 6 18|M6 6l12 12',
  check:'M20 6 9 17l-5-5',
  copy:'M9 9h11v11H9z|M5 15H4V4h11v1',
  qr:'M3 3h7v7H3z|M14 3h7v7h-7z|M3 14h7v7H3z|M14 14h3v3h-3z|M20 14v.01|M14 20h.01|M17 20h4v-3|M20 17v.01',
  file:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z|M14 2v6h6',
  key:'c7.5,15.5,4.5|M10.7 12.3 21 2|M16 7l3 3|M19 4l2 2',
  lock:'M5 11h14v10H5z|M8 11V7a4 4 0 0 1 8 0v4',
  shield:'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
  power:'M18.36 6.64a9 9 0 1 1-12.73 0|M12 2v10',
  restart:'M3 12a9 9 0 1 0 3-6.7L3 8|M3 3v5h5',
  refresh:'M21 12a9 9 0 0 1-15.5 6.2L3 16|M3 21v-5h5|M3 12a9 9 0 0 1 15.5-6.2L21 8|M21 3v5h-5',
  trash:'M3 6h18|M8 6V4h8v2|M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6|M10 11v6|M14 11v6',
  edit:'M12 20h9|M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',
  eye:'M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12z|c12,12,3',
  eyeoff:'M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94|M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19|M14.12 14.12a3 3 0 1 1-4.24-4.24|M1 1l22 22',
  download:'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4|M7 10l5 5 5-5|M12 15V3',
  upload:'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4|M17 8l-5-5-5 5|M12 3v12',
  search:'c11,11,7|M21 21l-4.35-4.35',
  sun:'c12,12,4|M12 2v2|M12 20v2|M4.93 4.93l1.41 1.41|M17.66 17.66l1.41 1.41|M2 12h2|M20 12h2|M4.93 19.07l1.41-1.41|M17.66 6.34l1.41-1.41',
  moon:'M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z',
  monitor:'M2 4h20v13H2z|M8 21h8|M12 17v4',
  logout:'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4|M16 17l5-5-5-5|M21 12H9',
  alert:'M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z|M12 9v4|M12 17h.01',
  info:'c12,12,10|M12 16v-4|M12 8h.01',
  clock:'c12,12,10|M12 6v6l4 2',
  globe:'c12,12,10|M2 12h20|M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z',
  server:'M2 3h20v8H2z|M2 13h20v8H2z|M6 7h.01|M6 17h.01',
  down:'M12 5v14|M19 12l-7 7-7-7',
  up:'M12 19V5|M5 12l7-7 7 7',
  cert:'c12,9,6|M8.21 13.89 7 23l5-3 5 3-1.21-9.12',
  bell:'M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9|M13.73 21a2 2 0 0 1-3.46 0',
  link:'M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71|M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71',
  install:'M12 3v12|M7 10l5 5 5-5|M5 21h14',
  chev:'M9 18l6-6-6-6',
  cpu:'M5 5h14v14H5z|M9 9h6v6H9z|M9 1v4|M15 1v4|M9 19v4|M15 19v4|M1 9h4|M1 15h4|M19 9h4|M19 15h4',
  zap:'M13 2 3 14h9l-1 8 10-12h-9z',
  phone:'M5 2h14v20H5z|M12 18h.01',
  wand:'M15 4V2|M15 16v-2|M8 9h2|M20 9h2|M17.8 11.8 19 13|M15 9h.01|M17.8 6.2 19 5|M3 21l9-9|M12.2 6.2 11 5'
};
var _SVGNS='http://www.w3.org/2000/svg';
function ic(name,cls){
  var s=document.createElementNS(_SVGNS,'svg');
  s.setAttribute('viewBox','0 0 24 24');
  s.setAttribute('class','i'+(cls?' '+cls:''));
  s.setAttribute('aria-hidden','true');
  var spec=ICONS[name]||'';
  spec.split('|').forEach(function(p){
    if(!p)return;
    var el;
    if(p.charAt(0)==='c'){var a=p.slice(1).split(',');el=document.createElementNS(_SVGNS,'circle');el.setAttribute('cx',a[0]);el.setAttribute('cy',a[1]);el.setAttribute('r',a[2])}
    else{el=document.createElementNS(_SVGNS,'path');el.setAttribute('d',p)}
    s.appendChild(el)});
  s.__icon=name;
  return s}
'''
