"use strict";
const {json,randomUUID}=require("./shared");
module.exports=async function flashSaleApi(req,res,ctx){
 const {p,d,tid,body,save}=ctx;
 if(p==="/api/penjual/flash-sale"&&req.method==="GET"){json(res,200,d.flashSales.filter(x=>x.tenantId===tid).slice().reverse());return true;}
 if(p==="/api/penjual/flash-sale"&&req.method==="POST"){const b=await body(req),prod=d.products.find(x=>x.id===+b.productId&&x.tenantId===tid);const stock=+b.stock,discount=+b.discountPrice;if(!prod||!Number.isInteger(stock)||stock<1||stock>prod.stock||!Number.isFinite(discount)||discount<=0||discount>=prod.price){json(res,400,{message:"Produk, stok, atau harga diskon tidak valid"});return true;}
 const start=new Date(b.startAt),end=new Date(b.endAt);if(!b.startAt||!b.endAt||Number.isNaN(+start)||Number.isNaN(+end)||end<=start){json(res,400,{message:"Waktu mulai dan berakhir tidak valid"});return true;}
 const x={id:randomUUID(),tenantId:tid,productId:prod.id,product:prod.name,normalPrice:prod.price,discountPrice:discount,stock,remaining:stock,startAt:b.startAt,endAt:b.endAt,bestBefore:b.bestBefore||null,active:b.active!==false,status:b.active===false?"Nonaktif":"Aktif",createdAt:new Date().toISOString()};d.flashSales.push(x);save(d);json(res,201,x);return true;}
 const m=p.match(/^\/api\/penjual\/flash-sale\/([\w-]+)$/);if(m&&req.method==="PATCH"){const x=d.flashSales.find(x=>x.id===m[1]&&x.tenantId===tid);if(!x){json(res,404,{message:"Flash sale tidak ditemukan"});return true;}const b=await body(req);x.active=!!b.active;x.status=x.active?"Aktif":"Nonaktif";save(d);json(res,200,x);return true;}
 return false;
};
