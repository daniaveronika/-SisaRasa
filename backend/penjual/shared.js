"use strict";
const { randomUUID } = require("node:crypto");
function json(res,status,data){res.writeHead(status,{"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"});res.end(JSON.stringify(data));}
module.exports={json,randomUUID};
