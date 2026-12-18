import http from "node:http";
import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";
import path from "node:path";
import fs from "node:fs";
import { timingSafeEqual } from "node:crypto";
import { Client } from "/home/kirxt/.local/share/simmu-desktop-commander/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js";
import { StdioClientTransport } from "/home/kirxt/.local/share/simmu-desktop-commander/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js";

const ROOT="/opt/homelab/compose/simmu";
const PKG="/home/kirxt/.local/share/simmu-desktop-commander/node_modules/@wonderwhy-er/desktop-commander/dist/index.js";
const NODE="/usr/local/bin/node";
const HOST="0.0.0.0", PORT=18876;
const TOKEN=fs.readFileSync("/opt/homelab/secrets/simmu/desktop_bridge_token","utf8").trim();
const ALLOWED=new Set(["read_file","list_directory","get_file_info"]);
let client, transport, tools=[], connected=false, lastError=null;

async function connect(){
  transport=new StdioClientTransport({command:NODE,args:[PKG,"--no-onboarding"],cwd:ROOT,env:{...process.env,HOME:"/home/kirxt"}});
  client=new Client({name:"simmu-desktop-bridge",version:"1.0.0"});
  await client.connect(transport);
  const listed=await client.listTools();
  tools=listed.tools.filter(t=>ALLOWED.has(t.name));
  connected=true; lastError=null;
}
function safePath(p){
  if(typeof p!=="string" || !p || p.includes("\\0")) throw new Error("invalid_path");
  const resolved=path.resolve(ROOT,p);
  if(resolved!==ROOT && !resolved.startsWith(ROOT+path.sep)) throw new Error("path_outside_simmu_project");
  const relative=path.relative(ROOT,resolved);
  let current=ROOT;
  for(const part of relative.split(path.sep).filter(Boolean)){
    current=path.join(current,part);
    if(fs.lstatSync(current).isSymbolicLink()) throw new Error("symlink_not_allowed");
  }
  const real=fs.realpathSync(resolved);
  if(real!==ROOT && !real.startsWith(ROOT+path.sep)) throw new Error("path_outside_simmu_project");
  return real;
}
async function invoke(name,args){
  if(!connected) throw new Error("desktop_commander_disconnected");
  if(!ALLOWED.has(name)) throw new Error("tool_not_allowed");
  const a={...(args||{})};
  if(name==="read_file"||name==="list_directory"||name==="get_file_info") a.path=safePath(a.path);
  return await client.callTool({name,arguments:a});
}
async function body(req){let s="";for await(const c of req){s+=c;if(s.length>65536)throw new Error("body_too_large");}return s?JSON.parse(s):{};}
const server=http.createServer(async(req,res)=>{
  const send=(status,obj)=>{res.writeHead(status,{"content-type":"application/json","cache-control":"no-store"});res.end(JSON.stringify(obj));};
  if(req.url==="/healthz"&&req.method==="GET") return send(200,{ok:true,connected,tool_count:tools.length,last_error:lastError});
  const remote=(req.socket.remoteAddress||"").replace(/^::ffff:/,"");
  const octets=remote.split(".").map(Number);
  const dockerSource=octets.length===4 && octets[0]===172 && octets[1]>=16 && octets[1]<=31;
  if(remote!=="127.0.0.1" && remote!=="::1" && !dockerSource) return send(403,{error:"source_not_allowed"});
  const auth=req.headers.authorization||"";
  const supplied=auth.startsWith("Bearer ")?auth.slice(7):"";
  if(!supplied || supplied.length!==TOKEN.length || !timingSafeEqual(Buffer.from(supplied),Buffer.from(TOKEN))) return send(401,{error:"unauthorized"});
  try{
    if(req.method==="GET"&&req.url==="/v1/tools") return send(200,{ok:true,connected,tools:tools.map(t=>({name:t.name,description:t.description}))});
    if(req.method==="POST"&&req.url==="/v1/call"){
      const b=await body(req); const result=await invoke(b.name,b.arguments);
      return send(200,{ok:true,result});
    }
    return send(404,{error:"not_found"});
  }catch(e){return send(400,{error:String(e.message||"bridge_error").slice(0,160)});}
});
try{await connect();}catch(e){lastError=String(e.message||e).slice(0,160);console.error("MCP child connection failed:",lastError);}
server.listen(PORT,HOST,()=>console.log("Simmu Desktop bridge listening",PORT,"connected",connected,"tools",tools.length));
process.on("SIGTERM",async()=>{server.close();try{await transport?.close();}catch{}process.exit(0);});
