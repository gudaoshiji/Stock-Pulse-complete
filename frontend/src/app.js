import {showDaily, closeDaily} from './dashboard.js';
import {api, intelApi} from './api.js';
import {initIntel} from './intel.js';

const $=id=>document.getElementById(id);
// The watch directory and previously cached quotes must remain usable if the
// separate mode-check endpoint is slow or unavailable. Market data routes in
// this page return real data or an explicit unavailable response, never Mock.
api.config().then(config=>{
  if(config.market_mode!=='real')marketMessage('当前服务未处于正式真实行情模式，报价仅显示真实数据或不可用状态。');
}).catch(()=>{
  const status=$('directory-status');
  if(status)status.textContent='运行模式检查暂不可用，证券列表照常显示；行情只使用真实数据或明确的不可用状态。';
});
const fmt=(n,d=2)=>n==null?'—':n.toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d});
const signed=n=>`${n>0?'+':n<0?'−':''}${fmt(Math.abs(n))}`;
const compact=n=>n==null?'—':n>=1e8?`${(n/1e8).toFixed(2)}亿`:n>=1e4?`${(n/1e4).toFixed(2)}万`:fmt(n,0);
const direction=n=>n>0?'up':n<0?'down':'flat';
const readPref=k=>{try{return localStorage.getItem(k)}catch{return null}};
const savePref=(k,v)=>{try{localStorage.setItem(k,v)}catch{}}
function node(tag,cls='',label){const e=document.createElement(tag);if(cls)e.className=cls;if(label!==undefined)e.textContent=label;return e;}
function marketLabel(s){return `${({CN_A:'A股',CN_NEEQ:'新三板',HK:'港股'})[s.market]||s.market||'市场待确认'} · ${({SSE:'上交所',SZSE:'深交所',BSE:'北交所',NEEQ:'新三板',HKEX:'港交所'})[s.exchange]||s.exchange||'交易所待确认'}`;}
function dailySupported(s){return s.market==='CN_A'&&['SSE','SZSE'].includes(s.exchange);}

let selected=null, searchController=null, searchTimer=0, searchSeq=0, selectionSeq=0, directoryObserver=null;
const cardRequests=new Set();
let saved=[];
try{saved=JSON.parse(readPref('pulse-saved')||'[]').filter(s=>typeof s.security_id==='string'&&s.security_id.startsWith('CN_A:'));}catch{}

function searchBusy(on,label='搜索'){
  const b=$('search-form').querySelector('button[type="submit"]');b.disabled=on;b.setAttribute('aria-busy',String(on));
  b.replaceChildren();
  if(on){const spin=node('span','search-spinner');spin.setAttribute('aria-hidden','true');b.append(spin,node('span','search-button-label',label));}
  else b.textContent='搜索';
}
function marketMessage(message,retry=false){
  const box=$('real-market-unavailable');box.replaceChildren(node('strong','',message));
  if(retry){const b=node('button','primary-action','重试真实行情');b.type='button';b.onclick=()=>selected&&selectSecurity(selected,{scroll:false});box.append(b);}
  box.hidden=false;
}
function hideSuggestions(){searchController?.abort();$('suggestions').hidden=true;$('symbol').setAttribute('aria-expanded','false');}
function showSuggestions(items){
  const box=$('suggestions');box.replaceChildren();
  if(!items.length){box.append(node('p','suggestion-empty','证券目录暂不可用或没有匹配结果。仍可按 Enter 搜索本地已采集资讯。'));}
  else for(const s of items){
    const b=node('button','suggestion-option');b.type='button';
    b.append(node('strong','',`${s.company_name||s.stock_code} · ${s.stock_code}`),node('small','',marketLabel(s)));
    b.onclick=()=>selectSecurity(s);box.append(b);
  }
  box.hidden=false;$('symbol').setAttribute('aria-expanded','true');
}
function lookupQuery(raw){
  const value=raw.trim();
  const m=value.match(/^.+\s+((?:(?:SH|SSE|SZ|SZSE|BJ|BSE|NEEQ|HK|HKEX))?\d{1,7}(?:\.(?:SH|SSE|SZ|SZSE|BJ|BSE|NEEQ|HK|HKEX))?)$/i);
  return m?m[1]:value;
}
async function findSecurities(query,signal){
  const result=await intelApi.searchSecurities(lookupQuery(query));
  if(signal.aborted)throw new DOMException('Aborted','AbortError');
  return (result.items||[]).map(item=>({...item,kind:'security'}));
}
async function updateSuggestions(){
  const query=$('symbol').value.trim();
  if(query.length<2){hideSuggestions();return;}
  const seq=++searchSeq;searchController?.abort();const req=searchController=new AbortController();
  try{const items=await findSecurities(query,req.signal);if(seq===searchSeq&&$('symbol').value.trim()===query)showSuggestions(items);}
  catch(error){if(error.name!=='AbortError'&&seq===searchSeq)showSuggestions([]);}
}

async function selectSecurity(s,{scroll=true}={}){
  const seq=++selectionSeq;searchSeq++;hideSuggestions();searchBusy(false);
  selected=s;$('symbol').value=`${s.company_name||s.name||s.stock_code} ${s.stock_code}`;
  $('real-market-unavailable').hidden=true;$('market').removeAttribute('data-unavailable');
  document.dispatchEvent(new CustomEvent('pulse-security-selected',{detail:s}));
  updateWatchButtons();saveCurrentSelection();
  if(dailySupported(s)){
    await showDaily(s);
    if(seq!==selectionSeq)return;
  }else{
    closeDaily();$('real-market-unavailable').hidden=false;
    marketMessage(`${s.company_name||s.stock_code} · ${s.stock_code} 已识别，可查询巨潮公告。当前尚无已接入的真实日线源。`);
  }
  if(scroll)$('market').scrollIntoView({block:'start',behavior:'instant'});
}

function updateWatchButtons(){
  document.querySelectorAll('.watch').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.identity===selected?.security_id)));
}
function saveCurrentSelection(){
  if(!selected||!dailySupported(selected))return;
  const exists=saved.some(s=>s.security_id===selected.security_id);
  $('save-stock').textContent=exists?'★ 已自选':'＋ 自选';$('save-stock').setAttribute('aria-pressed',String(exists));
}
$('save-stock').onclick=()=>{
  if(!dailySupported(selected))return;
  saved=saved.some(s=>s.security_id===selected.security_id)?saved.filter(s=>s.security_id!==selected.security_id):[selected,...saved];
  savePref('pulse-saved',JSON.stringify(saved));saveCurrentSelection();
  if(directory==='saved')renderDirectory();
};

const compactPrice=n=>n==null?'—':n>=1e8?`${(n/1e8).toFixed(2)}亿`:n>=1e4?`${(n/1e4).toFixed(2)}万`:fmt(n,0);
function miniChart(points){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 160 42');svg.setAttribute('aria-hidden','true');
  const values=points.map(p=>p.close).filter(Number.isFinite);if(values.length<2)return svg;
  const lo=Math.min(...values),hi=Math.max(...values),span=hi-lo||1,path=document.createElementNS(ns,'path');
  path.setAttribute('d',values.map((v,i)=>`${i?'L':'M'}${(i*156/(values.length-1)+2).toFixed(2)} ${(39-(v-lo)/span*36).toFixed(2)}`).join(' '));
  path.setAttribute('fill','none');path.setAttribute('stroke','currentColor');path.setAttribute('stroke-width','1.6');svg.append(path);return svg;
}
const featured=[
  ['600519','贵州茅台','SSE'],['300750','宁德时代','SZSE'],['002594','比亚迪','SZSE'],['600036','招商银行','SSE'],
  ['000858','五粮液','SZSE'],['601318','中国平安','SSE'],['688981','中芯国际','SSE'],['300059','东方财富','SZSE'],['000001','平安银行','SZSE']
].map(([stock_code,company_name,exchange])=>({stock_code,company_name,exchange,market:'CN_A',security_id:`CN_A:${exchange}:${stock_code}`,kind:'security'}));
let directory='CN';
async function loadCard(button,security){
  if(button.dataset.loaded==='true')return;button.dataset.loaded='true';button.querySelector('.watch-status').textContent='正在读取真实日线…';
  const controller=new AbortController();cardRequests.add(controller);
  try{
    const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(8000)]);
    const result=await api.daily(security.stock_code,signal);
    if(result.security_id!==security.security_id||!result.bars?.length)throw new Error('证券标识不一致或暂无历史日线');
    const last=result.bars.at(-1);button.querySelector('strong').textContent=result.name;
    button.querySelector('small').textContent=`${security.stock_code} · ${last.date}`;
    button.querySelector('.watch-price').textContent=fmt(last.close);
    const status=button.querySelector('.watch-status');status.textContent=`${signed(last.change_pct||0)}% · ${result.status==='stale'?'旧缓存':result.status==='cache'?'本地缓存':'真实日线'}`;
    status.classList.add(direction(last.change_pct||0));const spark=miniChart(result.bars.slice(-22));spark.classList.add(direction(last.change_pct||0));button.append(spark);
  }catch(error){button.dataset.loaded='false';if(error.name==='AbortError')return;button.querySelector('.watch-status').textContent='真实行情暂不可用 · 点此重试';button.title=error.message;}
  finally{cardRequests.delete(controller);}
}
function renderDirectory(){
  const items=directory==='saved'?saved:featured;
  document.querySelectorAll('[data-directory-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.directoryMarket===directory)));
  for(const request of cardRequests)request.abort();cardRequests.clear();
  directoryObserver?.disconnect();directoryObserver=new IntersectionObserver(entries=>{
    for(const entry of entries)if(entry.isIntersecting){directoryObserver.unobserve(entry.target);loadCard(entry.target,entry.target.security);}
  },{rootMargin:'140px'});
  const cards=items.map(security=>{
    const b=node('button','watch');b.type='button';b.dataset.identity=security.security_id;b.dataset.symbol=security.stock_code;b.security=security;
    b.append(node('small','',`${security.stock_code} · A股真实日线`),node('strong','',security.company_name),node('span','watch-price','—'),node('span','watch-status','进入视野时加载'));
    b.onclick=()=>{if(b.dataset.loaded==='false'){loadCard(b,security);return;}selectSecurity(security);};directoryObserver.observe(b);return b;
  });
  $('watchlist').replaceChildren(...(cards.length?cards:[node('p','watch-empty','暂无自选股票。可从顶部搜索沪深A股后添加。')]));
  $('directory-status').textContent=directory==='saved'?(items.length?`本机自选 · ${items.length} 只，仅显示真实行情。`:'暂无自选股票。搜索沪深A股后可添加。'):'默认候选仅用于快捷查看，搜索仍可查询其他证券。行情按需加载。';
  updateWatchButtons();
}
document.querySelectorAll('[data-directory-market]').forEach(b=>b.onclick=()=>{directory=b.dataset.directoryMarket;renderDirectory();});
$('directory-reload').onclick=()=>renderDirectory();

$('symbol').addEventListener('input',()=>{clearTimeout(searchTimer);searchSeq++;searchController?.abort();hideSuggestions();if($('symbol').value.trim().length>=2)searchTimer=setTimeout(updateSuggestions,500);});
$('symbol').addEventListener('focus',()=>{if($('symbol').value.trim().length>=2)updateSuggestions();});
$('symbol').addEventListener('keydown',e=>{if(e.key==='Escape')hideSuggestions();if(e.key==='ArrowDown'&&!$('suggestions').hidden){e.preventDefault();$('suggestions').querySelector('button')?.focus();}});
$('suggestions').addEventListener('keydown',e=>{if(e.key==='Escape'){hideSuggestions();$('symbol').focus();}if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();const bs=[...$('suggestions').querySelectorAll('button')];bs[(bs.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+bs.length)%bs.length]?.focus();}});
document.addEventListener('pointerdown',e=>{if(!$('search-form').contains(e.target))hideSuggestions();});
$('search-form').addEventListener('submit',async e=>{
  e.preventDefault();const query=$('symbol').value.trim();if(!query){$('notice').hidden=false;$('notice').textContent='请输入证券代码、名称或资讯关键词。';return;}
  clearTimeout(searchTimer);const seq=++searchSeq;searchController?.abort();const req=searchController=new AbortController();searchBusy(true,'正在搜索…');
  try{
    const items=await findSecurities(query,req.signal);if(seq!==searchSeq)return;
    if(items.length===1){await selectSecurity(items[0]);return;}
    if(items.length>1){searchBusy(false);showSuggestions(items);$('suggestions').querySelector('button')?.focus();return;}
    selected=null;$('real-market-unavailable').hidden=true;document.dispatchEvent(new CustomEvent('pulse-intel-search',{detail:query}));$('intel').scrollIntoView({behavior:'smooth'});
  }catch(error){
    if(seq!==searchSeq||error.name==='AbortError')return;
    selected=null;document.dispatchEvent(new CustomEvent('pulse-intel-search',{detail:query}));$('intel').scrollIntoView({behavior:'smooth'});
    $('notice').hidden=false;$('notice').textContent='证券目录暂不可用，已在本地资讯中检查该关键词。';
  }finally{if(seq===searchSeq)searchBusy(false);}
});

function theme(dark){document.body.classList.toggle('dark',dark);$('theme').textContent=dark?'浅色模式':'深色模式';$('theme').setAttribute('aria-pressed',String(dark));savePref('pulse-theme',dark?'dark':'light');}
$('theme').onclick=()=>theme(!document.body.classList.contains('dark'));theme(readPref('pulse-theme')==='dark');
renderDirectory();initIntel();
const initial=featured[0];$('symbol').value=`${initial.company_name} ${initial.stock_code}`;selectSecurity(initial,{scroll:false});
