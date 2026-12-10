"use strict";
const http=require("node:http"), fs=require("node:fs"), fsp=require("node:fs/promises"), path=require("node:path"), {randomUUID}=require("node:crypto");
const PORT=Number(process.env.PENJUAL_PORT||3102), ROOT=path.resolve(__dirname,"../../frontend/penjual");
const KASIR_DATA=path.resolve(__dirname,"../kasir/transaksi-data.json");
const DATA=path.resolve(__dirname,"../database/penjual-data.json");
const sessions=new Map();
const menuApi=require("./menu-api");
const produksiApi=require("./produksi-api");
const penjualanApi=require("./penjualan-api");
const flashSaleApi=require("./flash-sale-api");

const seed={users:[{id:2,name:"Yes Resto",username:"tenant",password:"Tenant123!",role:"tenant",tenantId:1}],products:[
{id:101,tenantId:1,name:"Ayam Kremes",category:"Makanan Berat",description:"Ayam goreng kremes dengan nasi",price:15000,stock:30,image:"",available:true},
{id:102,tenantId:1,name:"Karaage",category:"Makanan Berat",description:"Ayam karaage",price:15000,stock:30,image:"",available:true},
{id:103,tenantId:1,name:"Nasi Katsu",category:"Makanan Berat",description:"Nasi dengan chicken katsu",price:15000,stock:30,image:"",available:true},
{id:104,tenantId:1,name:"Fish and Chips",category:"Makanan Berat",description:"Ikan goreng dan kentang",price:18000,stock:20,image:"",available:true},
{id:105,tenantId:1,name:"Nasi Goreng",category:"Makanan Berat",description:"Nasi goreng spesial",price:15000,stock:25,image:"",available:true},
{id:106,tenantId:1,name:"Bihun Goreng",category:"Makanan Berat",description:"Bihun goreng",price:14000,stock:20,image:"",available:true},
{id:107,tenantId:1,name:"Nasi Soto",category:"Makanan Berat",description:"Nasi dan soto ayam",price:16000,stock:20,image:"",available:true},
{id:108,tenantId:1,name:"Nasi Pecel",category:"Makanan Berat",description:"Nasi pecel sayur",price:13000,stock:20,image:"",available:true},
{id:109,tenantId:1,name:"Kwetiau",category:"Makanan Berat",description:"Kwetiau goreng",price:16000,stock:20,image:"",available:true},
{id:110,tenantId:1,name:"Mie Pangsit",category:"Makanan Berat",description:"Mie pangsit",price:14000,stock:20,image:"",available:true},
{id:111,tenantId:1,name:"Chicken Cordon Bleu",category:"Makanan Berat",description:"Ayam isi keju",price:22000,stock:15,image:"",available:true},
{id:112,tenantId:1,name:"Nasi Kotak",category:"Paket",description:"Paket nasi kotak",price:20000,stock:20,image:"",available:true}
],productions:[],flashSales:[],vouchers:[]};
function load(){
 try {
  const data=JSON.parse(fs.readFileSync(DATA,"utf8"));
  for(const key of ["users","products","productions","flashSales","vouchers"]) if(!Array.isArray(data[key])) data[key]=[];
  return data;
 } catch(e) {
  if(e.code!=="ENOENT") throw e;
  save(seed); return structuredClone(seed);
 }
}
function save(d){fs.mkdirSync(path.dirname(DATA),{recursive:true});const t=DATA+".tmp";fs.writeFileSync(t,JSON.stringify(d,null,2));fs.renameSync(t,DATA)}
function readOrders(){try{const x=JSON.parse(fs.readFileSync(KASIR_DATA,"utf8"));return Array.isArray(x)?x:[]}catch(e){if(e.code==="ENOENT")return [];throw e}}
function send(res,status,data,headers={}){res.writeHead(status,{"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store",...headers});res.end(JSON.stringify(data))}
async function body(req){let s="";for await(const c of req)s+=c;if(s.length>1e6)throw Object.assign(Error("Payload terlalu besar"),{status:413});return s?JSON.parse(s):{}}
function cookie(req){return (req.headers.cookie||"").split(";").map(x=>x.trim()).find(x=>x.startsWith("sisarasa_seller="))?.split("=")[1]}
function user(req){const t=cookie(req),s=t&&sessions.get(t);if(!s||s.exp<Date.now()){if(t)sessions.delete(t);return null}return s.user}
function requireTenant(req,res){const u=user(req);if(!u){send(res,401,{message:"Silakan login sebagai penjual."});return null}if(u.role!=="tenant"){send(res,403,{message:"Akses khusus penjual."});return null}return u}
function salesFor(tenantId){
 const orders=readOrders();
 return orders.filter(o=>Array.isArray(o.items)).flatMap(o=>o.items
  .filter(i=>Number(i.tenantId)===Number(tenantId))
  .map(i=>({transactionId:o.id||o.transactionId||"-",productId:Number(i.id),product:String(i.name||i.product||"Produk"),quantity:Number(i.quantity)||0,price:Number(i.price)||0,total:Number(i.total)||((Number(i.price)||0)*(Number(i.quantity)||0)),date:o.createdAt||o.date||o.timestamp||new Date().toISOString(),payment:o.paymentMethod||o.payment||"-"}))
  .filter(x=>x.quantity>0))
  .sort((a,b)=>new Date(b.date)-new Date(a.date));
}
function summary(d,tid){const p=d.products.filter(x=>x.tenantId===tid),s=salesFor(tid),today=new Date().toISOString().slice(0,10),todaySales=s.filter(x=>String(x.date).slice(0,10)===today);return {totalProducts:p.length,revenue:s.reduce((a,x)=>a+x.total,0),totalSold:s.reduce((a,x)=>a+x.quantity,0),remainingFood:d.productions.filter(x=>x.tenantId===tid).reduce((a,x)=>a+x.leftover,0),todayRevenue:todaySales.reduce((a,x)=>a+x.total,0),sales:s}}
const mime={".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"text/javascript; charset=utf-8",".svg":"image/svg+xml",".png":"image/png",".jpg":"image/jpeg"};
async function handler(req,res){
 const url=new URL(req.url,"http://127.0.0.1"),p=url.pathname;
 if(p==="/api/penjual/login"&&req.method==="POST"){
  const b=await body(req),d=load();
  const account=d.users.find(x=>x.username===String(b.username||"")&&x.password===String(b.password||"")&&x.role==="tenant");
  if(!account)return send(res,401,{message:"Username atau password salah."});
  const token=randomUUID().replaceAll("-","")+randomUUID().replaceAll("-","");
  const safeUser={id:account.id,name:account.name,username:account.username,role:account.role,tenantId:account.tenantId};
  sessions.set(token,{user:safeUser,exp:Date.now()+8*3600e3});
  return send(res,200,{user:safeUser},{"Set-Cookie":`sisarasa_seller=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=28800`});
 }
 if(p==="/api/penjual/logout"&&req.method==="POST"){
  const t=cookie(req);if(t)sessions.delete(t);
  return send(res,200,{message:"Logout berhasil"},{"Set-Cookie":"sisarasa_seller=; Path=/; HttpOnly; Max-Age=0; SameSite=Lax"});
 }
 if(p==="/api/penjual/me"&&req.method==="GET"){
  const u=user(req);return send(res,u?200:401,u?{user:u}:{message:"Belum login"});
 }
 if(p.startsWith("/api/penjual/")){
  const u=requireTenant(req,res);if(!u)return;
  const d=load(),tid=u.tenantId,routeContext={p,d,tid,url,body,save,salesFor};
  if(await menuApi(req,res,routeContext))return;
  if(await produksiApi(req,res,routeContext))return;
  if(await penjualanApi(req,res,routeContext))return;
  if(await flashSaleApi(req,res,routeContext))return;
  if(p==="/api/penjual/dashboard"&&req.method==="GET"){
   const sm=summary(d,tid),daily={};
   sm.sales.forEach(x=>{const day=String(x.date).slice(0,10);daily[day]??={date:day,revenue:0,sold:0};daily[day].revenue+=x.total;daily[day].sold+=x.quantity;});
   return send(res,200,{summary:sm,products:d.products.filter(x=>x.tenantId===tid),production:d.productions.filter(x=>x.tenantId===tid).slice(-10).reverse(),salesChart:Object.values(daily).sort((a,b)=>a.date.localeCompare(b.date)).slice(-14),flashSales:d.flashSales.filter(x=>x.tenantId===tid),demo:sm.sales.length===0});
  }
  if(p==="/api/penjual/prediksi"&&req.method==="POST"){
   const b=await body(req),product=d.products.find(x=>x.id===Number(b.productId)&&x.tenantId===tid);
   if(!product)return send(res,400,{message:"Produk tidak ditemukan untuk akun penjual ini."});
   const history=salesFor(tid).filter(x=>x.productId===product.id).map(x=>({date:String(x.date).slice(0,10),quantity:x.quantity}));
   let ml;
   try{ml=await fetch(process.env.ML_URL||"http://127.0.0.1:8001/predict",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...b,productId:product.id,category:product.category,history})});}
   catch{return send(res,503,{message:"Layanan machine learning belum aktif. Jalankan npm run ml terlebih dahulu."});}
   const result=await ml.json().catch(()=>({detail:"Respons ML tidak valid."}));
   return send(res,ml.status,result);
  }
  return send(res,404,{message:"Endpoint penjual tidak ditemukan."});
 }
 if(req.method!=="GET"&&req.method!=="HEAD")return send(res,405,{message:"Method tidak diizinkan."});
 const rel=p==="/"?"index.html":decodeURIComponent(p).replace(/^\/+/,"");
 const file=path.resolve(ROOT,rel);
 if(!file.startsWith(ROOT+path.sep)&&file!==ROOT)return send(res,403,{message:"Forbidden"});
 try{const data=await fsp.readFile(file);res.writeHead(200,{"Content-Type":mime[path.extname(file)]||"application/octet-stream","Cache-Control":"no-cache"});if(req.method==="HEAD")return res.end();res.end(data);}
 catch{return send(res,404,{message:"Halaman atau aset tidak ditemukan."});}
}
http.createServer((req,res)=>handler(req,res).catch(e=>{console.error(e);if(!res.headersSent)send(res,e.status||500,{message:e.status?e.message:"Kesalahan server"})})).listen(PORT,"127.0.0.1",()=>console.log(`Seller: http://127.0.0.1:${PORT}`));
