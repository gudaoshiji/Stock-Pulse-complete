import {align,displayTime,eventMarkers} from './events.js';
import {api} from './api.js';

const $ = id => document.getElementById(id);
const value = (n, digits=2) => n == null ? '—' : n.toFixed(digits);
const percent = n => n == null ? '—' : (n>0?'+':'')+value(n)+'%';
const compact = n => n==null?'—':n>=1e8?value(n/1e8)+'亿':n>=1e4?value(n/1e4)+'万':String(n);
const colors = {ma5:'#ffcb6b',ma10:'#72cfff',ma20:'#cd9aff',ma60:'#f4945f',dif:'#72cfff',dea:'#ffcb6b'};
let chart, bars=[], active, controller, data, candle, volume, histogram, lines;
let days=125,period='day',periodSeq=0;
const labels={day:'交易日',week:'周',month:'月'};
let feed=null, events=[], markers, focus=-1, activeItem=null;
Object.assign(colors,{boll_upper:'#daa569',boll_mid:'#93b8eb',boll_lower:'#daa569',rsi14:'#d6a3ff',volume_ma5:'#ffcb6b',volume_ma10:'#72cfff'});
const group = k=>k.startsWith('ma')?'ma':k.startsWith('boll')?'boll':k.startsWith('volume')?'volume':k==='rsi14'?'rsi':'macd';
const enabled = key => document.querySelector('[data-layer="'+key+'"]').getAttribute('aria-pressed')==='true';
function text(tag, content, color){
  const n=document.createElement(tag);
  n.textContent=content;
  if(color)n.style.color=color;
  return n;
}
function summary() {
  const b=bars.at(-1);
  $('daily-name').textContent=data.name;
  $('daily-price').textContent=value(b.close);
  $('daily-change').textContent=b.change==null?'—':(b.change>0?'+':'')+value(b.change)+'  '+percent(b.change_pct);
  $('daily-change').className=b.change>0?'up':b.change<0?'down':'';
  const fields=[['开盘',value(b.open)],['最高',value(b.high)],['最低',value(b.low)],['前收',value(b.prev_close)],
    ['成交量 / 股',compact(b.volume)],['成交额 / 元',compact(b.amount)],['振幅',b.amplitude==null?'—':value(b.amplitude)+'%'],['换手率',b.turnover==null?'—':value(b.turnover)+'%']];
  $('daily-metrics').replaceChildren(...fields.map(([k,v])=>{
    const f=document.createElement('div');f.append(text('dt',k),text('dd',v));return f;
  }));
  const label={network:'真实日线',cache:'真实日线 · 本地缓存',stale:'更新失败 · 旧缓存'}[data.status];
  const source=$('daily-source');
  source.replaceChildren(text('span',[data.source,label,data.adjustment].join(' · ')),text('span','收盘 '+b.date),
    text('span','获取 '+data.fetched_at.slice(5,16).replace('T',' ')+' 北京时间'));
  $('daily-source').className=data.status==='stale'?'warning':'';
}
function legend(b) {
  const ohlc=text('div',[b.date,'开 '+value(b.open),'高 '+value(b.high),'低 '+value(b.low),'收 '+value(b.close),percent(b.change_pct),'量 '+compact(b.volume)+'股'].join('   '));
  ohlc.append(text('span','   V5 '+compact(b.volume_ma5)+'   V10 '+compact(b.volume_ma10)));
  const indicators=text('div','');
  for(const [key,color] of Object.entries(colors)) {
    if(group(key)==='volume'||!enabled(group(key)))continue;
    indicators.append(text('span',key.replace('boll_upper','上轨').replace('boll_mid','中轨').replace('boll_lower','下轨').toUpperCase()+' '+value(b[key]),color));
  }
  if(enabled('macd'))indicators.append(text('span','MACD '+value(b.macd)));
  $('daily-readout').replaceChildren(ohlc,indicators);
}
function range(n) {
  days=n;focus=-1;activeItem=null;renderEvents();if(chart)legend(bars.at(-1));
  for(const button of document.querySelectorAll('[data-days]'))button.setAttribute('aria-pressed',String(+button.dataset.days===n));
  if(!chart)return;
  const start=data.bars[Math.max(0,data.bars.length-(n||data.bars.length))].date;
  const from=bars.findIndex(b=>b.date>=start);
  chart.timeScale().setVisibleLogicalRange({from:Math.max(-.5,Math.min(from,bars.length-4)-.5),to:bars.length+2});
}
function draw() {
  const L=window.LightweightCharts;
  if(!L)throw new Error('本地图表库加载失败');
  const node=$('daily-canvas');
  chart=L.createChart(node,{
    autoSize:true, layout:{background:{type:L.ColorType.Solid,color:'#10141b'},textColor:'#9ba8ba',fontSize:11,
      panes:{separatorColor:'#2a313e',separatorHoverColor:'#59718c',enableResize:false}},
    grid:{vertLines:{color:'#1c222d'},horzLines:{color:'#222935'}},
    rightPriceScale:{borderVisible:false,minimumWidth:64},timeScale:{borderVisible:false,minBarSpacing:.25},
    crosshair:{mode:L.CrosshairMode.Normal},localization:{locale:'zh-CN',dateFormat:'yyyy-MM-dd'},
    handleScroll:{vertTouchDrag:false}
  });
  const quiet={lastValueVisible:false,priceLineVisible:false};
  candle=chart.addSeries(L.CandlestickSeries,{borderVisible:false});
  volume=chart.addSeries(L.HistogramSeries,{...quiet,priceFormat:{type:'volume'},},1);
  histogram=chart.addSeries(L.HistogramSeries,quiet,2);
  lines={};
  for(const [key,color] of Object.entries(colors)){
    const pane=group(key)==='volume'?1:['ma','boll'].includes(group(key))?0:2;
    lines[key]=chart.addSeries(L.LineSeries,{...quiet,color,lineWidth:1,crosshairMarkerVisible:false},pane);
    lines[key].setData(bars.map(b=>b[key]==null?{time:b.date}:{time:b.date,value:b[key]}));
  }
  chart.panes().forEach((p,i)=>p.setStretchFactor([56,20,24][i]));
  candle.setData(bars.map(b=>({...b,time:b.date})));
  markers=L.createSeriesMarkers(candle,[]);
  recolor();
  const byDate=new Map(bars.map(b=>[b.date,b]));
  const barAt=e=>byDate.get(e.time && typeof e.time==='object'?[e.time.year,String(e.time.month).padStart(2,'0'),String(e.time.day).padStart(2,'0')].join('-'):e.time);
  chart.subscribeCrosshairMove(e=>legend(barAt(e)||bars[focus]||bars.at(-1)));
  chart.subscribeClick(e=>{
    const bar=barAt(e);if(!bar)return;
    focus=bars.indexOf(bar);activeItem=null;renderEvents();legend(bar);
  });
  focus=-1;activeItem=null;layers();range(days);
}
export function recolor(){
  $('daily-colors').textContent=$('color-label').textContent;
  if(!chart)return;
  const css=getComputedStyle(document.body);
  const up=css.getPropertyValue('--up').trim(),down=css.getPropertyValue('--down').trim();
  candle.applyOptions({upColor:up,downColor:down,wickUpColor:up,wickDownColor:down});
  volume.setData(bars.map(b=>({time:b.date,value:b.volume,color:(b.close>=b.open?up:down)+'aa'})));
  histogram.setData(bars.map(b=>b.macd==null?{time:b.date}:{time:b.date,value:b.macd,color:b.macd>=0?up:down}));
}
function layers(){
  if(!chart)return;
  for(const [key,line] of Object.entries(lines))line.applyOptions({visible:group(key)==='volume'||enabled(group(key))});
  $('daily-canvas').dataset.sub=enabled('macd')?'MACD 12, 26, 9':'RSI 14';
  histogram.applyOptions({visible:enabled('macd')});
  legend(bars[focus]||bars.at(-1));renderEvents();
}
export function closeDaily(){
  controller?.abort();controller=null;
  chart?.remove();chart=null;active=null;data=null;bars=[];periodSeq++;
  $('comparison').replaceChildren();
  $('export-bars').disabled=true;$('save-stock').disabled=true;
  $('period').value=period='day';$('period-note').hidden=true;
  $('daily').hidden=true;
}
export async function showDaily(s,refresh=false){
  closeDaily();
  active=s;
  const req=controller=new AbortController();
  $('legacy').hidden=true;$('daily').hidden=false;$('daily-panel').hidden=true;
  $('daily-name').textContent=s.company_name||s.stock_code;
  $('daily-code').textContent=(s.exchange==='SSE'?'沪 A':'深 A')+'  '+s.stock_code;
  $('daily-price').textContent='—';$('daily-change').textContent='';$('daily-metrics').replaceChildren();
  $('daily-refresh').disabled=true;
  $('daily-source').className='';$('daily-source').textContent='正在读取真实日线…';
  try{
    const response=await api.daily(s.stock_code,req.signal,refresh);
    if(controller!==req)return;
    if(response.security_id!==s.security_id||!response.bars?.length)throw new Error('日线为空或证券标识不一致');
    data=response;bars=data.bars;
    summary();$('daily-panel').hidden=false;draw();
    $('export-bars').disabled=false;$('save-stock').disabled=false;
    compare(req,refresh);
    document.dispatchEvent(new CustomEvent('pulse-quote',{detail:{...s,company_name:data.name}}));
  }catch(err){
    if(controller!==req)return;
    const msg=err.name==='TimeoutError'?'行情请求超时':err instanceof TypeError?'行情服务无法连接':err.message;
    $('daily-source').className='warning';$('daily-source').textContent=msg+' · 可点击更新日线重试';
  }finally{if(controller===req)$('daily-refresh').disabled=false;}
}
$('daily-refresh').onclick=()=>active&&showDaily(active,true);
$('daily-colors').onclick=()=>$('colors').click();
for(const b of document.querySelectorAll('[data-days]'))b.onclick=()=>range(+b.dataset.days);
for(const b of document.querySelectorAll('[data-layer]'))b.onclick=()=>{
  if(['macd','rsi'].includes(b.dataset.layer)){
    for(const key of ['macd','rsi'])document.querySelector('[data-layer="'+key+'"]').setAttribute('aria-pressed',String(key===b.dataset.layer));
  }else b.setAttribute('aria-pressed',String(!enabled(b.dataset.layer)));
  layers();
};

function locate(event){
  if(!chart||!event)return;
  activeItem=event.item.id;
  focus=event.index;
  if(focus>=0){
    for(const button of document.querySelectorAll('[data-days]'))button.setAttribute('aria-pressed','false');
    const scale=chart.timeScale();
    const r=scale.getVisibleLogicalRange();
    const width=Math.min(bars.length,Math.max(18,Math.min(80,r?r.to-r.from:65)));
    const to=Math.min(bars.length+2,Math.max(width,focus+width/2));
    scale.setVisibleLogicalRange({from:to-width,to});
    legend(bars[focus]);
  }
  renderEvents();
}

function renderEvents(){
  if(!chart||!data)return;
  const same=feed?.identity===data.security_id;
  events=align(same?feed.items:[],data.bars,data.security_id);
  if(period!=='day')events=events.map(e=>{
    const index=e.anchor?bars.findIndex(b=>b.date>=e.anchor):-1;
    return {...e,index,tradingDay:e.anchor,anchor:bars[index]?.date};
  });
  const marks=enabled('events')?eventMarkers(events):[];
  if(enabled('spikes'))for(const b of bars)if(b.volume_spike){
    marks.push({time:b.date,position:'belowBar',shape:'arrowUp',size:.7,color:'#f5b356',text:'量'});
  }
  const chosen=bars[focus];
  if(chosen)marks.push({time:chosen.date,position:'inBar',shape:'circle',size:1,color:'#fafafa'});
  if(window.innerWidth<740||days===0||days>200)for(const m of marks){
    m.text='';m.size=.55;
  }
  markers.setMarkers(marks.sort((a,b)=>a.time.localeCompare(b.time)));
  const panel=$('event-feed');
  const day=$('selected-day');
  const near=chosen?events.filter(e=>e.index>=0&&Math.abs(e.index-focus)<=3)
    .sort((a,b)=>Math.abs(a.index-focus)-Math.abs(b.index-focus)):events;
  day.replaceChildren(text('strong',chosen?chosen.date+' · 前后 3 个'+labels[period]:'巨潮资讯 · '+events.length+' 条'));
  if(chosen){
    const tags=[];
    if(chosen.volume_spike)tags.push('放量 '+value(chosen.volume_ratio)+' 倍');
    for(const [key,label] of [['ma_cross','MA5/20'],['macd_cross','MACD']]){
      if(['golden','death'].includes(chosen[key]))tags.push(label+(chosen[key]==='golden'?' 金叉':' 死叉'));
    }
    if(tags.length)day.append(text('div',tags.join(' · '),'#ffcb6b'));
  }
  if(same&&!feed.loading&&feed.error&&events.length)day.append(text('span',' 更新失败 · 已缓存','#ffca77'));
  if(same&&feed.loading)day.append(text('span',' 正在更新…'));
  panel.replaceChildren();
  if(!near.length)panel.append(text('p',chosen?'附近没有已加载公告，可切回全部日期。':same?(feed.loading?'正在采集公告，行情可独立浏览。':feed.status||'暂无公告。'):'请重新选择证券以同步公告。'));
  for(const e of near){
    const b=text('button','');
    b.className='day-event';b.dataset.id=e.item.id;b.dataset.date=e.anchor||'';
    b.setAttribute('aria-pressed',String(activeItem===e.item.id));
    const title=e.item.title;
    b.append(text('small',displayTime(e.item)),text('strong',title),
      text('small',e.anchor?'关联交易日  '+(e.tradingDay||e.anchor):'暂无可关联日线'));
    if(e.item.id===activeItem){
      const excerpt=e.item.clean_content?.trim().slice(0,90);
      if(excerpt)b.append(text('span',excerpt+(e.item.clean_content.trim().length>90?'…':'')));
    }
    b.onclick=()=>{
      locate(e);
      document.dispatchEvent(new CustomEvent('pulse-detail',{detail:e.item}));
    };
    panel.append(b);
  }
  const selected=panel.querySelector('[aria-pressed=true]');
  if(selected)panel.scrollTop=selected.offsetTop;
  else panel.scrollTop=0;
}
document.addEventListener('pulse-disclosures',({detail})=>{feed=detail;renderEvents();});
document.addEventListener('pulse-focus-event',({detail})=>{
  const e=events.find(x=>x.item.id===detail.id&&x.item.security_id===detail.security_id);
  if(!chart||!e)return;
  locate(e);
  $('market').scrollIntoView({block:'start',behavior:'instant'});
});
$('show-all').onclick=()=>{focus=-1;activeItem=null;renderEvents();legend(bars.at(-1));range(days);};
async function compare(req,refresh){
  const root=$('comparison');
  root.replaceChildren(text('span','正在读取沪深300…'));
  try{
    const result=await api.benchmark(active.stock_code,req.signal,refresh);
    if(req!==controller)return;
    if(result.security_id!==active.security_id||result.benchmark_id!=='INDEX:SSE:000300')throw Error();
    const select=document.createElement('select');
    select.setAttribute('aria-label','收益对比区间');
    for(const n of [5,20,60,120,250])select.add(new Option('近 '+n+' 个交易日',n,false,n===20));
    const line=text('div','');
    function update(){
      const pair=result.returns[select.value];
      if(!pair||pair.end!==bars.at(-1).date){line.textContent='缺少相同起止日的数据';return;}
      line.replaceChildren(text('span',pair.start+' — '+pair.end),
        text('strong',data.name+' '+percent(pair.stock_pct)),text('strong','沪深300 '+percent(pair.index_pct)),
        text('strong','超额 '+(pair.excess_pp>0?'+':'')+value(pair.excess_pp)+' 个百分点'));
    }
    select.onchange=update;update();
    const stale=result.status==='stale'||result.stock_status==='stale'||data.status==='stale';
    root.replaceChildren(text('strong','区间收益'),select,line,
      text('small','不复权 · 腾讯证券 · '+(stale?'含旧缓存':result.status==='cache'?'基准缓存':'基准已更新')+' '+result.fetched_at.slice(5,16).replace('T',' ')));
  }catch{if(req===controller)root.textContent='沪深300暂不可用，个股行情独立显示。';}
}


window.matchMedia('(max-width:739px)').addEventListener('change',renderEvents);
$('period').onchange=async()=>{
  const next=$('period').value,seq=++periodSeq;
  const note=$('period-note');
  note.hidden=false;note.textContent='正在读取所选周期…';
  try{
    const result=next==='day'?data:await api.daily(active.stock_code,controller.signal,false,next);
    if(seq!==periodSeq)return;
    if(!result.bars.length||result.security_id!==data.security_id||result.period!==next||
       result.last_day!==data.last_day||result.bars.at(-1).close!==data.bars.at(-1).close)throw Error();
    chart.remove();chart=null;bars=result.bars;period=next;
    note.hidden=period==='day';
    note.textContent='按'+labels[period]+'汇总至最后可用交易日，首尾可能不满周期。指标按当前周期重算，顶部报价仍为日线。';
    draw();
  }catch{
    if(seq!==periodSeq)return;
    $('period').value=period;note.textContent='所选周期数据不可用或已变化，请更新日线。';
  }
};
$('full-chart').hidden=!document.fullscreenEnabled;
$('full-chart').onclick=async()=>{
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await document.querySelector('.daily-plot').requestFullscreen();
  }catch{$('full-chart').title='当前浏览器未允许全屏';}
};
$('export-bars').onclick=()=>{
  if(!data||!bars.length)return;
  const columns=Object.keys(bars[0]);
  const records=bars.map(b=>[data.security_id,period,'unadjusted','Tencent',data.fetched_at,...columns.map(k=>b[k])].join(','));
  const csv=[['security_id','period','adjustment','source','fetched_at',...columns].join(','),...records].join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
  link.download=active.stock_code+'-'+period+'-'+data.last_day+'.csv';
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
