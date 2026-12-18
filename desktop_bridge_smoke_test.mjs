import fs from "node:fs";
const token=fs.readFileSync("/opt/homelab/secrets/simmu/desktop_bridge_token","utf8").trim();
const base="http://127.0.0.1:18876";
const headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"};
const tools=await (await fetch(base+"/v1/tools",{headers})).json();
const read=await fetch(base+"/v1/call",{method:"POST",headers,body:JSON.stringify({name:"read_file",arguments:{path:"README.md",offset:0,length:5}})});
const data=await read.json();
const escape=await fetch(base+"/v1/call",{method:"POST",headers,body:JSON.stringify({name:"read_file",arguments:{path:"../secrets/simmu/simmu_api_token",offset:0,length:2}})});
console.log(JSON.stringify({connected:tools.connected,allowedTools:tools.tools.map(t=>t.name),readStatus:read.status,readSucceeded:data.result?.isError!==true,escapeStatus:escape.status,escapeRejected:escape.status===400},null,2));
