"""The panel's stylesheet: one set of design tokens, light and dark.

Layout: a sidebar from 1024px up; below that a compact top bar and a bottom
tab bar sized for thumbs (44px+ targets) that respects the iPhone home
indicator. Tables turn into stacked cards on narrow screens (.rt).
"""

_DARK = """
  --bg:#0b0f17;--bg2:#0e1420;--sf:#121a28;--sf2:#172235;--sf3:#1e2b42;
  --bd:#223049;--bd2:#2e3f5e;
  --tx:#e8edf6;--tx2:#a9b5c9;--tx3:#8190a8;
  --ac:#5b93ff;--ac-h:#76a6ff;--ac-bg:rgba(91,147,255,.14);--ac-bd:rgba(91,147,255,.35);
  --gn:#3dd68c;--gn-bg:rgba(61,214,140,.13);--rd:#ff7a7a;--rd-bg:rgba(255,122,122,.13);
  --or:#fbbf24;--or-bg:rgba(251,191,36,.13);--vi:#b197fc;--cy:#38d1ee;
  --sh1:0 1px 2px rgba(0,0,0,.35);--sh2:0 8px 28px rgba(0,0,0,.45);
  --scrim:rgba(3,6,12,.62);--chart-grid:rgba(255,255,255,.06);
  color-scheme:dark;
"""

_LIGHT = """
  --bg:#f5f7fb;--bg2:#ffffff;--sf:#ffffff;--sf2:#f2f5fa;--sf3:#e8edf5;
  --bd:#e2e7f0;--bd2:#cdd5e2;
  --tx:#0f172a;--tx2:#475569;--tx3:#5f6d84;
  --ac:#2563eb;--ac-h:#1d4ed8;--ac-bg:rgba(37,99,235,.09);--ac-bd:rgba(37,99,235,.3);
  --gn:#059669;--gn-bg:rgba(5,150,105,.1);--rd:#dc2626;--rd-bg:rgba(220,38,38,.08);
  --or:#b45309;--or-bg:rgba(217,119,6,.1);--vi:#7c3aed;--cy:#0891b2;
  --sh1:0 1px 2px rgba(15,23,42,.06);--sh2:0 10px 30px rgba(15,23,42,.14);
  --scrim:rgba(15,23,42,.38);--chart-grid:rgba(15,23,42,.07);
  color-scheme:light;
"""

CSS = (
    ":root{" + _DARK + """
  --r-sm:8px;--r:12px;--r-lg:16px;
  --f:system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;
  --m:ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace;
  --side-w:276px;--bnav-h:64px;--top-h:56px;
  --sat:env(safe-area-inset-top,0px);--sab:env(safe-area-inset-bottom,0px);
  --sal:env(safe-area-inset-left,0px);--sar:env(safe-area-inset-right,0px);
}
[data-theme="light"]{""" + _LIGHT + """}
@media (prefers-color-scheme:light){[data-theme="system"]{""" + _LIGHT + """}}
"""
    + r"""
*{margin:0;padding:0;box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{background:var(--bg);color:var(--tx);font:14px/1.45 var(--f);min-height:100vh;min-height:100dvh;-webkit-font-smoothing:antialiased;-webkit-tap-highlight-color:transparent}
input,textarea,select,button{font:inherit;color:inherit}
button{cursor:pointer;background:none;border:0}
a{color:var(--ac);text-decoration:none}
svg.i{width:18px;height:18px;flex-shrink:0;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
svg.i-sm{width:15px;height:15px}
svg.i-lg{width:22px;height:22px}
::selection{background:var(--ac);color:#fff}
::-webkit-scrollbar{width:8px;height:8px}::-webkit-scrollbar-thumb{background:var(--bd2);border-radius:8px;border:2px solid transparent;background-clip:padding-box}::-webkit-scrollbar-track{background:transparent}
:focus-visible{outline:2px solid var(--ac);outline-offset:2px;border-radius:6px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.mono{font-family:var(--m)}
.muted{color:var(--tx3)}
.dim{color:var(--tx2)}
.nowrap{white-space:nowrap}
.ellipsis{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.grow{flex:1;min-width:0}
.row{display:flex;align-items:center;gap:8px;min-width:0}
.row-w{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.col{display:flex;flex-direction:column;gap:6px}
.sp{flex:1}
.gn{color:var(--gn)}.rd{color:var(--rd)}.or{color:var(--or)}.ac{color:var(--ac)}

/* ── Shell ─────────────────────────────────────── */
.shell{min-height:100vh;min-height:100dvh}
.side{display:none}
.main{min-width:0}
.top{position:sticky;top:0;z-index:30;display:flex;align-items:center;gap:10px;height:calc(var(--top-h) + var(--sat));padding:var(--sat) calc(14px + var(--sar)) 0 calc(14px + var(--sal));background:color-mix(in srgb,var(--bg) 86%,transparent);backdrop-filter:saturate(1.6) blur(14px);-webkit-backdrop-filter:saturate(1.6) blur(14px);border-bottom:1px solid var(--bd)}
.top .mark{width:30px;height:30px;border-radius:8px;flex-shrink:0}
.top-t{font-weight:650;font-size:15px;letter-spacing:-.01em}
.top-s{font-size:12px;color:var(--tx3);font-family:var(--m)}
.content{max-width:1360px;margin:0 auto;padding:16px calc(14px + var(--sar)) calc(var(--bnav-h) + var(--sab) + 24px) calc(14px + var(--sal))}
.bnav{position:fixed;left:0;right:0;bottom:0;z-index:40;display:grid;grid-template-columns:repeat(5,1fr);height:calc(var(--bnav-h) + var(--sab));padding:0 var(--sar) var(--sab) var(--sal);background:color-mix(in srgb,var(--bg2) 92%,transparent);backdrop-filter:saturate(1.6) blur(16px);-webkit-backdrop-filter:saturate(1.6) blur(16px);border-top:1px solid var(--bd)}
.bnav a{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;color:var(--tx3);font-size:11px;font-weight:600;min-height:48px;position:relative;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;padding:0 2px}
.bnav a[aria-current="page"]{color:var(--ac)}
.bnav a[aria-current="page"]::before{content:"";position:absolute;top:0;width:28px;height:3px;border-radius:0 0 3px 3px;background:var(--ac)}
.bnav svg.i{width:22px;height:22px}
.badge-dot{position:absolute;top:8px;margin-left:18px;width:8px;height:8px;border-radius:50%;background:var(--or);box-shadow:0 0 0 2px var(--bg2)}

@media (min-width:1024px){
  .shell{display:grid;grid-template-columns:var(--side-w) 1fr}
  .side{display:flex;flex-direction:column;position:sticky;top:0;height:100vh;height:100dvh;padding:18px 14px 14px;background:var(--bg2);border-right:1px solid var(--bd);overflow-y:auto}
  .top,.bnav{display:none}
  .content{padding:28px 36px 48px}
}
.brand{display:flex;align-items:center;padding:4px 8px 18px}
.brand img{height:30px;width:auto}
.srv{display:flex;align-items:center;gap:8px;padding:10px 12px;margin:0 0 14px;border-radius:var(--r);background:var(--sf2);border:1px solid var(--bd);font-size:12px;min-width:0}
.srv b{font-family:var(--m);font-weight:600;font-size:12px}
.nav{display:flex;flex-direction:column;gap:2px}
.nav a{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:10px;color:var(--tx2);font-weight:550;position:relative}
.nav a:hover{background:var(--sf2);color:var(--tx)}
.nav a[aria-current="page"]{background:var(--ac-bg);color:var(--ac)}
.nav .count{margin-left:auto;font-size:11px;font-weight:700;padding:1px 7px;border-radius:999px;background:var(--sf3);color:var(--tx2)}
.side-foot{margin-top:auto;display:flex;flex-direction:column;gap:8px;padding-top:14px;border-top:1px solid var(--bd)}
.side-prefs{display:grid;grid-template-columns:auto 1fr;gap:8px}
.side-prefs .seg{width:100%}.side-prefs .seg button{flex:1}
.side-acct{display:flex;align-items:center;gap:4px;min-width:0}
.side-acct>.btn:first-child{flex:1;min-width:0;justify-content:flex-start}
.side-acct>.btn:first-child span{overflow:hidden;text-overflow:ellipsis}
.ver{font-size:11px;color:var(--tx3);font-family:var(--m);padding:0 4px}

/* logo: dark-text artwork on light surfaces, light-text artwork on dark */
/* !important: layout rules such as ".login-c img{display:block}" must not
   bring the hidden variant back. */
.logo-d{display:none!important}
[data-theme="dark"] .logo-l{display:none!important}[data-theme="dark"] .logo-d{display:block!important}
@media (prefers-color-scheme:dark){[data-theme="system"] .logo-l{display:none!important}[data-theme="system"] .logo-d{display:block!important}}
.tools{display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap}
.tools>.in-w{flex:1 1 240px}
.tools>select{flex:0 0 auto;width:auto}
@media (max-width:560px){.tools>select{flex:1 1 100%}}

/* ── Page ──────────────────────────────────────── */
.ph{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:16px}
.ph h1{font-size:22px;font-weight:700;letter-spacing:-.02em;line-height:1.2}
.ph .sub{font-size:13px;color:var(--tx3)}
.ph .acts{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
@media (max-width:640px){.ph h1{font-size:19px}.ph .acts{margin-left:0;width:100%}}
.page{animation:fade .2s ease-out}
/* opacity only: a transform here leaves Safari painting stale copies of cards
   after the content above them grows */
@keyframes fade{from{opacity:0}to{opacity:1}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}

/* ── Grid ──────────────────────────────────────── */
.g{display:grid;gap:12px;margin-bottom:12px}
/* two-up rows wrap with flex for the same Safari reason */
.g2{display:flex;flex-wrap:wrap}.g2>*{flex:1 1 calc(50% - 6px);min-width:0}
.g3{grid-template-columns:repeat(3,minmax(0,1fr))}
.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
@media (min-width:900px){.kpis{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media (max-width:900px){.g3{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:720px){.g3,.g4{grid-template-columns:minmax(0,1fr)}.g2>*{flex-basis:100%}}
.charts{display:grid;gap:12px;grid-template-columns:minmax(0,1fr);margin-bottom:12px}
@media (min-width:1100px){.charts{grid-template-columns:repeat(2,minmax(0,1fr))}.charts>.card:last-child:nth-child(odd){grid-column:1/-1}}

/* ── Cards ─────────────────────────────────────── */
.card{background:var(--sf);border:1px solid var(--bd);border-radius:var(--r-lg);padding:16px;box-shadow:var(--sh1);min-width:0}
.g>.card,.charts>.card{margin:0}
.card+.card{margin-top:12px}
.g>.card+.card,.charts>.card+.card{margin-top:0}
.card-h{display:flex;align-items:center;gap:8px;margin-bottom:12px;min-height:28px}
.card-h h2{font-size:14px;font-weight:650;letter-spacing:-.005em}
.card-h .acts{margin-left:auto;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.card-d{font-size:13px;color:var(--tx3);margin:-6px 0 12px;line-height:1.5}
@media (min-width:1024px){.card{padding:18px 20px}}
.sec-h{font-size:12px;font-weight:700;color:var(--tx3);text-transform:uppercase;letter-spacing:.06em;margin:22px 4px 10px}
.sec-h:first-child{margin-top:4px}

/* KPI tiles */
.kpi{display:flex;flex-direction:column;gap:6px;padding:14px 16px}
.kpi-l{display:flex;align-items:center;gap:7px;font-size:12px;font-weight:600;color:var(--tx3)}
.kpi-l svg.i{width:16px;height:16px}
.kpi-v{font-size:24px;font-weight:700;letter-spacing:-.02em;line-height:1.15;font-variant-numeric:tabular-nums}
.kpi-s{font-size:12px;color:var(--tx3);font-variant-numeric:tabular-nums}
@media (max-width:420px){.kpi{padding:12px}.kpi-v{font-size:20px}}
.kpi.ok .kpi-v{color:var(--gn)}.kpi.bad .kpi-v{color:var(--rd)}.kpi.warn .kpi-v{color:var(--or)}

/* meters */
.meter{display:grid;grid-template-columns:72px 1fr auto;gap:12px;align-items:center;padding:8px 0}
.meter+.meter{border-top:1px solid var(--bd)}
.meter-l{font-size:13px;font-weight:600;color:var(--tx2)}
.meter-v{font-size:13px;font-family:var(--m);font-variant-numeric:tabular-nums;text-align:right;min-width:120px}
.bar{height:8px;border-radius:8px;background:var(--sf3);overflow:hidden}
.bar>i{display:block;height:100%;border-radius:8px;background:var(--gn);transition:width .5s}
.bar.warn>i{background:var(--or)}.bar.bad>i{background:var(--rd)}
@media (max-width:480px){.meter{grid-template-columns:56px 1fr}.meter-v{grid-column:1/-1;text-align:left;min-width:0;margin-top:-6px;color:var(--tx3)}}

/* key/value */
/* rows of flex, not a grid: a grid nested in the dashboard's card grid came
   out shorter than its content in Safari, and the next card slid under it */
.kv{display:flex;flex-direction:column;gap:8px;font-size:13px}
.kv>div{display:flex;align-items:baseline;justify-content:space-between;gap:16px}
.kv dt{color:var(--tx3);flex-shrink:0}
.kv dd{font-family:var(--m);font-size:12.5px;text-align:right;overflow-wrap:anywhere;min-width:0}

/* ── Buttons ───────────────────────────────────── */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:36px;padding:0 14px;border-radius:10px;border:1px solid var(--bd);background:var(--sf2);color:var(--tx);font-size:13px;font-weight:600;white-space:nowrap;transition:background .15s,border-color .15s,color .15s}
.btn:hover{background:var(--sf3);border-color:var(--bd2)}
.btn:disabled{opacity:.5;cursor:not-allowed}
.btn-p{background:var(--ac);border-color:var(--ac);color:#fff}.btn-p:hover{background:var(--ac-h);border-color:var(--ac-h)}
.btn-d{color:var(--rd);background:var(--rd-bg);border-color:transparent}.btn-d:hover{background:var(--rd);color:#fff}
.btn-g{background:transparent;border-color:transparent;color:var(--tx2)}.btn-g:hover{background:var(--sf2);color:var(--tx)}
.btn-sm{min-height:32px;padding:0 11px;font-size:12.5px;border-radius:9px}
.btn-ic{width:36px;padding:0}.btn-sm.btn-ic{width:32px}
.btn-block{width:100%}
@media (max-width:1023px){.btn{min-height:44px}.btn-sm{min-height:40px}.btn-ic{width:44px}.btn-sm.btn-ic{width:40px}}
.btn .spin{width:14px;height:14px}

/* segmented control */
.seg{display:inline-flex;gap:2px;padding:3px;border-radius:11px;background:var(--sf2);border:1px solid var(--bd);max-width:100%;overflow-x:auto;scrollbar-width:none}
.seg::-webkit-scrollbar{display:none}
.seg button{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:30px;padding:0 12px;border-radius:8px;font-size:12.5px;font-weight:600;color:var(--tx3);white-space:nowrap}
.seg button[aria-pressed="true"]{background:var(--sf);color:var(--tx);box-shadow:var(--sh1)}
[data-theme] .seg button[aria-pressed="true"]{outline:1px solid var(--bd)}
@media (max-width:1023px){.seg button{min-height:38px;padding:0 14px}}
.seg-ic button{padding:0 10px}
@media (max-width:640px){.seg-fill{width:100%}.seg-fill button{flex:1;padding:0 6px}}

/* switch */
.sw{display:flex;align-items:flex-start;gap:12px;width:100%;text-align:left;padding:10px 0;min-height:44px}
.sw+.sw{border-top:1px solid var(--bd)}
.sw-t{position:relative;flex-shrink:0;width:42px;height:24px;border-radius:999px;background:var(--sf3);border:1px solid var(--bd2);transition:background .18s;margin-top:1px}
.sw-t::after{content:"";position:absolute;top:2px;left:2px;width:18px;height:18px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.3);transition:transform .18s}
.sw[aria-checked="true"] .sw-t{background:var(--ac);border-color:var(--ac)}
.sw[aria-checked="true"] .sw-t::after{transform:translateX(18px)}
.sw:disabled{opacity:.55;cursor:not-allowed}
.sw-l{font-size:13.5px;font-weight:600;color:var(--tx)}
.sw-d{font-size:12.5px;color:var(--tx3);margin-top:2px;line-height:1.45}

/* ── Forms ─────────────────────────────────────── */
.fld{display:flex;flex-direction:column;gap:6px;margin-bottom:14px;min-width:0}
.fld>label,.lbl{font-size:12.5px;font-weight:600;color:var(--tx2)}
.hint{font-size:12px;color:var(--tx3);line-height:1.45}
.in{width:100%;min-height:40px;padding:8px 12px;border-radius:10px;border:1px solid var(--bd);background:var(--bg);color:var(--tx);font-size:14px;outline:none;transition:border-color .15s,box-shadow .15s}
.in:focus{border-color:var(--ac);box-shadow:0 0 0 3px var(--ac-bg)}
.in.mono{font-family:var(--m);font-size:13px}
select.in{appearance:none;-webkit-appearance:none;padding-right:34px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' stroke='%238190a8' stroke-width='1.8' fill='none' stroke-linecap='round'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 12px center}
textarea.in{min-height:120px;resize:vertical;line-height:1.5}
@media (max-width:1023px){.in{min-height:44px;font-size:16px}}
.in-w{position:relative;display:flex;align-items:center}
.in-w>svg.i{position:absolute;left:12px;color:var(--tx3);pointer-events:none}
.in-w>.in{padding-left:38px}
.in-g{display:flex;gap:6px}.in-g>.in{flex:1;min-width:0}
.fgrid{display:grid;gap:0 14px;grid-template-columns:repeat(auto-fill,minmax(210px,1fr))}

/* ── Banners ───────────────────────────────────── */
.ban{display:flex;align-items:flex-start;gap:12px;padding:12px 14px;border-radius:var(--r);margin-bottom:12px;border:1px solid;font-size:13px;line-height:1.5}
.ban>svg.i{margin-top:1px}
.ban b{font-weight:650}
.ban .acts{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;align-self:center}
.ban-w{background:var(--or-bg);border-color:color-mix(in srgb,var(--or) 35%,transparent);color:var(--tx)}
.ban-w>svg.i{color:var(--or)}
.ban-e{background:var(--rd-bg);border-color:color-mix(in srgb,var(--rd) 35%,transparent)}
.ban-e>svg.i{color:var(--rd)}
.ban-i{background:var(--ac-bg);border-color:var(--ac-bd)}
.ban-i>svg.i{color:var(--ac)}
@media (max-width:640px){.ban{flex-wrap:wrap}.ban .acts{margin-left:30px;width:100%}}
/* sticky, so it needs an opaque fill: the tint alone let scrolled content show through */
.pending{background:linear-gradient(var(--or-bg),var(--or-bg)),var(--sf)}
/* on phones it would cover a quarter of the screen, so it only sticks on desktop */
@media (min-width:1024px){.pending{position:sticky;top:12px;z-index:20;box-shadow:var(--sh2)}}

/* ── Status bits ───────────────────────────────── */
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--tx3);flex-shrink:0}
.dot.on{background:var(--gn);box-shadow:0 0 0 3px var(--gn-bg)}
.dot.off{background:var(--rd);box-shadow:0 0 0 3px var(--rd-bg)}
.dot.idle{background:var(--or)}
.pill{display:inline-flex;align-items:center;gap:5px;padding:2px 9px;border-radius:999px;font-size:11.5px;font-weight:650;background:var(--sf3);color:var(--tx2);white-space:nowrap}
.pill.gn{background:var(--gn-bg);color:var(--gn)}.pill.rd{background:var(--rd-bg);color:var(--rd)}.pill.or{background:var(--or-bg);color:var(--or)}.pill.ac{background:var(--ac-bg);color:var(--ac)}
.tag{font-family:var(--m);font-size:12px;padding:2px 8px;border-radius:6px;background:var(--sf2);border:1px solid var(--bd)}

/* ── Responsive table ──────────────────────────── */
.rt-w{overflow-x:auto;margin:0 -4px;padding:0 4px}
.rt{width:100%;border-collapse:collapse;font-size:13px}
.rt th{text-align:left;font-size:12px;font-weight:600;color:var(--tx3);padding:8px 10px;border-bottom:1px solid var(--bd);white-space:nowrap}
.rt td{padding:10px;border-bottom:1px solid var(--bd);vertical-align:middle;font-variant-numeric:tabular-nums}
.rt tr:last-child td{border-bottom:0}
.rt tbody tr:hover td{background:var(--sf2)}
.rt .r{text-align:right}
.rt .m{font-family:var(--m);font-size:12.5px}
@media (max-width:720px){
  .rt thead{display:none}
  .rt,.rt tbody,.rt tr,.rt td{display:block;width:100%}
  .rt tr{display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;padding:12px 0;border-bottom:1px solid var(--bd)}
  .rt tr:last-child{border-bottom:0}
  .rt td{padding:0;border:0;min-width:0;overflow-wrap:anywhere}
  .rt td.r{text-align:left}
  .rt td.full{grid-column:1/-1}
  .rt td[data-l]::before{content:attr(data-l);display:block;font-size:11px;font-weight:600;color:var(--tx3);margin-bottom:1px;font-family:var(--f)}
  .rt td.full::before{display:none}
  .rt tbody tr:hover td{background:none}
}
.more{display:flex;justify-content:center;padding-top:10px}

/* ── Users ─────────────────────────────────────── */
.ulist{display:flex;flex-direction:column;gap:8px}
.u{display:flex;align-items:center;gap:12px;padding:12px 14px;background:var(--sf);border:1px solid var(--bd);border-radius:var(--r-lg);box-shadow:var(--sh1);min-width:0}
.u:hover{border-color:var(--bd2)}
.u.dis{opacity:.6}
.av{position:relative;flex-shrink:0;width:40px;height:40px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:15px;color:#fff;background:linear-gradient(135deg,var(--ac),color-mix(in srgb,var(--ac) 55%,var(--vi)))}
.u.dis .av{background:var(--tx3)}
.av .dot{position:absolute;right:-3px;bottom:-3px;width:12px;height:12px;border:2px solid var(--sf);box-shadow:none}
.u-n{font-weight:650;font-size:14px;display:flex;align-items:center;gap:8px;min-width:0}
.u-n span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.u-note{font-size:12.5px;color:var(--tx3);font-style:italic;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;cursor:pointer;max-width:100%;text-align:left;padding:0}
.u-note:hover{color:var(--tx2)}
.u-meta{font-size:12.5px;color:var(--tx3);display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:3px}
.u-meta span{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}
.u-acts{display:flex;gap:6px;flex-shrink:0}
.u-acts .lbl-t{display:none}
@media (min-width:1180px){.u-acts .lbl-t{display:inline}}
@media (max-width:560px){.u{flex-wrap:wrap}.u-body{flex:1 1 calc(100% - 52px)}.u-acts{width:100%;padding-left:52px}.u-acts .btn{flex:1}.u-acts .btn-ic{flex:0 0 44px}.u-acts .lbl-t{display:inline}}
.empty{text-align:center;padding:40px 16px;color:var(--tx3);font-size:13.5px}
.empty svg.i{width:36px;height:36px;margin-bottom:10px;opacity:.6}

/* ── Modal, sheet, menu ────────────────────────── */
.scrim{position:fixed;inset:0;z-index:100;background:var(--scrim);backdrop-filter:blur(3px);-webkit-backdrop-filter:blur(3px);display:flex;align-items:center;justify-content:center;padding:16px;animation:fade .15s}
.md{width:100%;max-width:520px;max-height:min(88vh,900px);overflow:auto;background:var(--sf);border:1px solid var(--bd);border-radius:20px;box-shadow:var(--sh2);padding:22px}
.md-wide{max-width:640px}
.md-h{display:flex;align-items:flex-start;gap:12px;margin-bottom:16px}
.md-h h2{font-size:17px;font-weight:700;letter-spacing:-.01em;line-height:1.3}
.md-h .sub{font-size:13px;color:var(--tx3);margin-top:2px}
.md-h .x{margin-left:auto;margin-top:-4px;margin-right:-6px}
.md-f{display:flex;gap:8px;justify-content:flex-end;margin-top:18px;flex-wrap:wrap}
@media (max-width:640px){
  .scrim{align-items:flex-end;padding:0}
  .md{max-width:none;border-radius:22px 22px 0 0;padding:18px 16px calc(16px + var(--sab));max-height:92vh;animation:up .22s ease-out}
  .md-f{flex-direction:column-reverse}.md-f .btn{width:100%}
  .md::before{content:"";display:block;width:40px;height:4px;border-radius:4px;background:var(--bd2);margin:-6px auto 12px}
}
@keyframes up{from{transform:translateY(30px);opacity:.6}to{transform:none;opacity:1}}
.menu-scrim{position:fixed;inset:0;z-index:90}
.menu{position:fixed;z-index:95;min-width:220px;max-width:calc(100vw - 24px);background:var(--sf);border:1px solid var(--bd);border-radius:14px;box-shadow:var(--sh2);padding:6px;animation:fade .12s}
.menu button{display:flex;align-items:center;gap:10px;width:100%;padding:10px 12px;border-radius:9px;font-size:13.5px;font-weight:550;color:var(--tx);text-align:left;min-height:40px}
.menu button:hover,.menu button:focus-visible{background:var(--sf2)}
.menu button.danger{color:var(--rd)}
.menu hr{border:0;border-top:1px solid var(--bd);margin:5px 4px}
.menu .mh{padding:8px 12px 4px;font-size:12px;color:var(--tx3);font-weight:600}
@media (max-width:640px){
  .menu-scrim{background:var(--scrim)}
  .menu{left:0!important;right:0!important;top:auto!important;bottom:0;max-width:none;border-radius:22px 22px 0 0;padding:10px 10px calc(10px + var(--sab));animation:up .2s ease-out}
  .menu button{min-height:50px;font-size:15px}
}
.qr-box{display:flex;flex-direction:column;align-items:center;gap:12px}
.qr{background:#fff;padding:14px;border-radius:16px;line-height:0}
.qr img,.qr canvas{width:min(260px,70vw)!important;height:auto!important;image-rendering:pixelated}
.code{background:var(--bg);border:1px solid var(--bd);border-radius:12px;padding:12px 14px;font-family:var(--m);font-size:12.5px;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere;max-height:340px;overflow:auto;color:var(--tx2)}
.secret{font-family:var(--m);font-size:15px;letter-spacing:.04em;padding:12px 14px;border-radius:12px;background:var(--bg);border:1px dashed var(--bd2);text-align:center;overflow-wrap:anywhere}

/* ── Toast ─────────────────────────────────────── */
#toast-host{position:fixed;z-index:200;left:50%;transform:translateX(-50%);bottom:calc(var(--bnav-h) + var(--sab) + 14px);display:flex;flex-direction:column;gap:8px;width:min(440px,calc(100vw - 24px));pointer-events:none}
@media (min-width:1024px){#toast-host{left:auto;right:24px;transform:none;bottom:24px}}
.toast{display:flex;align-items:flex-start;gap:10px;padding:12px 14px;border-radius:14px;background:var(--sf);border:1px solid var(--bd);box-shadow:var(--sh2);font-size:13.5px;line-height:1.45;pointer-events:auto;animation:up .2s ease-out}
.toast svg.i{margin-top:1px}
.toast.ok svg.i{color:var(--gn)}.toast.err svg.i{color:var(--rd)}
.toast.err{border-color:color-mix(in srgb,var(--rd) 40%,var(--bd))}

/* ── Login ─────────────────────────────────────── */
.login{min-height:100vh;min-height:100dvh;display:flex;align-items:center;justify-content:center;padding:24px 16px calc(24px + var(--sab));background:radial-gradient(1200px 600px at 50% -10%,var(--ac-bg),transparent 70%)}
.login-c{width:100%;max-width:380px;background:var(--sf);border:1px solid var(--bd);border-radius:22px;box-shadow:var(--sh2);padding:30px 26px}
.login-c img{display:block;height:44px;width:auto;margin:0 auto 22px}
.login-c h1{font-size:19px;font-weight:700;text-align:center;letter-spacing:-.01em}
.login-c p{font-size:13px;color:var(--tx3);text-align:center;margin:6px 0 20px}
.login-f{display:flex;justify-content:center;gap:8px;margin-top:20px;flex-wrap:wrap}
.otp{font-family:var(--m);font-size:22px!important;letter-spacing:.35em;text-align:center}

/* ── Logs ──────────────────────────────────────── */
.logs{background:var(--bg);border:1px solid var(--bd);border-radius:var(--r);font-family:var(--m);font-size:12px;line-height:1.55;max-height:calc(100vh - 290px);min-height:240px;overflow:auto}
@media (max-width:1023px){.logs{max-height:calc(100dvh - 360px)}}
.ll{display:grid;grid-template-columns:auto auto 1fr;gap:10px;padding:3px 12px;border-bottom:1px solid color-mix(in srgb,var(--bd) 50%,transparent)}
.ll:hover{background:var(--sf2)}
.ll .lt{color:var(--tx3);white-space:nowrap}
.ll .lv{font-weight:700;min-width:44px}
.ll .tx{color:var(--tx2);white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}
.lv-ERROR{color:var(--rd)}.lv-WARN{color:var(--or)}.lv-INFO{color:var(--ac)}.lv-DEBUG,.lv-TRACE{color:var(--tx3)}
.ll.e .tx{color:var(--rd)}
@media (max-width:640px){.ll{grid-template-columns:auto 1fr}.ll .lt{display:none}}

/* ── Misc ──────────────────────────────────────── */
.chart{position:relative;height:220px}
@media (max-width:640px){.chart{height:190px}}
.skel{border-radius:var(--r-lg);background:linear-gradient(90deg,var(--sf) 25%,var(--sf2) 50%,var(--sf) 75%);background-size:400% 100%;animation:sh 1.4s infinite;border:1px solid var(--bd)}
@keyframes sh{0%{background-position:100% 0}100%{background-position:0 0}}
.spin{width:18px;height:18px;border:2px solid var(--bd2);border-top-color:var(--ac);border-radius:50%;animation:rot .7s linear infinite}
@keyframes rot{to{transform:rotate(360deg)}}
.center{display:flex;align-items:center;justify-content:center;min-height:60vh;flex-direction:column;gap:14px;color:var(--tx3)}
.chips{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;margin:-2px -14px 14px;padding:2px 14px}
.chips::-webkit-scrollbar{display:none}
@media (min-width:1024px){.chips{margin:0 0 16px;padding:0;flex-wrap:wrap}}
.chip{display:inline-flex;align-items:center;gap:6px;min-height:34px;padding:0 13px;border-radius:999px;background:var(--sf);border:1px solid var(--bd);font-size:12.5px;font-weight:600;color:var(--tx2);white-space:nowrap}
.chip:hover{border-color:var(--bd2);color:var(--tx)}
.ruleg{display:grid;grid-template-columns:1.1fr 1fr 1fr 110px auto;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bd)}
.ruleg.hd{font-size:12px;color:var(--tx3);font-weight:600;padding-top:0}
@media (max-width:900px){.ruleg{grid-template-columns:1fr 1fr}.ruleg.hd{display:none}.ruleg>:last-child{justify-self:end}}
details.card>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:8px;font-size:14px;font-weight:650;min-height:28px}
details.card>summary::-webkit-details-marker{display:none}
details.card>summary svg.i{transition:transform .15s;color:var(--tx3)}
details.card[open]>summary svg.i{transform:rotate(90deg)}
details.card[open]>summary{margin-bottom:14px}
.attr{font-size:11.5px;color:var(--tx3);text-align:center;padding:14px 0 0}
.peer{display:flex;align-items:center;gap:10px;padding:8px 0;border-top:1px solid var(--bd);font-size:13px}
.peer:first-child{border-top:0}
"""
)

# Kept for modules that still import the old name.
APP_CSS = CSS
