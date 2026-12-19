const $=s=>document.querySelector(s);
// DEMO ONLY: real sign-in, sign-up, license checks and Google login must run on your server (e.g. POST /api/auth/login, /api/auth/register, Google ID-token verification).
const GOOGLE_CLIENT_ID="";
const DEMO_DOCTOR={name:"Dr. M.Ali",id:"DR-NP-10482",hospital:"City General Hospital"};
function tab(t){document.querySelectorAll("[data-t]").forEach(b=>b.setAttribute("aria-selected",b.dataset.t===t));
 $("#inForm").hidden=t!=="in";$("#upForm").hidden=t!=="up";$("#done").hidden=true;document.querySelector(".tabs").hidden=false}
document.querySelectorAll("[data-t]").forEach(b=>b.onclick=()=>tab(b.dataset.t));
document.querySelectorAll(".show").forEach(b=>b.onclick=()=>{const i=$("#"+b.dataset.for),s=i.type==="password";i.type=s?"text":"password";b.textContent=s?"Hide":"Show"});
const say=(el,t,ok)=>{el.className="msg"+(ok?" good":" err");el.textContent=t};
const strength=p=>[p.length>=10,/\d/.test(p),/[^A-Za-z0-9]/.test(p),/[a-z]/.test(p)&&/[A-Z]/.test(p)].filter(Boolean).length;
$("#suPw").oninput=e=>{const n=strength(e.target.value);$("#bar").style.width=n*25+"%";$("#bar").style.background=n<3?"var(--major)":n===3?"var(--mod)":"var(--ok)"};
$("#inForm").onsubmit=e=>{e.preventDefault();const id=$("#liId").value.trim().toUpperCase(),pw=$("#liPw").value;
 if(!id||!pw)return say($("#inMsg"),"Enter your doctor ID or email and your password.");
 if(id===DEMO_DOCTOR.id&&pw==="Demo@12345"){sessionStorage.setItem("polygardDoctor",JSON.stringify(DEMO_DOCTOR));say($("#inMsg"),"Signed in. Opening Polygard...",1);setTimeout(()=>location.href="patient.html",600)}
 else say($("#inMsg"),"That ID and password do not match. Check them and try again.")};
$("#next").onclick=()=>{const m=$("#s1Msg"),v=i=>$("#"+i).value.trim();
 if(!v("suName")||!v("suLic")||!v("suHosp"))return say(m,"Fill in your name, license number and hospital.");
 if(!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v("suMail")))return say(m,"Enter a valid email address.");
 if(strength($("#suPw").value)<3)return say(m,"Choose a stronger password: 10+ characters with a number and a symbol.");
 if($("#suPw").value!==$("#suPw2").value)return say(m,"The two passwords do not match.");
 say(m,"");$("#s1").hidden=true;$("#s2").hidden=false};
$("#back").onclick=()=>{$("#s2").hidden=true;$("#s1").hidden=false};
$("#card").onchange=e=>{const f=e.target.files[0],img=$("#prev");if(!f)return;
 if(f.size>10*1024*1024){e.target.value="";return say($("#s2Msg"),"That file is over 10 MB. Take a smaller photo.")}
 say($("#s2Msg"),"");$("#dropTxt").textContent=f.name+" (tap to change)";
 if(f.type.startsWith("image/")){img.src=URL.createObjectURL(f);img.hidden=false}else img.hidden=true};
$("#upForm").onsubmit=e=>{e.preventDefault();const m=$("#s2Msg");
 if(!$("#card").files.length)return say(m,"Add a photo or scan of your license card.");
 if(!$("#agree").checked)return say(m,"Tick the confirmation to continue.");
 // Real flow: send FormData (fields + card file) to your server over HTTPS; server creates the doctor ID.
 $("#newId").textContent="DR-NP-"+Math.floor(10000+Math.random()*89999);
 $("#upForm").hidden=true;document.querySelector(".tabs").hidden=true;$("#done").hidden=false};
$("#toIn").onclick=()=>tab("in");
const google=()=>alert("Google sign-in needs your Google client ID. Set GOOGLE_CLIENT_ID in login.js, then add Google Identity Services and send the returned token to your server.");
$("#gIn").onclick=google;
if(location.hash==="#up")tab("up");
