// Demo session lives in sessionStorage. Real app: the server checks the login session and returns the doctor's details.
const ME=JSON.parse(sessionStorage.getItem("pg_doctor")||"null");
if(!ME)location.replace("login.html");
else{document.getElementById("doctor").textContent=ME.name;document.getElementById("docId").textContent=ME.id;document.getElementById("hospital").textContent=ME.hospital;
 document.getElementById("logout").onclick=()=>{sessionStorage.removeItem("pg_doctor");location.href="index.html"}}
// DEMO DATA ONLY. Replace DEMO lookup with: fetch(`/api/patients/${id}`) from your backend.
const DOCS={"DR-NP-10482":["Dr. A. Sharma","City General Hospital"],"DR-NP-20817":["Dr. S. Thapa","Metro Heart Centre"],"DR-NP-31550":["Dr. M. Rai","Koshi Hospital"],"DR-NP-44093":["Dr. P. Karki","City General Hospital"]};
const T="DR-NP-20817",R="DR-NP-31550",K="DR-NP-44093";
const DEMO={"NP-2041-7788-3":{name:"Ramesh Adhikari",meta:"Male, 71 \u00b7 Medical ID NP-2041-7788-3",
 meds:[["Warfarin","5 mg, once daily","Atrial fibrillation",T],["Aspirin","75 mg, once daily","Stroke prevention",R],["Lisinopril","10 mg, once daily","Hypertension",T],["Spironolactone","25 mg, once daily","Heart failure",T],["Simvastatin","40 mg, at night","High cholesterol",R],["Amlodipine","5 mg, once daily","Hypertension",R],["Metformin","500 mg, twice daily","Type 2 diabetes",K]],
 cond:[["Atrial fibrillation","Since 2019",T],["Hypertension","Since 2011",R],["Type 2 diabetes","Since 2014",K],["Heart failure (mild)","Since 2022",T]],
 rep:[["HbA1c 7.4%","12 Nov 2026",K],["Serum potassium 5.3 mmol/L","12 Nov 2026",K],["Echocardiogram, EF 48%","03 Sep 2026",T]],
 log:[["18 Dec 2026","Record viewed","DR-NP-44093"],["12 Nov 2026","Lab reports added","DR-NP-44093"],["03 Sep 2026","Spironolactone started","DR-NP-20817"]]}};
const RULES=[["warfarin","aspirin","major","Higher bleeding risk","Both thin the blood. Review need for both and consider gastro-protection."],
["lisinopril","spironolactone","major","Raised potassium","Can cause dangerous hyperkalaemia, especially with reduced kidney function. Check recent potassium."],
["simvastatin","amlodipine","moderate","Statin levels rise","Simvastatin dose is usually capped at 20 mg with amlodipine."]];
const $=s=>document.querySelector(s);
const esc=t=>String(t).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let cur=null;
const by=id=>{const d=DOCS[id]||["Unknown doctor",""];return `${esc(d[0])}<span class="sub"><span class="did">${esc(id)}</span> \u00b7 ${esc(d[1])}</span>`};
function meds(){const f=$("#docFilter").value,rows=cur.meds.filter(m=>!f||m[3]===f);
 $("#medTbl").innerHTML=`<div class="tbl"><table><thead><tr><th>Medicine</th><th>Reason</th><th>Prescribed by</th></tr></thead><tbody>${rows.map(m=>`<tr><td><b>${esc(m[0])}</b><span class="sub">${esc(m[1])}</span></td><td>${esc(m[2])}</td><td>${by(m[3])}</td></tr>`).join("")}</tbody></table></div>`}
$("#docFilter").onchange=()=>meds();
$("#fill").onclick=()=>{$("#mid").value="NP-2041-7788-3";$("#mid").focus()};
$("#idForm").onsubmit=e=>{e.preventDefault();
 const id=$("#mid").value.trim().toUpperCase(),m=$("#idMsg"),p=DEMO[id];
 if(!p){m.className="msg err";m.textContent="No record found for that ID. Check the number and try again.";$("#record").hidden=true;return}
 m.className="msg good";m.textContent="Record opened. This access has been logged.";cur=p;render()};
function render(){
 $("#record").hidden=false;$("#pName").textContent=cur.name;$("#pMeta").textContent=cur.meta;
 const n=cur.meta?cur.meds.length:0,b=$("#polyBadge");
 b.textContent=n>=5?`Polypharmacy: ${n} active medicines`:`${n} active medicines`;b.className="badge"+(n>=5?"":" ok");
 const ids=[...new Set(cur.meds.map(m=>m[3]))],sel=$("#docFilter"),keep=sel.value;
 sel.innerHTML='<option value="">All doctors</option>'+ids.map(i=>`<option value="${i}">${esc(DOCS[i][0])} (${i})</option>`).join("");sel.value=ids.includes(keep)?keep:"";meds();
 $("#tab-cond").innerHTML=`<ul class="list">${cur.cond.map(c=>`<li><b>${esc(c[0])}</b><span class="sub">${esc(c[1])}</span>${by(c[2])}</li>`).join("")}</ul>`;
 $("#tab-rep").innerHTML=`<ul class="list">${cur.rep.map(c=>`<li><b>${esc(c[0])}</b><span class="sub">${esc(c[1])}</span>${by(c[2])}</li>`).join("")}</ul>`;
 const names=cur.meds.map(m=>m[0].toLowerCase()),hits=RULES.filter(r=>names.includes(r[0])&&names.includes(r[1]));
 $("#alertList").innerHTML=hits.length?hits.map(r=>`<li class="${r[2]}"><span class="lvl">${r[2]==="major"?"Major":"Moderate"}</span><b>${esc(r[0])} + ${esc(r[1])}</b><b>${r[3]}</b><p>${esc(r[4])}</p></li>`).join(""):`<li class="empty">No interactions found.</li>`;
 $("#timeline").innerHTML=cur.log.map(l=>`<li><time>${esc(l[0])}</time>${esc(l[1])}<span class="sub">${by(l[2])}</span></li>`).join("")}
document.querySelectorAll("[role=tab]").forEach(t=>t.onclick=()=>{
 document.querySelectorAll("[role=tab]").forEach(x=>x.setAttribute("aria-selected",x===t));
 document.querySelectorAll(".panel").forEach(p=>p.hidden=p.id!=="tab-"+t.dataset.tab)});
$("#addForm").onsubmit=e=>{e.preventDefault();
 const k=$("#kind"),label=k.options[k.selectedIndex].text,txt=$("#text").value.trim();
 // Replace with: fetch(`/api/patients/${id}/entries`,{method:"POST",...})
 cur.log.unshift([new Date().toLocaleDateString("en-GB",{day:"2-digit",month:"short",year:"numeric"}),`${label}: ${txt}`,$("#docId").textContent]);
 $("#text").value="";render();$("#addMsg").className="msg good";$("#addMsg").textContent="Saved. Entry added to recent activity."};
