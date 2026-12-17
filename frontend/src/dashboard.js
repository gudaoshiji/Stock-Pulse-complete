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
const nowText=()=>new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date());
let feed=null, events=[], markers, focus=-1, activeItem=null;
let chartMode='ohlc', comparisonChart, comparisonMarkers, comparisonController, relativeData, relativeSessions=-1, savedRange=null, comparisonSavedRange=null;
let selectedState='list', selectedEvent=null, selectedReview=null, eventRequest;
Object.assign(colors,{boll_upper:'#daa569',boll_mid:'#93b8eb',boll_lower:'#daa569',rsi14:'#d6a3ff',volume_ma5:'#ffcb6b',volume_ma10:'#72cfff'});
const group = k=>k.startsWith('ma')?'ma':k.startsWith('boll')?'boll':k.startsWith('volume')?'volume':k==='rsi14'?'rsi':'macd';
const enabled = key => document.querySelector('[data-layer="'+key+'"]').getAttribute('aria-pressed')==='true';
function text(tag, content, color){
  const n=document.createElement(tag);
  n.textContent=content;
  if(color)n.style.color=color;
  return n;
}
function updateReturnLatest(){
  const button=$('return-latest');
  if(!button)return;
  const scale=chartMode==='relative'?comparisonChart?.timeScale():chart?.timeScale();
  const total=chartMode==='relative'?relativeData?.points.length:bars.length;
  const visible=scale?.getVisibleLogicalRange();
  const historical=visible&&total&&visible.to<total-1.5;
  button.hidden=!(historical||selectedState!=='list'||focus>=0);
}
function summary() {
  const b=bars.at(-1);
  $('daily-name').textContent=data.name;
  $('daily-price').textContent=value(b.close);
  $('daily-price-label').textContent='最新收盘价 '+value(b.close)+' · '+b.date;
  $('daily-change').textContent=b.change==null?'—':(b.change>0?'+':'')+value(b.change)+'  '+percent(b.change_pct);
  $('daily-change').className=b.change>0?'up':b.change<0?'down':'';
  const fields=[['开盘',value(b.open)],['最高',value(b.high)],['最低',value(b.low)],['前收',value(b.prev_close)],
    ['成交量 / 股',compact(b.volume)],['成交额 / 元',compact(b.amount)],['振幅',b.amplitude==null?'—':value(b.amplitude)+'%'],['换手率',b.turnover==null?'—':value(b.turnover)+'%']];
  $('daily-metrics').replaceChildren(...fields.map(([k,v])=>{
    const f=document.createElement('div');f.append(text('dt',k),text('dd',v));return f;
  }));
  const source=$('daily-source');
  source.replaceChildren();
  const stateNote=data.status==='stale'?' · 刷新失败，显示同证券缓存':data.status==='cache'?' · 本地缓存':'';
  const summaryLine=text('span',`真实行情 · ${data.source} · 截至${b.date}收盘 · 不复权${stateNote}`);
  summaryLine.className='source-summary';source.append(summaryLine);
  const details=document.createElement('details');details.className='market-data-details';
  const summary=document.createElement('summary');summary.textContent='数据详情';details.append(summary);
  const detailText=document.createElement('div');detailText.className='market-data-detail-body';
  const fetched=data.fetched_at?data.fetched_at.replace('T',' ').slice(0,19):'未知';
  const label={network:'本次网络获取成功',cache:'使用同证券本地缓存',stale:'刷新失败，使用同证券历史缓存'}[data.status]||'状态未知';
  detailText.append(text('span',label),text('span',`数据获取时间 ${fetched} 北京时间`),text('span',`当前时间 ${nowText()} 北京时间`),text('span','数据口径 未复权日线，成交量单位为股，成交额单位为元'));
  const providerLink=document.createElement('a');providerLink.href='https://gu.qq.com/'+(active.exchange==='SSE'?'sh':'sz')+active.stock_code;
  providerLink.target='_blank';providerLink.rel='noopener noreferrer';providerLink.textContent='腾讯证券原始行情页面 ↗';detailText.append(providerLink);details.append(detailText);source.append(details);
  source.title='正常情况下显示精简来源。数据详情中可查看获取时间、缓存状态、原始来源与数据口径。';
  $('daily-source').className=data.status==='stale'?'warning':'';
}
setInterval(()=>{if(data){const node=$('daily-source').querySelector('.market-data-detail-body span:nth-child(3)');if(node)node.textContent='当前时间 '+nowText()+' 北京时间';}},60000);
function legend(b) {
  const ohlc=text('div',[b.date,'开 '+value(b.open),'高 '+value(b.high),'低 '+value(b.low),'收 '+value(b.close),percent(b.change_pct),'量 '+compact(b.volume)+'股'].join('   '));
  ohlc.append(text('span','   V5 '+compact(b.volume_ma5)+'   V10 '+compact(b.volume_ma10)));
  if(b.volume_spike)ohlc.append(text('strong','   异常放量 '+value(b.volume_ratio)+'×此前20日均量','#ffbf69'));
  const indicators=text('div','');
  for(const [key,color] of Object.entries(colors)) {
    if(group(key)==='volume'||!enabled(group(key)))continue;
    indicators.append(text('span',key.replace('boll_upper','上轨').replace('boll_mid','中轨').replace('boll_lower','下轨').toUpperCase()+' '+value(b[key]),color));
  }
  if(enabled('macd'))indicators.append(text('span','MACD '+value(b.macd)));
  $('daily-readout').replaceChildren(ohlc,indicators);
  if(selectedState!=='list'&&focus>=0){
    const chosen=bars[focus],selected=text('strong',`复盘选中交易日 ${chosen.date} · 收盘价 ${value(chosen.close)}`);
    selected.className='historical-selection';$('daily-readout').prepend(selected);
    if(b.date!==chosen.date){const hover=text('span',`十字光标 ${b.date} · 收盘 ${value(b.close)}`);hover.className='crosshair-selection';$('daily-readout').insertBefore(hover,ohlc);}
  }else if(focus>=0){
    const chosen=bars[focus],selected=text('strong',`图表定位交易日 ${chosen.date} · 收盘价 ${value(chosen.close)}`);
    selected.className='historical-selection';$('daily-readout').prepend(selected);
  }else if(b.date!==bars.at(-1).date){
    const hover=text('strong',`十字光标日期 ${b.date} · 收盘价 ${value(b.close)}`);
    hover.className='historical-selection';$('daily-readout').prepend(hover);
  }
}
function range(n) {
  if(selectedState!=='list'){selectedState='list';selectedEvent=null;selectedReview=null;eventRequest?.abort();savedRange=null;}
  days=n;focus=-1;activeItem=null;renderEvents();if(chart)legend(bars.at(-1));
  for(const button of document.querySelectorAll('[data-days]'))button.setAttribute('aria-pressed',String(+button.dataset.days===n));
  if(!chart)return;
  const start=data.bars[Math.max(0,data.bars.length-(n||data.bars.length))].date;
  const from=bars.findIndex(b=>b.date>=start);
  chart.timeScale().setVisibleLogicalRange({from:Math.max(-.5,Math.min(from,bars.length-4)-.5),to:bars.length+2});
  if(chartMode==='relative')loadComparison(n,false);
}
function draw() {
  const L=window.LightweightCharts;
  if(!L)throw new Error('本地图表库加载失败');
  const node=$('daily-canvas');
  chart=L.createChart(node,{
    autoSize:true,layout:{attributionLogo:false,background:{type:L.ColorType.Solid,color:'#10141b'},textColor:'#9ba8ba',fontSize:11,
      panes:{separatorColor:'#2a313e',separatorHoverColor:'#59718c',enableResize:false}},
    grid:{vertLines:{color:'#1c222d'},horzLines:{color:'#222935'}},
    rightPriceScale:{borderVisible:false,minimumWidth:64},timeScale:{borderVisible:false,minBarSpacing:.25},
    crosshair:{mode:L.CrosshairMode.Normal,horzLine:{labelVisible:false}},localization:{locale:'zh-CN',dateFormat:'yyyy-MM-dd'},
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
  chart.timeScale().subscribeVisibleTimeRangeChange(()=>renderOverlay(bars[focus]?.date));
  chart.timeScale().subscribeVisibleLogicalRangeChange(updateReturnLatest);
  chart.subscribeClick(e=>{
    const bar=barAt(e);if(!bar)return;
    focus=bars.indexOf(bar);activeItem=null;selectedState=bar.volume_spike?'volume':'day';selectedEvent=null;renderEvents();legend(bar);renderOverlay(bar.date);showSelectedDay(bar);
  });
  focus=-1;activeItem=null;layers();range(days);
}
export function recolor(){
  $('daily-colors').textContent=document.body.classList.contains('reverse')?'绿涨红跌':'红涨绿跌';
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
  comparisonController?.abort();eventRequest?.abort();chart?.remove();chart=null;comparisonChart?.remove();comparisonChart=null;comparisonMarkers=null;active=null;data=null;bars=[];periodSeq++;savedRange=null;comparisonSavedRange=null;
  $('comparison').replaceChildren();focus=-1;activeItem=null;events=[];selectedState='list';selectedEvent=null;selectedReview=null;
  $('return-latest').hidden=true;$('daily-readout').replaceChildren();$('event-overlay').replaceChildren();
  $('export-bars').disabled=true;$('save-stock').disabled=true;
  $('period').value=period='day';$('period-note').hidden=true;selectedState='list';selectedEvent=null;selectedReview=null;
  $('daily').hidden=true;
}
export async function showDaily(s,refresh=false){
  closeDaily();
  active=s;
  const req=controller=new AbortController();
  $('real-market-unavailable').hidden=true;$('daily').hidden=false;$('daily-panel').hidden=true;
  $('daily-name').textContent=s.company_name||s.stock_code;
  $('daily-code').textContent=(s.exchange==='SSE'?'沪 A':'深 A')+'  '+s.stock_code;
  $('daily-price').textContent='—';$('daily-change').textContent='';$('daily-metrics').replaceChildren();
  $('daily-refresh').disabled=true;$('daily-refresh').textContent='正在更新…';$('daily-price-label').textContent='正在读取真实日线';
  $('daily-source').className='';$('daily-source').textContent='正在读取真实日线…';
  try{
    const response=await api.daily(s.stock_code,req.signal,refresh);
    if(controller!==req)return;
    if(response.security_id!==s.security_id||!response.bars?.length)throw new Error('日线为空或证券标识不一致');
    data=response;bars=data.bars;
    summary();$('daily-panel').hidden=false;draw();
    $('export-bars').disabled=false;$('save-stock').disabled=false;
    document.dispatchEvent(new CustomEvent('pulse-quote',{detail:{...s,company_name:data.name}}));
  }catch(err){
    if(controller!==req)return;
    const msg=err.name==='TimeoutError'?'行情请求超时':err instanceof TypeError?'无法连接腾讯证券行情服务':'真实行情暂不可用';
    $('daily-price-label').textContent='暂无可用真实行情';$('daily-source').className='warning';
    $('daily-source').replaceChildren(text('span','腾讯证券请求失败'),text('span','当前证券没有可用历史缓存'),text('span',msg));
    $('daily-panel').hidden=true;$('daily-price').textContent='—';$('daily-change').textContent='';$('daily-metrics').replaceChildren();
  }finally{if(controller===req){$('daily-refresh').disabled=false;$('daily-refresh').textContent=data?.status==='stale'?'重试刷新':'更新日线';}}
}
$('daily-refresh').onclick=()=>active&&showDaily(active,true);
$('daily-colors').onclick=()=>{document.body.classList.toggle('reverse');$('daily-colors').textContent=document.body.classList.contains('reverse')?'绿涨红跌':'红涨绿跌';recolor();};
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
  if(chartMode!=='ohlc')setChartMode('ohlc');
  if(savedRange&&chart){try{chart.timeScale().setVisibleLogicalRange(savedRange);}catch{}}
  focus=event.index;
  if(focus>=0){
    for(const button of document.querySelectorAll('[data-days]'))button.setAttribute('aria-pressed','false');
    const scale=chart.timeScale();
    const r=scale.getVisibleLogicalRange();
    const width=Math.min(bars.length,Math.max(18,Math.min(80,r?r.to-r.from:65)));
    const to=Math.min(bars.length+2,Math.max(width,focus+width/2));
    scale.setVisibleLogicalRange({from:to-width,to});
    legend(bars[focus]);
    renderOverlay(bars[focus].date);
  }
  updateReturnLatest();
  renderEvents();
}

function renderEvents(){
  if(!chart||!data)return;
  if(selectedState==='list'){$('side-title').textContent='公司公告';$('show-all').hidden=true;}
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
  day.hidden=selectedState==='event';
  document.querySelector('.day-events .side-note').hidden=selectedState==='event';
  if(selectedState==='event'&&selectedEvent){renderEventReview();return;}
  if(['day','volume'].includes(selectedState)&&bars[focus]){renderDayReview(bars[focus]);return;}
  if(!near.length)panel.append(text('p',chosen?'附近没有已加载公告，可切回全部日期。':same?(feed.loading?'正在采集公告，行情可独立浏览。':feed.status||'暂无公告。'):'请重新选择证券以同步公告。'));
  for(const e of near){
    const b=text('button','');
    b.className='day-event';b.dataset.id=e.item.id;b.dataset.date=e.anchor||'';
    b.setAttribute('aria-pressed',String(activeItem===e.item.id));
    const title=e.item.title;
    b.append(text('small',displayTime(e.item)+' · '+eventCategory(e.item)),text('strong',title),
      text('small',e.anchor?'关联交易日  '+(e.tradingDay||e.anchor):'暂无可关联日线'));
    if(e.item.id===activeItem){
      const excerpt=e.item.clean_content?.trim().slice(0,90);
      if(excerpt)b.append(text('span',excerpt+(e.item.clean_content.trim().length>90?'…':'')));
    }
    b.onclick=()=>{
      selectEvent(e);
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
$('show-all').onclick=()=>{
  selectedState='list';selectedEvent=null;selectedReview=null;activeItem=null;eventRequest?.abort();
  renderEvents();legend(bars[focus]||bars.at(-1));
  if(savedRange&&chart){try{chart.timeScale().setVisibleLogicalRange(savedRange);}catch{range(days);}}
  savedRange=null;renderOverlay(null);
};
function returnLatest(){
  focus=-1;activeItem=null;selectedState='list';selectedEvent=null;selectedReview=null;
  eventRequest?.abort();eventRequest=null;savedRange=null;comparisonMarkers?.setMarkers([]);
  if(chartMode==='relative'&&comparisonChart)comparisonChart.timeScale().fitContent();
  else if(chart)range(days);
  renderEvents();legend(bars.at(-1));renderOverlay(null);updateReturnLatest();
}
$('return-latest').onclick=returnLatest;
function eventCategory(item){
  const s=(item.title+' '+(item.clean_content||'').slice(0,1200)).replace(/\s/g,'');
  const rules=[
    ['分红派息',/权益分派|利润分配|分红|派息|股权登记日|除权除息/],
    ['股份回购',/回购股份|股份回购|回购公司股份/],['股东增持',/股东增持|增持股份/],
    ['股东减持',/股东减持|减持股份/],['并购重组',/并购重组|重大资产重组|收购.*股权/],
    ['重大合同',/重大合同|签订.*合同|中标.*项目/],['业绩报告',/年度报告|半年度报告|季度报告|业绩预告|业绩快报|业绩说明会/],
    ['风险提示',/风险提示|风险警示|可能被实施/],['澄清公告',/澄清公告|媒体报道.*澄清/]
  ];
  return rules.find(([,pattern])=>pattern.test(s))?.[0]||'其他公告';
}
function extractCore(item){
  const body=(item.clean_content||'').replace(/\r/g,'\n').replace(/[ \t]+/g,' ');
  const lines=body.split(/\n+|(?<=[。；;])\s*/).map(s=>s.trim()).filter(s=>s.length>=12);
  const boiler=/证券代码|证券简称|公告编号|董事会及全体董事|本公司董事会及全体董事|保证公告内容|本公告内容不存在任何虚假|敬请广大投资者|特此公告|深圳证券交易所|上海证券交易所|备查文件|公司董事会$/;
  const useful=/重要内容提示|权益分派|利润分配|派发|每股|登记日|除权除息|回购|合同|营业收入|净利润|同比|预计|不超过|不低于|风险|完成|实施|拟|计划|变动/;
  const clean=lines.filter(line=>!boiler.test(line)&&!/^[-—\d\s：:()（）]+$/.test(line));
  const ranked=clean.map((line,index)=>({line,index,score:(useful.test(line)?10:0)+(line.match(/\d+(?:\.\d+)?\s*(?:元|股|亿元|万元|日|%|天)/g)?.length||0)*2})).sort((a,b)=>b.score-a.score||a.index-b.index);
  const picked=ranked.filter(x=>x.score>0).slice(0,3).sort((a,b)=>a.index-b.index).map(x=>x.line);
  const snippets=picked.length?picked:clean.slice(0,3);
  const status=/已实施|已完成|完成实施/.test(body)?'已实施或完成':/实施公告/.test(item.title)?'实施安排已公告':/拟|计划|尚需|将于/.test(body)?'计划或拟实施':'公告陈述';
  return {text:snippets.join('\n'),status,source:snippets.length?'清洗后公告原文片段':'正文不可用，请查看原始公告'};
}
function selectEvent(event){
  selectedState='event';selectedEvent=event.item;activeItem=event.item.id;
  if(!savedRange&&chart)savedRange=chartMode==='relative'?(comparisonSavedRange||chart.timeScale().getVisibleLogicalRange()):chart.timeScale().getVisibleLogicalRange();
  locate(event);document.dispatchEvent(new CustomEvent('pulse-detail',{detail:event.item}));
  eventRequest?.abort();eventRequest=new AbortController();
  selectedReview=null;renderEvents();
  const anchored=events.find(e=>e.item.id===event.item.id)?.tradingDay||events.find(e=>e.item.id===event.item.id)?.anchor;
  if(anchored)loadEventReview(anchored);
  $('market').scrollIntoView({block:'start',behavior:'instant'});
}
function loadEventReview(day){
  eventRequest?.abort();const req=eventRequest=new AbortController();selectedReview=null;renderEvents();
  api.eventReview(active.stock_code,day,req.signal).then(review=>{
    if(req!==eventRequest||review.security_id!==active.security_id)return;
    selectedReview=review;renderEvents();
  }).catch(error=>{if(req!==eventRequest||error.name==='AbortError')return;selectedReview={error:error.message||'事件附近的个股或沪深300数据暂不可用，行情与公告仍可分别查看。'};renderEvents();});
}
function showSelectedDay(bar){
  if(!['volume','day'].includes(selectedState))selectedState='day';
  selectedEvent=null;activeItem=null;updateReturnLatest();renderEvents();loadEventReview(bar.date);
}
function row(label,valueText){const r=document.createElement('div');r.className='review-row';r.append(text('span',label),text('strong',valueText));return r;}
function volumeSummary(bar,review){
  if(review?.error)return '复盘数据暂不可用，无法确认20日均量或比较沪深300。';
  if(review?.volume_ratio_20d==null||review.volume_avg_20d==null)return '历史数据不足，未取得完整的此前20个交易日均量，暂无法生成放量表现总结。';
  const change=Number((bar.change_pct??0).toFixed(2));
  const move=change>0?'上涨':change<0?'下跌':'平盘';
  const amount=change<0?value(Math.abs(change))+'%':value(change)+'%';
  const parts=[`放量${move}。成交量为此前20个交易日均量的 ${value(review.volume_ratio_20d)} 倍，当日${move}${amount}。`];
  if(review.index_change_pct==null||review.excess_pp==null)parts.push('沪深300同期数据不可用，暂无法比较相对表现。');
  else{
    const index=Number(review.index_change_pct.toFixed(2)),excess=Number(review.excess_pp.toFixed(2));
    const indexMove=index>0?'上涨':index<0?'下跌':'平盘';
    const indexAmount=index<0?value(Math.abs(index))+'%':value(index)+'%';
    const relative=excess>0?`个股跑赢沪深300 ${value(excess)} 个百分点`:excess<0?`个股跑输沪深300 ${value(Math.abs(excess))} 个百分点`:'个股与沪深300当日表现接近';
    parts.push(`沪深300当日${indexMove}${indexAmount}，${relative}。`);
  }
  return parts.join(' ');
}
function renderDayReview(bar){
  const anomaly=selectedState==='volume';
  $('side-title').textContent=anomaly?'异常放量复盘':'选中交易日';$('show-all').hidden=false;
  const root=$('event-feed');root.replaceChildren();
  root.append(row('交易日',bar.date),row('开 / 高 / 低 / 收',[value(bar.open),value(bar.high),value(bar.low),value(bar.close)].join(' / ')),
    row('当日涨跌幅',percent(bar.change_pct)),row('成交量',compact(bar.volume)+' 股'));
  const review=selectedReview;
  if(anomaly){const summary=text('p',review?'': '正在读取成交量均值及沪深300同期数据…');summary.className='volume-summary';root.append(summary);}
  if(anomaly)root.append(row('此前20日均量',review?.volume_avg_20d==null?'数据不足':compact(review.volume_avg_20d)+' 股'),
    row('放量倍数',review?.volume_ratio_20d==null?'数据不足':value(review.volume_ratio_20d)+' 倍'));
  if(anomaly&&review)root.querySelector('.volume-summary').textContent=volumeSummary(bar,review);
  if(review?.status==='stale')root.append(text('small','行情刷新失败，复盘使用同证券本地缓存。'));
  if(review?.error)root.append(text('p',review.error));
  else if(review?.bar)root.append(row('沪深300当日',percent(review.index_change_pct)),row('个股超额',review.excess_pp==null?'数据不足':value(review.excess_pp)+' 个百分点'));
  root.append(text('p','下列公告按发布时间显示。交易日收盘后发布的信息不属于该交易日当时可用信息。'));
  const related=events.filter(e=>e.index>=0&&Math.abs(e.index-focus)<=3);
  if(!related.length)root.append(text('p','当前已加载的公告中，未发现前后3个交易日内的相关公告。'));
  for(const e of related){const timing=e.index<=focus?'该交易日及之前已公开':'之后才公开，不纳入当日信息';const b=text('button',`${displayTime(e.item)} · ${timing}\n${e.item.title}`);b.className='day-event';b.onclick=()=>selectEvent(e);root.append(b);}
}
function renderEventReview(){
  $('side-title').textContent='事件复盘';$('show-all').hidden=false;
  const root=$('event-feed'),item=selectedEvent,category=eventCategory(item),core=extractCore(item),review=selectedReview;
  const eventDate=events.find(e=>e.item.id===item.id)?.tradingDay||events.find(e=>e.item.id===item.id)?.anchor||'暂无可用日线';
  root.replaceChildren();
  const meta=document.createElement('div');meta.className='event-meta';
  meta.append(text('span',category),text('span',displayTime(item)),text('span','关联交易日 '+eventDate),text('span',item.source),text('span',core.status));root.append(meta);
  const title=text('strong',item.title);title.className='review-title';root.append(title);
  if(core.text){root.append(text('h4','公告核心事实与关键原文'),text('p',core.text),text('small','摘自清洗后原文，仅展示已提取内容；具体条款请核对官方公告。'));}
  const link=document.createElement('a');link.href=item.url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='打开巨潮公告原文 ↗';root.append(link);
  if(!review)root.append(text('p','正在读取关联交易日及后续表现…'));
  else if(review.error)root.append(text('p',review.error));
  else {
    const bar=review.bar;
    if(bar){root.append(text('h4','关联交易日表现'),row('收盘 / 当日涨跌',value(bar.close)+' 元 · '+percent(bar.change_pct)),row('成交量 / 前20日均量',`${compact(bar.volume)} / ${review.volume_avg_20d==null?'数据不足':compact(review.volume_avg_20d)} 股 · ${review.volume_ratio_20d==null?'—':value(review.volume_ratio_20d)+' 倍'}`),row('沪深300 / 当日超额',`${percent(review.index_change_pct)} · ${review.excess_pp==null?'数据不足':value(review.excess_pp)+' 个百分点'}`));}
    root.append(text('h4','公告后市场表现 · 收盘对收盘 · 不复权'));
    const table=document.createElement('table');table.className='event-returns';table.innerHTML='<thead><tr><th>窗口</th><th>个股</th><th>沪深300</th><th>超额</th></tr></thead>';
    const body=document.createElement('tbody');
    for(const w of review.windows){const tr=document.createElement('tr');const status=w.status==='not_due'?'尚未到期':w.status==='insufficient'?'数据不足':w.status==='missing'?'缺少交易日':w.target_date;
      for(const v of [`T+${w.window} · ${status}`,w.stock_pct==null?'—':percent(w.stock_pct),w.index_pct==null?'—':percent(w.index_pct),w.excess_pp==null?'—':value(w.excess_pp)+' pp']){const td=document.createElement('td');td.textContent=v;tr.append(td);}body.append(tr);}
    table.append(body);root.append(table);
    const t3=review.windows.find(w=>w.window===3);
    if(t3?.status==='available')root.append(text('p',`公告关联交易日后3个交易日内，个股${t3.stock_pct>=0?'上涨':'下跌'}${value(Math.abs(t3.stock_pct))}%，沪深300${t3.index_pct>=0?'上涨':'下跌'}${value(Math.abs(t3.index_pct))}%，超额收益${value(t3.excess_pp)}个百分点。`));
    else if(t3?.status==='not_due')root.append(text('p','公告后的3个交易日尚未全部发生，暂不计算该窗口。'));
    root.append(text('p',`收盘收益以 ${review.event_date} 个股收盘价 ${value(bar?.close)} 元及沪深300同期收盘点位 ${value(review.index_close)} 为起点。`));
    if(review.status==='stale')root.append(text('small','复盘数据使用旧缓存。'));
  }
  const open=text('button','查看清洗后文本与原文对照');open.className='review-open';open.onclick=()=>{$('intel').scrollIntoView({block:'start'});};root.append(open);
  root.append(text('small','以上为事件附近的事后市场统计，只表示时间关联，不表示因果关系。价格不复权，分红除息会使价格收益不同于投资总收益。'));
}
function renderOverlay(day){
  const root=$('event-overlay');root.replaceChildren();if(!chart||!day||chartMode!=='ohlc')return;
  const x=chart.timeScale().timeToCoordinate(day);if(x==null)return;
  const label=text('span','选中交易日 '+day);label.className='selection-label';label.style.left=Math.min(Math.max(4,x+5),root.clientWidth-155)+'px';root.append(label);
  const line=document.createElement('i');line.className='selection-line';line.style.left=x+'px';root.append(line);
  const index=bars.findIndex(b=>b.date===day),left=chart.timeScale().timeToCoordinate(bars[Math.max(0,index-1)]?.date),right=chart.timeScale().timeToCoordinate(bars[Math.min(bars.length-1,index+1)]?.date);
  if(left!=null&&right!=null){const shade=document.createElement('i');shade.className='selection-band';shade.style.left=Math.min(left,x)-8+'px';shade.style.width=Math.max(18,Math.max(left,right)-Math.min(left,right)+16)+'px';root.prepend(shade);}
}
const comparisonSessions=n=>n===0?0:n;
function comparisonRangeLabel(n){return n===0?'全部':n<=22?'近1月':n<=65?'近3月':n<=125?'半年':'1年';}
async function loadComparison(n=days,refresh=false){
  if(!active||!data)return;
  comparisonController?.abort();const req=comparisonController=new AbortController();
  relativeSessions=n;
  $('relative-summary').replaceChildren(text('span','正在读取沪深300同期数据…'));
  try{
    const result=await api.comparison(active.stock_code,comparisonSessions(n),req.signal,refresh);
    if(req!==comparisonController||result.security_id!==active.security_id||result.benchmark_id!=='INDEX:SSE:000300')return;
    relativeData=result;
    const cards=[['个股区间收益',percent(result.stock_pct)],['沪深300同期收益',percent(result.index_pct)],
      ['超额收益',(result.excess_pp>0?'+':'')+value(result.excess_pp)+' 个百分点'],
      ['表现',result.excess_pp>=0?'跑赢大盘':'跑输大盘']];
    const root=$('relative-summary');
    root.replaceChildren(text('small',result.start+' — '+result.end+' · '+comparisonRangeLabel(n)+' · 个股与指数使用相同交易日'),
      ...cards.map(([k,v])=>{const node=document.createElement('div');node.append(text('small',k),text('strong',v));return node;}),
      text('small',`来源 ${data.source}（个股与沪深300） · ${result.status==='stale'||result.stock_status==='stale'?'更新失败，使用缓存':result.status==='cache'?'本地缓存':'已连接'} · 成功获取 ${result.fetched_at.slice(5,16).replace('T',' ')} 北京时间`));
    if(chartMode==='relative')drawComparison(result);
    updateReturnLatest();
  }catch(error){
    if(req!==comparisonController||error.name==='AbortError')return;
    relativeData=null;$('relative-summary').replaceChildren(text('span','沪深300数据暂不可用，个股 K 线仍可使用。'));
    if(chartMode==='relative')$('relative-canvas').replaceChildren(text('p','暂无同期基准数据，请检查网络或稍后重试。'));
  }
}
function drawComparison(result){
  const L=window.LightweightCharts,root=$('relative-canvas');
  comparisonChart?.remove();root.replaceChildren();
  comparisonChart=L.createChart(root,{autoSize:true,layout:{attributionLogo:false,background:{type:L.ColorType.Solid,color:'#10141b'},textColor:'#aab6c8',fontSize:11},
    grid:{vertLines:{color:'#1c222d'},horzLines:{color:'#222935'}},rightPriceScale:{borderVisible:false,minimumWidth:60},
    timeScale:{borderVisible:false,minBarSpacing:.6},crosshair:{mode:L.CrosshairMode.Normal},localization:{locale:'zh-CN',dateFormat:'yyyy-MM-dd'}});
  const stock=comparisonChart.addSeries(L.LineSeries,{color:'#71d5ff',lineWidth:3,title:data.name+' 累计收益',priceFormat:{type:'custom',formatter:v=>value(v)+'%'}});
  const index=comparisonChart.addSeries(L.LineSeries,{color:'#ffbf69',lineWidth:2,title:'沪深300 累计收益',priceFormat:{type:'custom',formatter:v=>value(v)+'%'}});
  stock.setData(result.points.map(p=>({time:p.date,value:p.stock_pct})));
  index.setData(result.points.map(p=>({time:p.date,value:p.index_pct})));
  comparisonMarkers=L.createSeriesMarkers(stock,[]);
  comparisonChart.timeScale().subscribeVisibleLogicalRangeChange(updateReturnLatest);
  const legend=$('daily-readout');legend.replaceChildren(text('strong',`个股 ${data.name}　—　沪深300`,'#9cb0c8'),
    text('span','蓝色 个股累计收益','#71d5ff'),text('span','金色 沪深300累计收益','#ffbf69'),
    text('span','两条曲线均从 '+result.start+' 的 0% 起算'));
  comparisonChart.subscribeCrosshairMove(param=>{
    const date=param.time&&typeof param.time==='object'?`${param.time.year}-${String(param.time.month).padStart(2,'0')}-${String(param.time.day).padStart(2,'0')}`:param.time;
    const point=result.points.find(p=>p.date===date);if(!point)return;
    legend.replaceChildren(text('strong',point.date),text('span',`${data.name} ${percent(point.stock_pct)}`,'#71d5ff'),
      text('span',`沪深300 ${percent(point.index_pct)}`,'#ffbf69'),
      text('span',`超额 ${value(point.stock_pct-point.index_pct)} 个百分点`));
  });
  comparisonChart.subscribeClick(param=>{
    const day=param.time&&typeof param.time==='object'?`${param.time.year}-${String(param.time.month).padStart(2,'0')}-${String(param.time.day).padStart(2,'0')}`:param.time;
    const bar=bars.find(b=>b.date===day);if(!bar)return;
    focus=bars.indexOf(bar);selectedState=bar.volume_spike?'volume':'day';selectedEvent=null;
    comparisonMarkers?.setMarkers([{time:bar.date,position:'aboveBar',shape:'square',color:'#ffe08a',size:1,text:'选中'}]);
    showSelectedDay(bar);renderEvents();
  });
  comparisonChart.timeScale().fitContent();
  updateReturnLatest();
}
function setChartMode(mode){
  if(mode===chartMode)return;
  chartMode=mode;
  document.querySelectorAll('[data-chart-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.chartMode===mode)));
  $('chart-ohlc').hidden=mode!=='ohlc';$('relative-canvas').hidden=mode!=='relative';
  $('relative-summary').hidden=mode!=='relative';
  document.querySelectorAll('#layers button').forEach(b=>b.disabled=mode!=='ohlc');
  if(mode==='relative'){
    comparisonSavedRange=chart?.timeScale().getVisibleLogicalRange()||null;
    if(relativeData&&relativeSessions===days)drawComparison(relativeData);else loadComparison(days,false);
  }else{
    comparisonChart?.remove();comparisonChart=null;comparisonMarkers=null;
    if(comparisonSavedRange&&chart){try{chart.timeScale().setVisibleLogicalRange(comparisonSavedRange);}catch{range(days);}}
    comparisonSavedRange=null;
    legend(bars[focus]||bars.at(-1));
  }
  updateReturnLatest();
}
document.querySelectorAll('[data-chart-mode]').forEach(b=>b.onclick=()=>setChartMode(b.dataset.chartMode));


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
  const records=bars.map(b=>[data.security_id,period,'unadjusted',data.source,data.fetched_at,...columns.map(k=>b[k])].join(','));
  const csv=[['security_id','period','adjustment','source','fetched_at',...columns].join(','),...records].join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
  link.download=active.stock_code+'-'+period+'-'+data.last_day+'.csv';
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
