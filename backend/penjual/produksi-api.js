"use strict";
const {json,randomUUID}=require("./shared");
module.exports=async function produksiApi(req,res,ctx){
 const {p,d,tid,body,save}=ctx;
 if(p==="/api/penjual/produksi"&&req.method==="GET"){json(res,200,d.productions.filter(x=>x.tenantId===tid).slice().reverse());return true;}
 if(p==="/api/penjual/produksi"&&req.method==="POST"){const b=await body(req),prod=d.products.find(x=>x.id===+b.productId&&x.tenantId===tid);if(!prod){json(res,400,{message:"Produk tidak valid"});return true;}
 const made=+b.produced,sold=+b.sold,left=+b.leftover;if(![made,sold,left].every(Number.isFinite)||made<0||sold<0||left<0||sold+left>made){json(res,400,{message:"Jumlah produksi/terjual/sisa tidak valid"});return true;}
 const x={id:randomUUID(),tenantId:tid,productId:prod.id,product:prod.name,produced:made,sold,leftover:left,date:b.date||new Date().toISOString().slice(0,10),weather:b.weather||"Cerah",holiday:!!b.holiday,createdAt:new Date().toISOString()};d.productions.push(x);save(d);json(res,201,x);return true;}
 return false;
};
