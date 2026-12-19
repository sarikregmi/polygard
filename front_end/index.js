const b=document.getElementById("burger"),m=document.getElementById("menu");
b.onclick=()=>{const o=m.classList.toggle("open");b.setAttribute("aria-expanded",o)};
m.querySelectorAll("a").forEach(a=>a.onclick=()=>{m.classList.remove("open");b.setAttribute("aria-expanded",false)});
document.getElementById("yr").textContent=new Date().getFullYear();
const me=JSON.parse(sessionStorage.getItem("pg_doctor")||"null");
if(me){const l=document.getElementById("lnLogin"),r=document.getElementById("lnReg");
 l.textContent=me.name+" ("+me.id+")";l.href="patient.html";
 r.textContent="Log out";r.href="index.html";r.onclick=()=>sessionStorage.removeItem("pg_doctor")}
