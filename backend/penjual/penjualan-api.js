"use strict";
const {json}=require("./shared");
module.exports=async function penjualanApi(req,res,ctx){
 const {p,tid,url,salesFor}=ctx;
 if(p==="/api/penjual/penjualan"&&req.method==="GET"){let s=salesFor(tid);const from=url.searchParams.get("from"),to=url.searchParams.get("to");if(from)s=s.filter(x=>String(x.date).slice(0,10)>=from);if(to)s=s.filter(x=>String(x.date).slice(0,10)<=to);json(res,200,s);return true;}
 return false;
};
