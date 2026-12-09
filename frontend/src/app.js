import { api, intelApi } from './api.js';
import { StockChart } from './chart.js';
import { initIntel } from './intel.js';
const $ = id => document.getElementById(id);
const chart = new StockChart($('chart'), $('readout'));
const state = {symbol:'AAPL', range:'1D', mode:'area', quote:null, history:null, request:null, search:null, seq:0, suggestSeq:0, lastAttempt:null, pendingSecurity:null, directoryMarket:'CN'};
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
function marketUnavailable(security,message,retry=false){const box=$('market-unavailable');box.replaceChildren(node('span','',`${security.company_name||security.name} · ${security.stock_code||security.symbol} · ${marketLabel(security)}：${message}`));if(retry){const button=node('button','','重试行情查询');button.type='button';button.onclick=()=>{if(state.lastAttempt)load(...state.lastAttempt);};box.append(document.createTextNode(' '),button);}box.hidden=false;$('market').dataset.unavailable='true';}
function buttons(){document.querySelectorAll('[data-range]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.range===state.range)));document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===state.mode)));document.querySelectorAll('.watch').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.symbol===state.symbol)));}
function render(){const q=state.quote;if(!q)return;$('stock-meta').textContent=`${q.symbol} · ${marketName[q.exchange]||q.exchange} · ${q.is_index?'指数':q.currency}`;$('stock-name').textContent=q.name;$('price').textContent=fmt(q.price);$('change').textContent=`${signed(q.change)} (${signed(q.change_pct)}%)`;$('change').className=`change ${direction(q.change)}`;$('asof').textContent=`${q.is_index?'指数点位':q.currency} · 模拟样本 ${q.as_of.replace('T',' ')}（当地时间） · 非实时行情`;
  const metrics=[['今开',fmt(q.open)],['昨收',fmt(q.prev_close)],['最高',fmt(q.high)],['最低',fmt(q.low)],['模拟成交量',compact(q.volume)],['模拟成交额',compact(q.turnover)],['市盈率 P/E',fmt(q.pe)],['总市值',compact(q.market_cap)]];$('metrics').replaceChildren(...metrics.map(([k,v])=>{const d=node('div','metric');d.append(node('dt','',k),node('dd','',v));return d;}));chart.setData(state.history.points,state.mode,q.change>=0);buttons();}
async function load(raw,range=state.range,origin='market',scroll=false){
  const where=origin==='search'?'notice':'market-notice';const symbol=raw.trim();
  state.request?.abort();const seq=++state.seq;
  if(!symbol){$('chart').setAttribute('aria-busy','false');notice('请输入股票代码或名称。',true,false,where);return;}
  state.lastAttempt=[symbol,range,origin,scroll];const request=new AbortController();state.request=request;
  const recognized=state.pendingSecurity&&String(state.pendingSecurity.stock_code||'').toUpperCase()===symbol.toUpperCase()?state.pendingSecurity:null;
  if(recognized){notice('');notice('');marketUnavailable(recognized,'证券已识别，正在检查行情数据是否接入…');}
  else{ $('market-unavailable').hidden=true;$('market').removeAttribute('data-unavailable');if(origin!=='search')notice('正在查询模拟行情…',false,false,where); }
  $('chart').setAttribute('aria-busy','true');
  try{
    let s=symbol;
    if(!recognized){
      // Only the Mock catalog is consulted for Mock quote resolution. A source-backed
      // security candidate already has its own identity and must not be rejected here.
      const results=await api.search(s,request.signal);
      const exact=results.items.find(x=>x.symbol.toLowerCase()===s.toLowerCase()||x.name===s);
      if(exact)s=exact.symbol;else if(results.items.length===1)s=results.items[0].symbol;
      else if(results.items.length>1)throw new Error('存在多个匹配标的，请选择搜索建议');
      else if(!/^[a-z0-9][a-z0-9.\-]{0,15}$/i.test(s))throw new Error('未找到该证券或Mock行情样本');
    }
    const [q,h]=await Promise.all([api.quote(s,request.signal),api.history(s,range,request.signal)]);
    if(seq!==state.seq)return;
    if(q.symbol!==h.symbol||!h.points?.length||h.points.at(-1).close!==q.price)throw new Error('报价与历史行情不一致或为空');
    state.symbol=q.symbol;state.range=range;state.quote=q;state.history=h;state.pendingSecurity=null;$('market-unavailable').hidden=true;$('market').removeAttribute('data-unavailable');render();notice();
    if(scroll)$('market').scrollIntoView({block:'start',behavior:'auto'});
  }catch(e){
    if(seq!==state.seq||request.signal.aborted)return;
    const detail=e.name==='TimeoutError'?'行情请求超时，请稍后重试':e instanceof TypeError?'行情服务暂时无法连接':'行情数据暂未接入';
    if(recognized){state.quote=null;state.history=null;marketUnavailable(recognized,detail,true);notice('');notice('');}
    else{const message=e.name==='TimeoutError'?'请求超时，请检查后端服务':e instanceof TypeError?'无法连接后端服务':e.message;notice(`${message}${state.quote?'。当前仍显示上一次成功查询的数据。':''}`,true,true,where);}
  }finally{if(seq===state.seq)$('chart').setAttribute('aria-busy','false');}
}
let timer;
function showSuggestions(show){$('suggestions').hidden=!show;$('symbol').setAttribute('aria-expanded',String(show));}
function hideSuggestions(){clearTimeout(timer);state.search?.abort();showSuggestions(false);}
function marketLabel(s){return `${({CN_A:'A股',CN_NEEQ:'新三板标注',HK:'港股'})[s.market]||s.market||'市场待确认'} · ${({SSE:'上交所',SZSE:'深交所',BSE:'北交所',NEEQ:'新三板',HKEX:'港交所'})[s.exchange]||s.exchange||'交易所待确认'}`;}
function searchButtonState(busy,label='搜索'){$('search-form').dataset.busy=String(busy);const button=$('search-form').querySelector('button[type="submit"]');button.disabled=busy;button.setAttribute('aria-busy',String(busy));button.replaceChildren();if(busy){const spinner=node('span','search-spinner');spinner.setAttribute('aria-hidden','true');button.append(spinner,node('span','search-button-label',label));}else button.textContent=label;}
document.addEventListener('pulse-search-button-state',event=>searchButtonState(Boolean(event.detail?.busy),event.detail?.label||'搜索'));
function lookupQuery(value){const text=value.trim();const match=text.match(/^.+\s+((?:(?:SH|SSE|SZ|SZSE|BJ|BSE|NEEQ|HK|HKEX))?\d{1,7}(?:\.(?:SH|SSE|SZ|SZSE|BJ|BSE|NEEQ|HK|HKEX))?)$/i);return match?match[1]:text;}
function chooseSecurity(s){state.suggestSeq++;hideSuggestions();notice('');searchButtonState(true,'正在获取…');const symbol=s.stock_code||s.symbol;$('symbol').value=`${s.company_name||s.name} ${symbol}`;state.pendingSecurity=s;document.dispatchEvent(new CustomEvent('pulse-security-selected',{detail:s}));load(symbol,state.range,'search',true);}
async function suggestions(query){const normalized=lookupQuery(query);const {items}=await intelApi.searchSecurities(normalized);if(items.length)return items.map(s=>({...s,kind:'security'}));const mock=await api.search(normalized);return mock.items.map(s=>({stock_code:s.symbol,company_name:s.name,market:s.market,exchange:s.exchange,security_id:`MOCK:${s.symbol}`,symbol:s.symbol,name:s.name,kind:'mock'}));}
function renderSuggestions(items,query){const box=$('suggestions');box.replaceChildren();if(!items.length){box.append(node('p','suggestion-empty','未匹配到证券。按 Enter 可搜索本地已采集资讯。'));showSuggestions(true);return;}for(const s of items){const b=node('button','suggestion-option');b.type='button';const title=s.kind==='mock'?`${s.company_name} · ${s.stock_code} · Mock行情样本`:`${s.company_name} · ${s.stock_code}`;b.append(node('strong','',title),node('small','',s.kind==='mock'?'仅提供模拟行情，不是证券目录':marketLabel(s)));b.onclick=()=>chooseSecurity(s);box.append(b);}showSuggestions(true);}
async function suggest(){const query=$('symbol').value.trim();if(query.length<2){hideSuggestions();return;}const seq=++state.suggestSeq;state.search?.abort();const req=new AbortController();state.search=req;try{const items=await suggestions(query);if(!req.signal.aborted&&seq===state.suggestSeq&&$('symbol').value.trim()===query)renderSuggestions(items,query);}catch{if(!req.signal.aborted&&seq===state.suggestSeq&&$('symbol').value.trim()===query){$('suggestions').replaceChildren(node('p','suggestion-empty','证券搜索暂不可用。你仍可按 Enter 搜索本地资讯。'));showSuggestions(true);}}}
$('symbol').addEventListener('input',()=>{clearTimeout(timer);state.suggestSeq++;state.search?.abort();showSuggestions(false);if(state.pendingSecurity&&$('symbol').value.trim()!==`${state.pendingSecurity.company_name||state.pendingSecurity.name} ${state.pendingSecurity.stock_code||state.pendingSecurity.symbol}`)state.pendingSecurity=null;if($('search-form').dataset.busy==='true')searchButtonState(false);if($('symbol').value.trim().length>=2)timer=setTimeout(suggest,650);});$('symbol').addEventListener('focus',()=>{if($('symbol').value.trim().length>=2)suggest();});$('symbol').addEventListener('keydown',e=>{if(e.key==='Escape')hideSuggestions();if(e.key==='ArrowDown'&&!$('suggestions').hidden){e.preventDefault();$('suggestions').querySelector('button')?.focus();}});
$('suggestions').addEventListener('keydown',e=>{if(e.key==='Escape'){hideSuggestions();$('symbol').focus();hideSuggestions();}if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();const list=[...$('suggestions').querySelectorAll('button')];list[(list.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+list.length)%list.length]?.focus();}});
document.addEventListener('pointerdown',e=>{if(!$('search-form').contains(e.target))hideSuggestions();});$('search-form').addEventListener('focusout',e=>{if(e.relatedTarget&&!$('search-form').contains(e.relatedTarget))hideSuggestions();});$('search-form').addEventListener('submit',async e=>{e.preventDefault();const query=$('symbol').value.trim();if(!query){notice('请输入证券代码、名称或资讯关键词。',true,false,'notice');$('symbol').focus();return;}clearTimeout(timer);const seq=++state.suggestSeq;state.search?.abort();searchButtonState(true,'正在搜索…');try{const items=await suggestions(query);if(seq!==state.suggestSeq||$('symbol').value.trim()!==query)return;if(items.length===1){chooseSecurity(items[0]);return;}if(items.length>1){searchButtonState(false);renderSuggestions(items,query);$('suggestions').querySelector('button')?.focus();return;}state.pendingSecurity=null;notice('未识别为证券代码或名称，正在按关键词查询本地公告。',false,false,'notice');hideSuggestions();document.dispatchEvent(new CustomEvent('pulse-intel-search',{detail:query}));$('intel').scrollIntoView({behavior:'smooth'});}catch{if(seq!==state.suggestSeq)return;state.pendingSecurity=null;notice('证券目录暂时无法查询，仍按关键词检查本地公告。',false,false,'notice');document.dispatchEvent(new CustomEvent('pulse-intel-search',{detail:query}));$('intel').scrollIntoView({behavior:'smooth'});}});
document.querySelectorAll('[data-range]').forEach(b=>b.onclick=()=>load(state.symbol,b.dataset.range));document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{state.mode=b.dataset.mode;chart.mode=state.mode;chart.draw();buttons();});$('zoom-in').onclick=()=>chart.zoom(.75);$('zoom-out').onclick=()=>chart.zoom(1.33);$('reset').onclick=()=>chart.reset();
function colors(reverse){document.body.classList.toggle('reverse',reverse);$('color-label').textContent=reverse?'绿涨红跌':'红涨绿跌';savePref('pulse-color',reverse?'global':'cn');chart.draw();}
$('colors').onclick=()=>colors(!document.body.classList.contains('reverse'));colors(readPref('pulse-color')==='global');
function theme(dark){document.body.classList.toggle('dark',dark);$('theme').textContent=dark?'浅色模式':'深色模式';$('theme').setAttribute('aria-pressed',String(dark));savePref('pulse-theme',dark?'dark':'light');}
$('theme').onclick=()=>theme(!document.body.classList.contains('dark'));theme(readPref('pulse-theme')==='dark');
function miniChart(points){const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 160 42');svg.setAttribute('aria-hidden','true');const values=points.map(p=>p.close),lo=Math.min(...values),hi=Math.max(...values),span=hi-lo||1;const path=document.createElementNS(ns,'path');path.setAttribute('d',values.map((v,i)=>`${i?'L':'M'}${(i*156/Math.max(1,values.length-1)+2).toFixed(2)} ${(39-(v-lo)/span*36).toFixed(2)}`).join(' '));path.setAttribute('fill','none');path.setAttribute('stroke','currentColor');path.setAttribute('stroke-width','1.6');svg.append(path);return svg;}
let directoryItems=[];
function renderDirectory(){const market=state.directoryMarket;const items=directoryItems.filter(s=>market==='CN'?s.market==='CN':market==='HK'?s.market==='HK':s.market==='US');document.querySelectorAll('[data-directory-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.directoryMarket===market)));const cards=items.map(s=>{const b=node('button','watch');b.type='button';b.dataset.symbol=s.symbol;b.append(node('small','',`${s.symbol} · Mock样本`),node('strong','',s.name),node('span','watch-price','—'),node('span','watch-status','模拟行情'));b.onclick=()=>{state.pendingSecurity=null;load(s.symbol,state.range,'market',true);};return b;});$('watchlist').replaceChildren(...cards);$('directory-status').textContent=`${market==='CN'?'A 股':market==='HK'?'港股':'美股'}：当前仅展示 ${items.length} 个项目配置的 Mock 行情样本，不是完整证券目录；正式目录尚未取得可公开同步的授权。`;}
async function initWatchlist(){try{const {items}=await api.search('');directoryItems=items;renderDirectory();buttons();const cards=[...document.querySelectorAll('.watch')];await Promise.all(cards.map(async b=>{try{const [q,h]=await Promise.all([api.quote(b.dataset.symbol),api.history(b.dataset.symbol,'1M')]);b.querySelector('.watch-price').textContent=fmt(q.price);const status=b.querySelector('.watch-status');status.textContent=`${signed(q.change_pct)}% · Mock`;status.classList.add(direction(q.change));const mini=miniChart(h.points);mini.classList.add(direction(q.change));b.append(mini);}catch{b.querySelector('.watch-status').textContent='Mock行情暂不可用';}}));}catch{$('watchlist').replaceChildren(node('p','','Mock样本列表暂不可用，请重试。'));}}
document.querySelectorAll('[data-directory-market]').forEach(b=>b.onclick=()=>{state.directoryMarket=b.dataset.directoryMarket;document.querySelectorAll('[data-board]').forEach(x=>x.setAttribute('aria-pressed','false'));renderDirectory();});
document.querySelectorAll('[data-board]').forEach(b=>b.onclick=()=>{if(state.directoryMarket!=='CN'){state.directoryMarket='CN';renderDirectory();}document.querySelectorAll('[data-board]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));$('directory-status').textContent=`${b.textContent}完整证券目录尚未获得已核实且可公开同步的数据源；当前仅显示项目配置的少量 Mock 行情样本，不以代码前缀伪造板块归属。`;});
load('AAPL');initWatchlist();
load('AAPL');initWatchlist();
initIntel();
