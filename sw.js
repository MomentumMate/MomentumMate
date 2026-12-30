/* MomentumMate service worker (3.0 steg 9, 2026-12-29).
   Enda uppgift: spara senaste lyckade hämtning av datafilerna så att appen kan visa "senast sparade" när nätet saknas.
   index.html cachas INTE – versionskontrollen (APPV) sköts av appen själv. Nätet först, cachen bara vid fel. */
const C="mm-data-v2",DATA=/\/(data|datacheck|radar|analysts|analysts_hist|news)\.json$/;
self.addEventListener("install",()=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
self.addEventListener("fetch",e=>{
  if(e.request.method!=="GET")return;
  const u=new URL(e.request.url);if(u.origin!==self.location.origin)return;
  const scopePath=new URL(self.registration.scope).pathname,isApp=u.pathname===scopePath||u.pathname===scopePath+"index.html";
  if(!isApp&&!DATA.test(u.pathname))return;
  const key=isApp?u.origin+scopePath+"index.html":u.origin+u.pathname;   // appen själv: nätet först, cachen bara när nätet saknas (versionen styrs av APPV)
  e.respondWith((async()=>{const c=await caches.open(C);
    try{const r=await fetch(e.request);
      if(r.ok){const body=await r.clone().arrayBuffer(),h=new Headers(r.headers);h.set("x-mm-saved",new Date().toISOString());c.put(key,new Response(body,{status:200,headers:h}))}
      return r}
    catch(err){const m=await c.match(key);if(m){const h=new Headers(m.headers);h.set("x-mm-cache","1");return new Response(await m.arrayBuffer(),{status:200,headers:h})}throw err}})())});
/* Mottagna notiser sparas i IndexedDB (mm-push / inbox) så att appen kan lista dem i Mate → Notiser (2026-12-30). */
function pushDb(){return new Promise((ok,no)=>{const r=indexedDB.open("mm-push",1);r.onupgradeneeded=()=>{r.result.createObjectStore("inbox",{keyPath:"id",autoIncrement:true})};r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)})}
async function pushStore(d){try{const db=await pushDb();await new Promise((ok,no)=>{const tx=db.transaction("inbox","readwrite"),st=tx.objectStore("inbox");
    st.add({rcv:Date.now(),kind:d.tag||"mm",title:d.title||"",body:d.body||"",url:d.url||"./",items:d.items||null});
    const c=st.count();c.onsuccess=()=>{if(c.result>200){const cur=st.openCursor();let n=c.result-200;cur.onsuccess=()=>{const k=cur.result;if(k&&n>0){k.delete();n--;k.continue()}}}};
    tx.oncomplete=ok;tx.onerror=()=>no(tx.error)})}catch(e){}}
self.addEventListener("push",e=>{let d={};try{d=e.data?e.data.json():{}}catch(x){d={body:e.data&&e.data.text()}}
  e.waitUntil(Promise.all([pushStore(d),self.registration.showNotification(d.title||"MomentumMate",{body:d.body||"",tag:d.tag||"mm",data:{url:d.url||"./"},icon:"icon-192.png",badge:"icon-192.png"})]))});
self.addEventListener("notificationclick",e=>{e.notification.close();const url=new URL(e.notification.data&&e.notification.data.url||"./",self.location.href).href;
  e.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(ws=>{const w=ws.find(x=>x.url.startsWith(self.registration.scope));if(w){w.navigate(url);return w.focus()}return self.clients.openWindow(url)}))});
