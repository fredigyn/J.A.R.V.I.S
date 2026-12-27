
(()=>{
 const layer=document.getElementById('layer-3');if(!layer)return;
 const NS='http://www.w3.org/2000/svg',svg=document.createElementNS(NS,'svg');
 svg.id='camada3-fx';svg.setAttribute('viewBox','0 0 1024 1024');svg.setAttribute('aria-hidden','true');
 const [halo,core,galho]=['halo','core','galho'].map(c=>{const p=document.createElementNS(NS,'path');p.setAttribute('class',c);svg.appendChild(p);return p});
 layer.after(svg);
 /* trajeto do raio desenhado na imagem 3.png */
 const rota=[[213,556],[227,605],[243,643],[259,683],[292,710],[322,743],[350,762],[387,785],[432,793],[472,799],[516,806]];
 const sorte=n=>(Math.random()-.5)*n;
 let ultimo=0;
 let baseOpacity=1;
 function desenhar(){
  const pts=[rota[0]];
  for(let i=1;i<rota.length;i++){const [ax,ay]=rota[i-1],[bx,by]=rota[i];
   for(let j=1;j<=3;j++){const t=j/3,fim=i===rota.length-1&&j===3,f=fim?0:(j===3?9:17);
    pts.push([ax+(bx-ax)*t+sorte(f),ay+(by-ay)*t+sorte(f)])}}
  const d='M'+pts.map(p=>p[0].toFixed(1)+' '+p[1].toFixed(1)).join('L');
  halo.setAttribute('d',d);core.setAttribute('d',d);
  let g='';
  for(let k=0;k<3;k++){let [x,y]=pts[3+Math.floor(Math.random()*(pts.length-7))];g+=`M${x} ${y}`;
   for(let j=0;j<3;j++){x+=sorte(24);y+=sorte(24);g+=`L${x.toFixed(1)} ${y.toFixed(1)}`}}
  galho.setAttribute('d',g);
  svg.style.opacity=(baseOpacity*(.78+Math.random()*.22)).toFixed(2);
 }
 /* acompanha a camada 3 (posicao, rotacao, tamanho) e redesenha o raio */
 let estadoAtual=document.body.dataset.state;
 function syncGeom(){
  const s=getComputedStyle(layer),o=svg.style;
  estadoAtual=document.body.dataset.state;
  baseOpacity=(parseFloat(s.opacity)||1)*(estadoAtual==='rest'?.45:1);
  o.left=layer.offsetLeft+'px';o.top=layer.offsetTop+'px';o.width=layer.offsetWidth+'px';o.height=layer.offsetHeight+'px';
  o.zIndex=s.zIndex;o.transform=s.transform;o.translate=s.translate;o.scale=s.scale;o.visibility=s.visibility;
  if(layer.classList.contains('rotation-disabled'))o.rotate='0deg';else o.removeProperty('rotate');
  o.display=s.display==='none'?'none':'block';
 }
 syncGeom();
 const mo=new MutationObserver(()=>requestAnimationFrame(syncGeom));
 mo.observe(document.body,{attributes:true,attributeFilter:['class','data-state']});
 mo.observe(layer,{attributes:true,attributeFilter:['style','class']});
 window.addEventListener('resize',syncGeom);
 (function quadro(agora){
  const espera=estadoAtual==='working'?40:estadoAtual==='rest'?220:75;
  if(!ultimo||(agora-ultimo>espera)){ultimo=agora||1;desenhar()}
  requestAnimationFrame(quadro);
 })(0);
})();
