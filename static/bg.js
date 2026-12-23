(()=>{const c=document.getElementById('bg'),x=c.getContext('2d'),still=matchMedia('(prefers-reduced-motion:reduce)').matches;let W,H;
const size=()=>{const r=Math.min(devicePixelRatio||1,2);W=innerWidth;H=innerHeight;c.width=W*r;c.height=H*r;x.setTransform(r,0,0,r,0,0);if(still)draw(4000)};
const V=[...Array(16)].map((_,i)=>[0,1,2,3].map(k=>i>>k&1?1:-1)),E=[];for(let i=0;i<16;i++)for(let k=0;k<4;k++)if(!(i>>k&1))E.push([i,i|1<<k]);
const rot=(p,a,b,t)=>{const u=p[a],v=p[b];p[a]=u*Math.cos(t)-v*Math.sin(t);p[b]=u*Math.sin(t)+v*Math.cos(t)};
function draw(ms){const t=ms/1000;x.globalCompositeOperation='source-over';x.fillStyle='#05030f';x.fillRect(0,0,W,H);x.globalCompositeOperation='lighter';
 for(let j=0;j<6;j++){const h=(185+j*28+t*14)%360;x.beginPath();for(let i=0;i<=W+12;i+=12){const y=H*(.14+j*.15)+Math.sin(i*.008+t*(.6+j*.09)+j)*46+Math.sin(i*.019-t*.8+j*2)*20;i?x.lineTo(i,y):x.moveTo(i,y)}
  for(const [w,o] of [[18,.05],[7,.11],[2,.55]]){x.lineWidth=w;x.strokeStyle=`hsla(${h},100%,62%,${o})`;x.stroke()}}
 const S=Math.min(W,H)*.34,P=V.map(v=>{const p=[...v];rot(p,0,3,t*.45);rot(p,1,2,t*.3);rot(p,2,3,t*.22);rot(p,0,2,.5);const a=2.6/(3.2-p[3]),b=3/(4-p[2]*a);return[W/2+p[0]*a*b*S*.8,H*.45+p[1]*a*b*S*.8]});
 for(const [w,o] of [[10,.07],[2,.45]]){x.lineWidth=w;x.strokeStyle=`hsla(${(300+t*20)%360},100%,65%,${o})`;x.beginPath();for(const [i,k] of E){x.moveTo(...P[i]);x.lineTo(...P[k])}x.stroke()}}
addEventListener('resize',size);size();if(!still){const loop=ms=>{draw(ms);requestAnimationFrame(loop)};requestAnimationFrame(loop)}})();
