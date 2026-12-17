// Relative URLs work with the local development proxy and the production server.
export async function getJSON(path,signal){const timeout=AbortSignal.timeout(15000);const combined=signal?AbortSignal.any([signal,timeout]):timeout;const response=await fetch(`/api/v1${path}`,{signal:combined,headers:{Accept:'application/json'}});if(!response.ok){let message=`请求失败 (${response.status})`;try{const data=await response.json();if(typeof data.detail==='string')message=data.detail;}catch{}const error=new Error(message);error.status=response.status;throw error;}return response.json();}
export const api={
  config:()=>getJSON('/config'),
  comparison:(code,sessions,signal,refresh=false)=>getJSON(`/market/${encodeURIComponent(code)}/comparison?sessions=${sessions}&refresh=${refresh}`,signal),
  eventReview:(code,date,signal)=>getJSON(`/market/${encodeURIComponent(code)}/events/${date}`,signal),
  benchmark:(code,signal,refresh)=>getJSON(`/market/${encodeURIComponent(code)}/benchmark?refresh=${refresh}`,signal),
  daily:(code,signal,refresh=false,period="day")=>getJSON(`/market/${encodeURIComponent(code)}/daily?refresh=${refresh}&period=${period}`,signal),
  search:(q,signal)=>getJSON(`/stocks/search?q=${encodeURIComponent(q)}`,signal),quote:(s,signal)=>getJSON(`/stocks/${encodeURIComponent(s)}/quote`,signal),history:(s,r,signal)=>getJSON(`/stocks/${encodeURIComponent(s)}/history?range=${r}`,signal)
};

async function intelJSON(path,body){
  const response=await fetch(`/api/intel${path}`,{method:body?'POST':'GET',headers:{Accept:'application/json',...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(body?240000:20000)});
  if(!response.ok){let message=`请求失败（${response.status}）`;try{const data=await response.json();if(typeof data.detail==='string')message=data.detail;}catch{}const error=new Error(message);error.status=response.status;throw error;}
  return response.json();
}
export const intelApi={list:params=>intelJSON(`?${new URLSearchParams(params)}`),fetch:(query,market='',options={})=>intelJSON('/fetch',{query,limit:10,source:'cninfo',market,...options}),searchSecurities:(query,market='')=>intelJSON('/securities/search',{query,market})};
