import { api } from './api.js';
import { StockChart } from './chart.js';
import { initIntel } from './intel.js';
const $ = id => document.getElementById(id);
const chart = new StockChart($('chart'), $('readout'));
const state = {symbol:'AAPL', range:'1D', mode:'area', quote:null, history:null, request:null, search:null, seq:0, lastAttempt:null};
const fmt = (n,d=2) => n == null ? '—' : n.toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const compact = n => n == null ? '—' : n>=1e12 ? `${(n/1e12).toFixed(2)}万亿` : n>=1e8 ? `${(n/1e8).toFixed(2)}亿` : n>=1e4 ? `${(n/1e4).toFixed(2)}万` : fmt(n,0);
const signed = n => `${n>0?'+':n<0?'−':''}${fmt(Math.abs(n))}`;
const direction = n => n>0?'up':n<0?'down':'flat';
const marketName = {NASDAQ:'纳斯达克',SZSE:'深圳证券交易所',SSE:'上海证券交易所',HKEX:'香港交易所'};
const readPref = key => {try{return localStorage.getItem(key)}catch{return null}};
const savePref = (key,value) => {try{localStorage.setItem(key,value)}catch{/* storage is optional */}};
function node(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function notice(message='',error=false,retry=false,where='market-notice'){
  for(const id of ['notice','market-notice']){const n=$(id);n.replaceChildren();n.hidden=id!==where||!message;n.classList.toggle('error',error);if(id!==where||!message)continue;n.append(document.createTextNode(message));if(retry){const b=node('button','','重试');b.type='button';b.onclick=()=>load(...state.lastAttempt);n.append(b);}}
}
function buttons(){document.querySelectorAll('[data-range]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.range===state.range)));document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===state.mode)));document.querySelectorAll('.watch').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.symbol===state.symbol)));}
function render(){const q=state.quote;if(!q)return;$('stock-meta').textContent=`${q.symbol} · ${marketName[q.exchange]||q.exchange} · ${q.is_index?'指数':q.currency}`;$('stock-name').textContent=q.name;$('price').textContent=fmt(q.price);$('change').textContent=`${signed(q.change)} (${signed(q.change_pct)}%)`;$('change').className=`change ${direction(q.change)}`;$('asof').textContent=`${q.is_index?'指数点位':q.currency} · 模拟样本 ${q.as_of.replace('T',' ')}（当地时间） · 非实时行情`;
  const metrics=[['今开',fmt(q.open)],['昨收',fmt(q.prev_close)],['最高',fmt(q.high)],['最低',fmt(q.low)],['模拟成交量',compact(q.volume)],['模拟成交额',compact(q.turnover)],['市盈率 P/E',fmt(q.pe)],['总市值',compact(q.market_cap)]];$('metrics').replaceChildren(...metrics.map(([k,v])=>{const d=node('div','metric');d.append(node('dt','',k),node('dd','',v));return d;}));chart.setData(state.history.points,state.mode,q.change>=0);buttons();}
async function load(raw,range=state.range,origin='market',scroll=false){
  const where=origin==='search'?'notice':'market-notice';const symbol=raw.trim();
  state.request?.abort();const seq=++state.seq;
  if(!symbol){$('chart').setAttribute('aria-busy','false');notice('请输入股票代码或名称。',true,false,where);return;}
  state.lastAttempt=[symbol,range,origin,scroll];const request=new AbortController();state.request=request;notice('正在查询模拟行情…',false,false,where);$('chart').setAttribute('aria-busy','true');
  try{
    let s=symbol;
    // Resolve names, partial codes and pinyin through the backend catalog.
    const results=await api.search(s,request.signal);
    const exact=results.items.find(x=>x.symbol.toLowerCase()===s.toLowerCase()||x.name===s);
    if(exact)s=exact.symbol;else if(results.items.length===1)s=results.items[0].symbol;
    else if(results.items.length>1)throw new Error('存在多个匹配标的，请选择搜索建议');
    else if(!/^[a-z0-9][a-z0-9.\-]{0,15}$/i.test(s))throw new Error('暂不支持该标的或代码格式不正确');
    const [q,h]=await Promise.all([api.quote(s,request.signal),api.history(s,range,request.signal)]);
    if(seq!==state.seq)return;
    if(q.symbol!==h.symbol||!h.points?.length||h.points.at(-1).close!==q.price)throw new Error('报价与历史行情不一致或为空');
    state.symbol=q.symbol;state.range=range;state.quote=q;state.history=h;render();notice();
    if(scroll)$('market').scrollIntoView({block:'start',behavior:'auto'});
  }catch(e){if(seq!==state.seq||request.signal.aborted)return;const message=e.name==='TimeoutError'?'请求超时，请检查后端服务':e instanceof TypeError?'无法连接后端服务':e.message;notice(`${message}${state.quote?'。当前仍显示上一次成功查询的数据。':''}`,true,true,where);}finally{if(seq===state.seq)$('chart').setAttribute('aria-busy','false');}
}
let timer;
function showSuggestions(show){$('suggestions').hidden=!show;$('symbol').setAttribute('aria-expanded',String(show));}
function hideSuggestions(){clearTimeout(timer);state.search?.abort();showSuggestions(false);}
async function suggest(){state.search?.abort();const req=new AbortController();state.search=req;try{const {items}=await api.search($('symbol').value,req.signal);if(req.signal.aborted)return;const box=$('suggestions');box.replaceChildren();for(const s of items){const b=node('button');b.type='button';b.append(node('strong','',s.symbol),node('small','',s.name));b.onclick=()=>{hideSuggestions();$('symbol').value=s.symbol;load(s.symbol,state.range,'search',true);};box.append(b);}if(!items.length)box.append(node('p','','无匹配标的'));showSuggestions(true);}catch{if(!req.signal.aborted)showSuggestions(false);}}
$('symbol').addEventListener('input',()=>{clearTimeout(timer);state.search?.abort();showSuggestions(false);timer=setTimeout(suggest,180);});$('symbol').addEventListener('focus',suggest);$('symbol').addEventListener('keydown',e=>{if(e.key==='Escape')hideSuggestions();if(e.key==='ArrowDown'&&!$('suggestions').hidden){e.preventDefault();$('suggestions').querySelector('button')?.focus();}});
$('suggestions').addEventListener('keydown',e=>{if(e.key==='Escape'){hideSuggestions();$('symbol').focus();hideSuggestions();}if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();const list=[...$('suggestions').querySelectorAll('button')];list[(list.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+list.length)%list.length]?.focus();}});
document.addEventListener('pointerdown',e=>{if(!$('search-form').contains(e.target))hideSuggestions();});$('search-form').addEventListener('focusout',e=>{if(e.relatedTarget&&!$('search-form').contains(e.relatedTarget))hideSuggestions();});$('search-form').addEventListener('submit',e=>{e.preventDefault();hideSuggestions();load($('symbol').value,state.range,'search',true);});
document.querySelectorAll('[data-range]').forEach(b=>b.onclick=()=>load(state.symbol,b.dataset.range));document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{state.mode=b.dataset.mode;chart.mode=state.mode;chart.draw();buttons();});$('zoom-in').onclick=()=>chart.zoom(.75);$('zoom-out').onclick=()=>chart.zoom(1.33);$('reset').onclick=()=>chart.reset();
function colors(reverse){document.body.classList.toggle('reverse',reverse);$('color-label').textContent=reverse?'绿涨红跌':'红涨绿跌';savePref('pulse-color',reverse?'global':'cn');chart.draw();}
$('colors').onclick=()=>colors(!document.body.classList.contains('reverse'));colors(readPref('pulse-color')==='global');
function theme(dark){document.body.classList.toggle('dark',dark);$('theme').textContent=dark?'浅色模式':'深色模式';$('theme').setAttribute('aria-pressed',String(dark));savePref('pulse-theme',dark?'dark':'light');}
$('theme').onclick=()=>theme(!document.body.classList.contains('dark'));theme(readPref('pulse-theme')==='dark');
function miniChart(points){const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 160 42');svg.setAttribute('aria-hidden','true');const values=points.map(p=>p.close),lo=Math.min(...values),hi=Math.max(...values),span=hi-lo||1;const path=document.createElementNS(ns,'path');path.setAttribute('d',values.map((v,i)=>`${i?'L':'M'}${(i*156/Math.max(1,values.length-1)+2).toFixed(2)} ${(39-(v-lo)/span*36).toFixed(2)}`).join(' '));path.setAttribute('fill','none');path.setAttribute('stroke','currentColor');path.setAttribute('stroke-width','1.6');svg.append(path);return svg;}
async function initWatchlist(){try{const {items}=await api.search('');$('quick').replaceChildren(...items.filter(s=>['AAPL','NVDA','00700.HK','SH000001'].includes(s.symbol)).map(s=>{const b=node('button','',s.name);b.type='button';b.onclick=()=>{hideSuggestions();$('symbol').value=s.symbol;load(s.symbol,state.range,'search',true);};return b;}));const cards=items.map(s=>{const b=node('button','watch');b.type='button';b.dataset.symbol=s.symbol;b.append(node('small','',s.symbol),node('strong','',s.name),node('span','watch-price','—'),node('span','watch-status','正在加载…'));b.onclick=()=>load(s.symbol,state.range,'market',true);return b;});$('watchlist').replaceChildren(...cards);buttons();await Promise.all(cards.map(async (b)=>{try{const [q,h]=await Promise.all([api.quote(b.dataset.symbol),api.history(b.dataset.symbol,'1M')]);b.querySelector('.watch-price').textContent=fmt(q.price);const status=b.querySelector('.watch-status');status.textContent=`${signed(q.change_pct)}% · ${q.is_index?'指数':q.currency}`;status.classList.add(direction(q.change));const mini=miniChart(h.points);mini.classList.add(direction(q.change));b.append(mini);}catch{b.querySelector('.watch-status').textContent='行情暂不可用';}}));}catch{$('watchlist').replaceChildren(node('p','','标的列表暂不可用，刷新页面后重试。'));}}
load('AAPL');initWatchlist();
initIntel();
