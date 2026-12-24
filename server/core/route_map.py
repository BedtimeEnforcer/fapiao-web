"""两种离线 HTML 行程单共用的地图组件，复用内嵌 ECharts 与站点坐标。"""

PANEL = r"""
<section class="panel map-panel no-print" aria-label="行程地图">
  <div class="atlas">
    <div id="map" aria-label="可拖动、缩放的行程路线图"></div>
    <div class="atlas-names" aria-hidden="true" hidden></div>
    <div class="atlas-head">
      <h2><svg viewBox="0 0 40 40" width="34" height="34" aria-hidden="true">
        <circle cx="20" cy="20" r="16" fill="none" stroke="#6498af"/>
        <path d="M20 1v6m0 26v6M1 20h6m26 0h6" stroke="#a1d2e2"/>
        <path d="M20 7l6 19-6-4-6 4z" fill="#b9efff"/><path d="M20 7v15l6 4z" fill="#4ac6ea"/>
      </svg>行程地图</h2>
      <div>
        <button id="btn-label" aria-pressed="false">站名</button>
        <button id="btn-fit" aria-pressed="false">聚焦路线</button>
        <button id="btn-reset" aria-label="重置全国视图" title="重置全国视图">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 8"/></svg>
        </button>
      </div>
    </div>
    __MAP_LEGEND__
  </div>
  <div class="atlas-side">
    <div class="atlas-summary">
      <strong id="atlas-distance" title="累计直线里程"></strong> km
      <div class="atlas-meter"><i></i></div>
    </div>
    <div id="atlas-list" aria-label="选择行程段"></div>
    <svg class="atlas-landscape" viewBox="0 0 360 202" fill="none" aria-hidden="true">
      <defs>
        <radialGradient id="dawn"><stop stop-color="#ffbf76" stop-opacity=".38"/><stop offset="1" stop-color="#fa9847" stop-opacity="0"/></radialGradient>
        <linearGradient id="ridge" x2="0" y2="1"><stop stop-color="#407498"/><stop offset="1" stop-color="#10243a"/></linearGradient>
        <pattern id="spans" width="52" height="60" patternUnits="userSpaceOnUse">
          <path d="M0 0H52V5Q31 5 30 27V59H22V27Q21 5 0 5" fill="#091829"/>
        </pattern>
      </defs>
      <circle cx="244" cy="104" r="110" fill="url(#dawn)"/>
      <circle cx="244" cy="104" r="29" fill="#ffd3a0"/>
      <path d="M0 108L45 85 63 92 110 56 134 79 148 74 174 93 189 92 242 115 293 87 314 93 360 62V202H0" fill="url(#ridge)"/>
      <path d="M70 87l40-31 24 23 14-5 13 10-13-6-12 7-10-7-1 6-15-20-11 18 2-10z" fill="#a4cfdf" opacity=".55"/>
      <path d="M0 49Q25 59 58 92L102 101 128 120 158 103 219 132 260 119 285 104 295 109 338 84 360 79V202H0" fill="#1b405c"/>
      <path d="M0 75L44 105 73 111 124 134 161 129 214 148 288 126 360 90V202H0" fill="#15324c"/>
      <g class="atlas-flight">
        <path d="M0 79Q155 45 250 44" stroke="#fff2d3" opacity=".5"/>
        <path d="M238 44l-9-9 5-1 13 8 17-3-20-18 7-1 27 16q24-3 25 1t-54 11z" fill="#ffd8a2"/>
      </g>
      <g class="atlas-train" transform="translate(0 128)">
        <path fill="url(#spans)" d="M0 0H360V57H0z"/>
        <path stroke="#678ea6" stroke-width="2" d="M0 0H360"/>
        <path d="M0-14H202Q220-14 235-6L238-3H0" fill="#daedf5"/>
        <path d="M0-10H220L229-6H0" fill="#1f546e"/>
        <path d="M0-8H202" stroke="#ffce87" stroke-width="2" stroke-dasharray="5 2"/>
        <path stroke="#142b43" d="M44-14V-3M120-14V-3"/>
      </g>
      <path d="M0 122Q61 127 123 174L170 167 203 177 261 166 314 139 360 130V202H0" fill="#102337"/>
      <path d="M0 144L48 153 91 174 168 187 207 184 236 187 360 146V202H0" fill="#0d1d30"/>
    </svg>
    <div id="cruise">
      <span id="atlas-index"></span>
      <button id="btn-prev" aria-label="上一段"><svg viewBox="0 0 20 20"><path d="M5 4h2v12H5zm11 0v12l-9-6z"/></svg></button>
      <button id="btn-flow" title="__CRUISE__" aria-label="暂停巡航">
        <svg viewBox="0 0 20 20"><path d="M5 3h3.5v14H5zm6.5 0H15v14h-3.5z"/></svg>
        <svg viewBox="0 0 20 20"><path d="M5 3v14l12-7z"/></svg>
      </button>
      <button id="btn-next" aria-label="下一段"><svg viewBox="0 0 20 20"><path d="M13 4h2v12h-2zM4 4v12l9-6z"/></svg></button>
    </div>
  </div>
</section>
"""

CSS = r"""
.map-panel{
  --rail:#53e3ec;--air:#ffbb71;--rule:#a4c9ee22;--muted:#96afc6;
  display:grid;grid-template-columns:minmax(0,1fr) clamp(302px,24vw,368px);
  margin:18px 0 0;padding:0;overflow:hidden;color:#eff9ff;isolation:isolate;
  background:#0b1929;border-color:#37516b;font-variant-numeric:tabular-nums;
}
.atlas{position:relative;height:clamp(545px,46vw,690px);overflow:hidden;
  background:radial-gradient(ellipse at 63% 42%,#133959,transparent 69%),
    linear-gradient(135deg,#0d2134,#081422 80%)}
.atlas::before,.atlas::after,#map,.atlas-names{position:absolute;inset:0}
.atlas::before{content:"";background-image:linear-gradient(#89bde40a 1px,transparent 1px),
  linear-gradient(90deg,#89bde40a 1px,transparent 1px),radial-gradient(#88c5eb45 1px,transparent 1.4px);
  background-size:56px 56px;background-position:center,center,calc(50% + 28px) calc(50% + 28px)}
.atlas::after{content:"";pointer-events:none;background:linear-gradient(#07152388,transparent 15%,transparent 85%,#07152366)}
.atlas-head,.map-cap,.atlas-names{position:absolute;z-index:1;pointer-events:none}
.atlas-head{inset:20px 20px auto;display:flex;align-items:center;justify-content:space-between}
.atlas-head h2{font-size:18px;letter-spacing:1.5px;text-shadow:0 1px 4px #001}
.atlas-head h2::before{display:none}
.atlas-head>div,#cruise{display:flex;gap:7px;align-items:center;pointer-events:auto}
.map-panel button{color:#c3d7e8;font:inherit;cursor:pointer;border:none;background:none}
.map-panel button:focus-visible{outline:2px solid var(--rail);outline-offset:-2px}
.atlas-head button,#cruise button{display:grid;place-items:center;font-size:12px;
  border:1px solid #b6dfff33;background:#0b1a2adc;border-radius:8px;height:32px;min-width:32px;padding:0 11px}
.atlas-head #btn-reset{padding:0}
.atlas-head [aria-pressed=true]{background:#14394a;border-color:#4db9c572;color:#9eeff0}
.atlas-head button:hover,#cruise button:hover{border-color:#9eeff0;color:white}
.map-cap{bottom:18px;left:22px;display:flex;gap:18px;color:#c5ddeb;font-size:12px}
.map-cap span{display:inline-flex;gap:6px;align-items:center}
.map-cap span::before{content:"";width:22px;border-top:2px solid var(--rail)}
.map-cap .cap-air::before{border-color:var(--air)}
.map-cap .off{opacity:.48}
.atlas-names span{position:absolute;font-size:12px;color:#e5f4ff;font-weight:600;
  line-height:22px;padding:0 3px;white-space:nowrap;text-shadow:0 1px 3px #031326,0 0 6px #031326;
  -webkit-text-stroke:3px #0b2036;paint-order:stroke fill}
.atlas-names .active{color:var(--tone);z-index:1}
.atlas-side{min-width:0;position:relative;display:flex;flex-direction:column;border-left:1px solid var(--rule);
  background:linear-gradient(150deg,#142a3e,#0d1d30 56%)}
.atlas-summary{padding:16px 24px 18px;color:var(--muted);font-size:14px}
.atlas-summary strong{display:inline-block;font:600 38px/1.45 "Segoe UI",sans-serif;color:#f3fbff;letter-spacing:-1.2px;margin-right:4px}
.atlas-meter{height:4px;border-radius:3px;background:var(--air);overflow:hidden;margin-top:8px}
.atlas-meter i{display:block;background:var(--rail);height:100%}
.atlas-landscape{display:none}
@media(min-width:1001px){
  .atlas-side[data-short=true] .atlas-landscape{display:block;width:100%;max-height:calc(100% - 205px - var(--legs)*69px)}
  .atlas-side[data-mode=air] .atlas-train,.atlas-side[data-mode=train] .atlas-flight{display:none}
}
#atlas-list{position:relative;flex:1 1 0;height:0;overflow:auto;padding:0 12px;scrollbar-width:thin;scrollbar-color:#39546c transparent}
#atlas-list button{display:flex;gap:12px;align-items:center;text-align:left;width:100%;padding:13px 12px;
  border:1px solid transparent;border-radius:11px;--tone:var(--rail)}
#atlas-list button[data-mode=air]{--tone:var(--air)}
#atlas-list button:hover{background:#91c5ec0d}
#atlas-list [aria-current=true]{background:color-mix(in srgb,var(--tone) 10%,transparent);
  border-color:color-mix(in srgb,var(--tone) 32%,transparent)}
#atlas-list .leg-icon{display:grid;place-items:center;width:31px;height:31px;border-radius:50%;flex:none;
  color:var(--tone);background:color-mix(in srgb,var(--tone) 9%,transparent)}
.leg-copy{min-width:0;flex:1}
.leg-copy b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px;font-weight:600;color:#e4effb}
.leg-copy i{color:var(--tone);font-style:normal;margin:0 8px}
.leg-copy small{display:flex;gap:9px;color:var(--muted);font-size:12px;margin-top:6px}
.leg-copy small span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.leg-copy em{font-style:normal;white-space:nowrap;margin-left:auto}
#cruise{border-top:1px solid var(--rule);padding:14px 22px;gap:9px}
#cruise button{padding:0;border-radius:50%;border:none;background:transparent}
#cruise button:hover{background:#253f54}
#cruise svg{width:18px;height:18px;fill:currentColor}
#cruise #btn-flow{width:38px;height:38px;background:#cbf6f8;color:#0e2b3d}
#btn-flow[aria-pressed=true] svg:last-child,#btn-flow[aria-pressed=false] svg:first-child{display:none}
#atlas-index{margin-right:auto;color:#b3cadb;font-size:12px}
@media(max-width:1000px){
  .map-panel{grid-template-columns:minmax(0,1fr)}
  .atlas{height:clamp(365px,76vw,610px)}
  .atlas-side{border:0;border-top:1px solid var(--rule);display:grid;grid-template-columns:1fr auto}
  .atlas-summary{padding:14px 18px;font-size:12px}
  .atlas-summary strong{font-size:24px}
  .atlas-meter{display:none}
  #cruise{grid-area:1/2;border:0;padding:10px 14px;gap:4px}
  #atlas-list{grid-column:1/-1;display:flex;height:auto;padding-bottom:10px}
  #atlas-list button{min-width:240px;max-width:285px}
}
@media(max-width:560px){
  .atlas-head{inset:10px 10px auto}
  .atlas-head h2{font-size:14px;letter-spacing:0;gap:4px}
  .atlas-head h2 svg{width:23px}
  .atlas-head>div{gap:4px}
  .atlas-head button{padding:0 7px}
  .map-cap{font-size:11px;bottom:10px;left:12px}
  .atlas-names span{font-size:11px;padding:0 3px}
  #atlas-index{font-size:11px}
}
"""

JS = r"""
const mapChart = echarts.init($('#map'), null, {renderer:'canvas'});
(function(){
  const geo = __GEOJSON__;
  echarts.registerMap('china_full',geo);
  const legs = P.journey || [];
  const air = s => s.mode === 'air';
  const tone = s => air(s) ? '#ffbb71' : '#53e3ec';
  const esc = value => echarts.format.encodeHTML(String(value ?? ''));
  const distance = km => fmt(km,km > 0 && km < 1 ? 1 : 0);
  const total = legs.reduce((sum,s)=>sum+s.km,0);
  const rail = legs.reduce((sum,s)=>sum+(air(s)?0:s.km),0);
  $('#atlas-distance').textContent = distance(total);
  $('.atlas-meter i').style.width = (total ? rail/total*100 : 0) + '%';
  $('.atlas-meter').title = '铁路 ' + distance(rail) + ' km · 航空 ' + distance(total-rail) + ' km';
  const list = $('#atlas-list');
  const side=$('.atlas-side');
  side.dataset.short=String(legs.length<=4);
  side.style.setProperty('--legs',legs.length);
  const icons = {
    train:'<rect x="5" y="3" width="14" height="15" rx="4"/><path d="M5 11h14M9 14v.5m6-.5v.5M9 18l-3 3m9-3 3 3M9 6h6"/>',
    air:'<path d="m4 13-2-2 8-2 1-6q1-3 2 0l1 6 8 2-1 2-7-1-1 6 3 2v1l-4-1-4 1v-1l3-2-1-6z" fill="currentColor" transform="rotate(38 12 12)"/>'
  };
  list.innerHTML = legs.map(s=>`
    <button data-mode="${air(s)?'air':'train'}" title="${esc([s.date,s.train,s.a+' → '+s.b].filter(Boolean).join(' · '))}">
      <span class="leg-icon"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${air(s)?icons.air:icons.train}</svg></span>
      <span class="leg-copy"><b>${esc(s.a)}<i>→</i>${esc(s.b)}</b>
        <small><span>${esc(s.date || '日期待补')}　${esc(s.train)}</span><em>${distance(s.km)} km</em></small>
      </span>
    </button>`).join('');
  if (!legs.length) {
    list.textContent='本次没有可以定位的行程';
    $('#cruise').style.display='none';
    $('#btn-fit').disabled=true;
  }

  // 往返使用同一侧弧线，航空和铁路分开聚合，避免相同端点掩盖交通方式。
  // 让长航线向北拱起。反向出行仍沿同一条弧线，短途收小弧高。
  function bend(s){
    const [[x,y],[u,v]]=s.c;
    const direction = u===x ? Math.sign(v-y) : Math.sign(u-x);
    return direction * (air(s) ? .24 : .12) * Math.min(1,.48+s.km/1350);
  }
  const routes = new Map();
  for(const s of legs){
    const key=JSON.stringify([s.mode,...[s.a,s.b].sort()]);
    if (!routes.has(key)) routes.set(key,{...s,count:0});
    routes.get(key).count++;
  }
  const lines = [...routes.values()].map(s=>({
    coords:s.c,name:s.a+' ↔ '+s.b,value:s.count,
    lineStyle:{curveness:bend(s),color:tone(s),shadowColor:tone(s),shadowBlur:2,
      opacity:.82,width:(air(s) ? .85 :1.05)+Math.min(.55,Math.log2(s.count)*.2),cap:'round'}
  }));
  const lights=__LIGHTS__;
  const points = P.stations.map(s=>({
    name:s.name,value:[s.lon,s.lat,s.count],symbolSize:4+Math.min(3,Math.sqrt(s.count))
  }));
  const baseGeo = {
    map:'china_full',roam:true,zoom:1,layoutCenter:['50%','51%'],layoutSize:'93%',
    scaleLimit:{min:.75,max:16},selectedMode:false,
    itemStyle:{areaColor:'#193650',borderColor:'#375874',borderWidth:.7},
    emphasis:{itemStyle:{areaColor:'#295570',borderColor:'#80b9d2'},label:{show:false}},
    regions:[{name:__DASH_NAME_JSON__,itemStyle:{areaColor:'#78a4bf',borderColor:'#78a4bf',borderWidth:.5}}],
    tooltip:{show:false}
  };
  const tracks=['__CRUISE_A__','__CRUISE_B__'];
  const layer = (name,type,z,data,opts={})=>({
    name,type,coordinateSystem:'geo',z,progressive:0,data,...opts
  });
  const option = {
    animation:false,animationDurationUpdate:0,geo:baseGeo,
    tooltip:{trigger:'item',confine:true,backgroundColor:'#081725f5',borderColor:'#476781',
      textStyle:{color:'#ebf6ff',fontSize:12},formatter:p=>{
        if(!p.seriesType) return '';
        return esc(p.name)+'<br>'+(p.seriesType==='lines' ? '乘坐 '+p.value : '到访 '+p.value[2])+' 次';
      }},
    series:[
      layer('底图纹理','scatter',1,lights,{silent:true,large:true,symbolSize:1.35,
        itemStyle:{color:'#91d1ed',opacity:.14}}),
      layer('线路','lines',2,lines),
      layer('站点','scatter',4,points,{itemStyle:{color:'#f3fbff',borderColor:'#163c58',borderWidth:1.2,opacity:1}}),
      layer('当前行程','lines',3,[],{silent:true}),
      layer('起终点','scatter',5,[],{silent:true,symbolSize:8}),
      ...tracks.map(name=>layer(name,'lines',6,[],{silent:true,zlevel:1,lineStyle:{opacity:0},
        effect:{show:false,trailLength:0,loop:false}}))
    ]
  };
  mapChart.setOption(option);

  let current=0, timer, flip=0, focused=false;
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  let playing=!motion.matches && legs.length>0;
  const names=$('.atlas-names');
  const pixel=coord=>mapChart.convertToPixel({geoIndex:0},coord);
  // 先放当前段的两端，再按到访次数摆放其余站名，缩放后重新计算可用位置。
  const labels = P.stations.map(s=>{
    const node=document.createElement('span');
    node.textContent=s.name;
    names.append(node);
    return {node,coord:[s.lon,s.lat],name:s.name};
  });
  function placeNames(){
    if(names.hidden) return;
    const s=legs[current], w=mapChart.getWidth(), h=mapChart.getHeight();
    const active=name=>s && (name===s.a || name===s.b);
    const ordered=labels.filter(l=>active(l.name)).concat(labels.filter(l=>!active(l.name)));
    const bounds=ordered.map(l=>({...l,pt:pixel(l.coord),width:l.node.offsetWidth}));
    const used=bounds.map(({pt:[x,y]})=>[x-6,y-6,x+6,y+6]);
    for(const {node,pt:[x,y],width,name} of bounds){
      node.style.visibility='hidden';
      if(x<0||y<0||x>w||y>h) continue;
      const offsets=[[10,-11],[-width-10,-11],[-width/2,-32],[-width/2,10],[8,-30],[-width-8,8]];
      for(const [dx,dy] of offsets){
        const a=Math.round(x+dx),b=Math.round(y+dy),c=a+width,d=b+22;
        if(a<5||c>w-5||b<50||d>h-36||used.some(([l,t,r,u])=>a<r+2&&b<u+2&&c>l-2&&d>t-2)) continue;
        used.push([a,b,c,d]);
        node.style.transform='translate('+a+'px,'+b+'px)';
        node.style.visibility='visible';
        node.classList.toggle('active',!!active(name));
        if(s) node.style.setProperty('--tone',tone(s));
        break;
      }
    }
  }
  function select(index,follow=true){
    if(!legs.length){placeNames();return;}
    clearTimeout(timer);
    list.children[current].removeAttribute('aria-current');
    current=(index+legs.length)%legs.length;
    const s=legs[current], row=list.children[current];
    side.dataset.mode=s.mode;
    row.setAttribute('aria-current','true');
    if(follow && !(playing && list.matches(':hover'))){
      if(row.offsetTop<list.scrollTop || row.offsetTop+row.offsetHeight>list.scrollTop+list.clientHeight)
        list.scrollTop=row.offsetTop;
      if(row.offsetLeft<list.scrollLeft || row.offsetLeft+row.offsetWidth>list.scrollLeft+list.clientWidth)
        list.scrollLeft=row.offsetLeft;
    }
    $('#atlas-index').textContent=(playing?'巡航':'选中')+'  '+(current+1)+' / '+legs.length;
    const play=$('#btn-flow');
    play.setAttribute('aria-pressed',String(playing));
    play.title=playing?'暂停巡航':'播放巡航';
    play.setAttribute('aria-label',play.title);
    const period=Math.min(5,3+s.km/1000), color=tone(s);
    const line={coords:s.c,lineStyle:{color:air(s)?'#ffe1a6':'#bbfcff',curveness:bend(s),width:air(s)?1.35:1.55,opacity:1,
      shadowBlur:4,shadowColor:color,cap:'round'}};
    flip^=1;
    const moving=playing && !document.hidden;
    mapChart.setOption({series:[
      {name:'当前行程',data:[line]},
      {name:'起终点',data:s.c,itemStyle:{color:'#fff',borderColor:color,borderWidth:1.5,shadowBlur:7,shadowColor:color,opacity:1}},
      {name:tracks[flip^1],data:[],effect:{show:false}},
      {name:tracks[flip],data:moving?[{coords:s.c}]:[],lineStyle:{curveness:bend(s)},
       effect:{show:moving,period,symbol:'image://'+((P.markers && P.markers[s.mode])||P.trainMarker),symbolSize:air(s)?[17,21]:[7,21]}}
    ]});
    placeNames();
    if(moving) timer=setTimeout(()=>select(current+1),period*1000+320);
  }
  const step=i=>{playing=false;select(i);};
  Array.from(list.children).forEach((row,i)=>row.onclick=()=>step(i));
  $('#btn-prev').onclick=()=>step(current-1);
  $('#btn-next').onclick=()=>step(current+1);
  $('#btn-flow').onclick=()=>{playing=!playing;select(current);};
  $('#btn-label').onclick=function(){
    names.hidden=!names.hidden;
    this.setAttribute('aria-pressed',String(!names.hidden));
    placeNames();
  };
  function frame(fit){
    focused=fit;
    $('#btn-fit').setAttribute('aria-pressed',String(fit));
    mapChart.setOption({geo:{center:null,zoom:1}});
    if(fit){
      const coords=legs.flatMap(s=>s.c);
      const range=i=>{const v=coords.map(p=>p[i]);return [Math.min(...v),Math.max(...v)];};
      const [west,east]=range(0), [south,north]=range(1);
      const a=pixel([west,north]),b=pixel([east,south]);
      const zoom=Math.min(16,mapChart.getWidth()*.66/Math.max(1,b[0]-a[0]),
                          mapChart.getHeight()*.62/Math.max(1,b[1]-a[1]));
      mapChart.setOption({geo:{center:[(east+west)/2,(south+north)/2],zoom}});
    }
    placeNames();
  }
  $('#btn-fit').onclick=()=>frame(!focused);
  $('#btn-reset').onclick=()=>frame(false);
  let labelFrame;
  mapChart.on('georoam',()=>{
    focused=false;
    $('#btn-fit').setAttribute('aria-pressed','false');
    cancelAnimationFrame(labelFrame);
    labelFrame=requestAnimationFrame(placeNames);
  });
  window.addEventListener('resize',()=>focused?frame(true):placeNames());
  motion.addEventListener('change',()=>{if(motion.matches) step(current);});
  document.addEventListener('visibilitychange',()=>select(current,false));
  select(0);
})();
"""
