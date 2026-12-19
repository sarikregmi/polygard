const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const root=document.documentElement,nav=$("#nav"),b=$("#burger"),m=$("#menu");
const reduce=matchMedia("(prefers-reduced-motion: reduce)").matches;
root.classList.add("js");

/* mobile menu */
const setMenu=o=>{m.classList.toggle("open",o);nav.classList.toggle("open-menu",o);b.setAttribute("aria-expanded",o)};
b.onclick=()=>setMenu(!m.classList.contains("open"));
m.querySelectorAll("a").forEach(a=>a.addEventListener("click",()=>setMenu(false)));
document.addEventListener("keydown",e=>{if(e.key==="Escape")setMenu(false)});
addEventListener("resize",()=>{if(innerWidth>860)setMenu(false)});

/* footer year + signed-in state (unchanged behaviour) */
$("#yr").textContent=new Date().getFullYear();
const me=JSON.parse(sessionStorage.getItem("pg_doctor")||"null");
if(me){const l=$("#lnLogin"),r=$("#lnReg");
 l.textContent=me.name+" ("+me.id+")";l.href="patient.html";
 r.textContent="Log out";r.href="index.html";r.onclick=()=>sessionStorage.removeItem("pg_doctor")}

/* nav: solid after hero start, slides away on scroll down, back on scroll up, progress bar */
const bar=$("#progress"),sample=$("#sample");let last=scrollY,tick=false;
function onScroll(){
 const y=scrollY,max=root.scrollHeight-innerHeight;
 nav.classList.toggle("solid",y>20);
 if(!m.classList.contains("open")){
  if(y>last+4&&y>160&&!nav.matches(":focus-within"))nav.classList.add("hide");
  else if(y<last-4||y<160)nav.classList.remove("hide");
 }
 last=y;
 bar.style.transform="scaleX("+(max>0?y/max:0)+")";
 if(!reduce&&sample&&y<innerHeight&&innerWidth>900)sample.style.transform="translateY("+(y*-0.08)+"px)";
 tick=false;
}
addEventListener("scroll",()=>{if(!tick){tick=true;requestAnimationFrame(onScroll)}},{passive:true});
onScroll();

/* reveal on scroll */
if("IntersectionObserver" in window&&!reduce){
 const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add("in");io.unobserve(e.target)}}),{threshold:.15,rootMargin:"0px 0px -6% 0px"});
 $$(".reveal").forEach(el=>io.observe(el));
}else $$(".reveal").forEach(el=>el.classList.add("in"));

/* active link highlight */
const links=$$("a[data-spy]"),secs=links.map(a=>$(a.getAttribute("href"))).filter(Boolean);
if("IntersectionObserver" in window){
 const spy=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){
  links.forEach(a=>a.classList.toggle("active",a.getAttribute("href")==="#"+e.target.id))}}),{rootMargin:"-45% 0px -50% 0px"});
 secs.forEach(s=>spy.observe(s));
 addEventListener("scroll",()=>{if(scrollY<200)links.forEach(a=>a.classList.remove("active"))},{passive:true});
}

/* sticky explainer: number/title swap as each step passes the middle */
const steps=$$(".s-step"),stick=$(".story-stick"),num=$("#storyNum"),ttl=$("#storyTitle"),dots=$$(".dots i");
if(steps.length&&"IntersectionObserver" in window){
 let cur=-1;
 const so=new IntersectionObserver(es=>es.forEach(e=>{
  if(!e.isIntersecting)return;
  const i=steps.indexOf(e.target);if(i===cur)return;cur=i;
  steps.forEach((s,k)=>s.classList.toggle("on",k===i));
  dots.forEach((d,k)=>d.classList.toggle("on",k===i));
  stick.classList.add("swap");
  setTimeout(()=>{num.textContent=e.target.dataset.n;ttl.textContent=e.target.dataset.t;stick.classList.remove("swap")},reduce?0:200);
 }),{rootMargin:"-45% 0px -45% 0px"});
 steps.forEach(s=>so.observe(s));
 steps[0].classList.add("on");
}