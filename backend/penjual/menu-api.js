"use strict";
const {json}=require("./shared");
module.exports=async function menuApi(req,res,ctx){
 const {p,d,tid,body,save}=ctx;
 if(p==="/api/penjual/menu"&&req.method==="GET"){json(res,200,d.products.filter(x=>x.tenantId===tid));return true;}
 if(p==="/api/penjual/menu"&&req.method==="POST"){
  const b=await body(req); if(!String(b.name||"").trim()||!Number.isFinite(+b.price)||+b.price<=0||!Number.isFinite(+(b.stock??0))||+(b.stock??0)<0){json(res,400,{message:"Nama, harga, dan stok produk tidak valid"});return true;}
  const x={id:Math.max(100,...d.products.map(x=>x.id))+1,tenantId:tid,name:String(b.name).trim(),category:String(b.category||"Lainnya"),description:String(b.description||""),price:+b.price,stock:+(b.stock||0),image:String(b.image||""),available:b.available!==false};
  d.products.push(x);save(d);json(res,201,x);return true;
 }
 const m=p.match(/^\/api\/penjual\/menu\/(\d+)$/);
 if(m){const i=d.products.findIndex(x=>x.id===+m[1]&&x.tenantId===tid);if(i<0){json(res,404,{message:"Produk tidak ditemukan"});return true;}
  if(req.method==="PUT"){const b=await body(req),old=d.products[i];const price=+(b.price??old.price),stock=+(b.stock??old.stock);if(!Number.isFinite(price)||price<=0||!Number.isFinite(stock)||stock<0){json(res,400,{message:"Harga atau stok tidak valid"});return true;}d.products[i]={...old,...b,id:old.id,tenantId:tid,price,stock};save(d);json(res,200,d.products[i]);return true;}
  if(req.method==="DELETE"){d.products.splice(i,1);save(d);json(res,200,{message:"Produk dihapus"});return true;}
 }
 return false;
};
