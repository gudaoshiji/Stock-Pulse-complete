import {api} from './api.js';

const $ = id => document.getElementById(id);
const value = (n, digits=2) => n == null ? '—' : n.toFixed(digits);
const percent = n => n == null ? '—' : (n>0?'+':'')+value(n)+'%';
const compact = n => n==null?'—':n>=1e8?value(n/1e8)+'亿':n>=1e4?value(n/1e4)+'万':String(n);
const colors = {ma5:'#ffcb6b',ma10:'#72cfff',ma20:'#cd9aff',ma60:'#f4945f',dif:'#72cfff',dea:'#ffcb6b'};
let chart, bars=[], active, controller, data, candle, volume, histogram, lines;
let days=125;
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
  $('daily-source').textContent=[data.source,label,data.adjustment,'收盘 '+b.date,'获取 '+data.fetched_at.slice(5,16).replace('T',' ')+' 北京时间'].join('  ·  ');
  $('daily-source').className=data.status==='stale'?'warning':'';
}
function legend(b) {
  const ohlc=text('div',[b.date,'开 '+value(b.open),'高 '+value(b.high),'低 '+value(b.low),'收 '+value(b.close),percent(b.change_pct),'量 '+compact(b.volume)+'股'].join('   '));
  const indicators=text('div','');
  for(const [key,color] of Object.entries(colors)) {
    if(!enabled(key.startsWith('ma')?'ma':'macd'))continue;
    indicators.append(text('span',key.toUpperCase()+' '+value(b[key]),color));
  }
  if(enabled('macd'))indicators.append(text('span','MACD '+value(b.macd)));
  $('daily-readout').replaceChildren(ohlc,indicators);
}
function range(n) {
  days=n;
  for(const button of document.querySelectorAll('[data-days]'))button.setAttribute('aria-pressed',String(+button.dataset.days===n));
  if(chart)chart.timeScale().setVisibleLogicalRange({from:Math.max(-.5,bars.length-(n||bars.length)-.5),to:bars.length+2});
}
function draw() {
  const L=window.LightweightCharts;
  if(!L)throw new Error('本地图表库加载失败');
  const node=$('daily-canvas');
  chart=L.createChart(node,{
    autoSize:true, layout:{background:{type:L.ColorType.Solid,color:'#10141b'},textColor:'#9ba8ba',fontSize:11,
      panes:{separatorColor:'#2a313e',separatorHoverColor:'#59718c',enableResize:true}},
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
    const pane=key.startsWith('ma')?0:2;
    lines[key]=chart.addSeries(L.LineSeries,{...quiet,color,lineWidth:1,crosshairMarkerVisible:false},pane);
    lines[key].setData(bars.map(b=>b[key]==null?{time:b.date}:{time:b.date,value:b[key]}));
  }
  chart.panes().forEach((p,i)=>p.setStretchFactor([56,20,24][i]));
  candle.setData(bars.map(b=>({...b,time:b.date})));
  recolor();
  const byDate=new Map(bars.map(b=>[b.date,b]));
  const barAt=e=>byDate.get(e.time && typeof e.time==='object'?[e.time.year,String(e.time.month).padStart(2,'0'),String(e.time.day).padStart(2,'0')].join('-'):e.time);
  chart.subscribeCrosshairMove(e=>legend(barAt(e)||bars.at(-1)));
  layers();range(days);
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
  for(const [key,line] of Object.entries(lines))line.applyOptions({visible:enabled(key.startsWith('ma')?'ma':'macd')});
  histogram.applyOptions({visible:enabled('macd')});
  legend(bars.at(-1));
}
export function closeDaily(){
  controller?.abort();controller=null;
  chart?.remove();chart=null;active=null;data=null;bars=[];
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
  b.setAttribute('aria-pressed',String(!enabled(b.dataset.layer)));layers();
};
