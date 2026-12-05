/* LATTIMEX Planner · figuras isométricas al estilo «Anatomy» (prototipo).

   Adaptado de wheresryan22/anatomy (kit/iso-kit.mjs): misma cámara (azimut/elevación), misma proyección,
   misma regla de visibilidad de caras (normal · hacia el observador) y orden de pintado por profundidad.
   Copyright (c) 2026 Ryan · Licencia MIT (aviso en vendor/LICENSE-anatomy.txt).

   Cambios de LATTIMEX (2.ª versión, 23-nov, «modelos más realistas»):
   - la carrocería es una malla: perfil lateral con esquinas redondeadas (cofre, parabrisas, techo, defensas)
     barrido a lo ancho con aristas redondeadas y costados que se cierran hacia el techo (caída del techo);
   - sombreado continuo por la dirección de la luz, con contorno de silueta;
   - materiales: carrocería, plástico negro (defensas, molduras, espejos), faros que dan la vuelta a la esquina,
     calaveras, vidrio con reflejo; parrilla, faros y emblema propios de cada marca;
   - puerta del conductor, puerta corrediza con su riel, manijas, cuarto lateral, rines de acero o con tapón;
   - cotas con las medidas del fabricante (el kit original no pone cotas; aquí las pide el autor);
   - 3.ª versión: cámara libre (azimut y elevación) para girar la figura; ambos costados, frente y parte trasera.

   Los modelos y sus medidas vienen de fichas públicas de los fabricantes (ver VANS[].fuente). Las formas
   intermedias (cofre, parabrisas, voladizos, faros) son aproximadas para el dibujo y no se muestran como cifras. */
window.LtxAnatomia=(function(){
  'use strict';
  const RAD=Math.PI/180,UNIT=Math.sqrt(1.6);
  const cam=(A=58,E=28,k=1)=>({sinA:Math.sin(A*RAD),cosA:Math.cos(A*RAD),sinE:Math.sin(E*RAD),cosE:Math.cos(E*RAD),k:k*UNIT,o:[0,0]});
  const iso=([x,y,z],P)=>[P.o[0]+(x*P.sinA-y*P.cosA)*P.k,P.o[1]+((x*P.cosA+y*P.sinA)*P.sinE-z*P.cosE)*P.k];
  const depth=([x,y,z],P)=>(x*P.cosA+y*P.sinA)*P.cosE+z*P.sinE;
  const t1=v=>(Math.round(v*10)/10).toFixed(1).replace(/\.0$/,'');
  const pathOf=(pts,closed)=>pts.map(([x,y],i)=>`${i?'L':'M'}${t1(x)} ${t1(y)}`).join('')+(closed?'Z':'');
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const nf=n=>Math.round(n).toLocaleString((window.I18N?I18N.loc:'es-MX'));
  const norm=v=>{const l=Math.hypot(...v)||1;return v.map(x=>x/l);};
  const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const facing=(n,P)=>n[0]*P.cosA*P.cosE+n[1]*P.sinA*P.cosE+n[2]*P.sinE>1e-6;
  /* luz desde arriba, del lado del observador y un poco desde atrás: techo claro, costado medio, frente más oscuro */
  /* la luz gira con la cámara (siempre desde arriba, del lado del observador): se ve igual por cualquier lado */
  let LIGHT;const setLight=az=>{const a=(az-58)*RAD,c=Math.cos(a),q=Math.sin(a);LIGHT=norm([-.25*c-.55*q,-.25*q+.55*c,1]);};setLight(58);
  const bright=n=>.2+.8*(dot(n,LIGHT)*.5+.5);
  const MIX={body:['--an-t4','--an-sh'],trim:['--an-trimhi','--an-trim'],lamp:['--an-lamp','--an-lamplo'],tail:['--an-red','--an-redlo'],
    well:['--an-well','--an-well'],tire:['--an-tirehi','--an-tire']};
  const col=(m,b)=>`color-mix(in srgb,var(${MIX[m][0]}) ${Math.round(Math.max(0,Math.min(1,b))*100)}%,var(${MIX[m][1]}))`;
  const fill=(d,m,b,extra='')=>{const c=col(m,b);return `<path class="an-q ${extra}" style="fill:${c};stroke:${c}" d="${d}"/>`;};
  const circle=(cx,cz,r,s=28)=>Array.from({length:s},(_,i)=>{const a=i/s*2*Math.PI;return [cx+r*Math.cos(a),cz+r*Math.sin(a)];});

  /* ---------- catálogo: furgonetas del mercado mexicano con medidas del fabricante (mm, kg) ----------
     forma (cm): fo voladizo delantero, rw radio de llanta, gap holgura del arco, zb bajo de la carrocería, rc radio de las aristas,
     tb caída del techo por lado, belt línea de cintura, piso del área de carga, tw ancho de llanta; keys = perfil lateral
     (x desde la defensa trasera, z hacia arriba, r = radio de la esquina). */
  const VANS={
    master:{marca:'Renault',modelo:'Master Furgón',version:'L3H2 · diésel 2.3 L',ext:[6225,2070,2499],ejes:4332,caja:[3733,1765,1894],volumen:13,carga:1564,
      fuente:'Renault México, catálogo técnico Master MY26 (carga útil y volumen); Parkers y Auto Express (cotas L3H2 FWD). Altura exterior ≈2.5 m según variante.',
      forma:{fo:100,rw:35,gap:6,zb:34,rc:10,tb:8,belt:126,piso:56,tw:22,xB:205,slide:128,trackZ:152,rin:'acero',lugs:5,ribs:true,
        keys:(L,H)=>[{x:0,z:34,r:5},{x:L-6,z:32,r:6},{x:L,z:44,r:6},{x:L,z:70,r:3},{x:L-3,z:92,r:8},{x:L-14,z:108,r:16},{x:L-74,z:124,r:10,tag:'wsB'},
          {x:L-150,z:196,r:14,tag:'wsT'},{x:L-176,z:226,r:26},{x:L-228,z:H,r:40,tag:'roofF'},{x:3,z:H,r:8},{x:0,z:H-8,r:4}],
        bump:70,bf:28,bumpR:54,br:10,lampZ:[84,106],tail:[52,118],mold:[36,46],
        front:[{mir:1,cls:'an-lampf',p:[[0,84],[0,106],[30,103],[44,92],[40,84]]},{mir:1,cls:'an-lampin',p:[[5,88],[5,101],[20,99],[27,91],[24,88]]},
          {cls:'an-grille',p:[[-42,76],[42,76],[48,100],[-48,100]],bars:[83,89,95]},{cls:'an-badge',p:[[0,97],[7,89],[0,81],[-7,89]]},
          {cls:'an-grille',p:[[-62,46],[62,46],[66,62],[-66,62]]},{cls:'an-plate',p:[[-26,49],[26,49],[26,60],[-26,60]]},{mir:1,cls:'an-lampin',p:circle(14,54,3.5,12)}],
        side:[[0,84],[0,106],[-14,108],[-32,99],[-20,86]]}},
    urvan:{marca:'Nissan',modelo:'Urvan Panel',version:'NV350 · techo alto · 2.5 L',ext:[5230,1880,2285],ejes:2940,caja:[3395,1730,1645],volumen:9.2,carga:1351,
      fuente:'Nissan México, ficha técnica Urvan Panel (MY20) y Autocosmos 2026. Carga 1,351 kg en versión con ventanas; 1,344 kg en panel de carga.',
      forma:{fo:88,rw:34,gap:6,zb:36,rc:8,tb:7,belt:120,piso:62,tw:19.5,xB:150,slide:110,trackZ:150,rin:'acero',lugs:6,ribs:true,
        keys:(L,H)=>[{x:0,z:38,r:4},{x:L-4,z:34,r:6},{x:L,z:46,r:5},{x:L,z:74,r:3},{x:L-3,z:100,r:10},{x:L-12,z:116,r:12},{x:L-34,z:122,r:8,tag:'wsB'},
          {x:L-96,z:205,r:14,tag:'wsT'},{x:L-114,z:H,r:24,tag:'roofF'},{x:6,z:H,r:8},{x:0,z:H-8,r:4}],
        bump:74,bf:22,bumpR:52,br:10,lampZ:[92,114],tail:[64,124],mold:null,
        front:[{mir:1,cls:'an-lampf',p:[[0,92],[0,114],[40,113],[48,104],[42,92]]},{mir:1,cls:'an-lampin',p:[[6,96],[6,109],[24,108],[30,98]]},
          {cls:'an-grille',p:[[-38,82],[38,82],[43,108],[-43,108]],chrome:[88,95,102]},{cls:'an-badge',p:circle(0,95,6,18)},
          {cls:'an-grille',p:[[-52,48],[52,48],[52,60],[-52,60]]},{cls:'an-plate',p:[[-24,61],[24,61],[24,72],[-24,72]]}],
        side:[[0,92],[0,114],[-8,114],[-14,104],[-10,92]]}},
    partner:{marca:'Peugeot',modelo:'Partner Rapid',version:'1.4 L · furgón compacto',ext:[4407,1885,1900],ejes:null,caja:[1868,1324,1368],volumen:3.3,carga:650,anchoConEspejos:true,
      fuente:'Peugeot México, ficha técnica Partner Rapid 2025 (el ancho publicado incluye espejos).',
      forma:{fo:82,rw:31,gap:5,zb:30,rc:12,tb:9,belt:104,piso:46,tw:19.5,cuerpo:1650,eje:2718,xB:222,slide:82,trackZ:140,rin:'tapon',lugs:4,ribs:false,
        keys:(L,H)=>[{x:0,z:34,r:5},{x:L-6,z:28,r:8},{x:L,z:40,r:8},{x:L,z:60,r:6},{x:L-6,z:76,r:12},{x:L-26,z:88,r:20},{x:L-118,z:104,r:14,tag:'wsB'},
          {x:L-190,z:176,r:22,tag:'wsT'},{x:L-215,z:H,r:30,tag:'roofF'},{x:8,z:H,r:14},{x:0,z:H-14,r:6}],
        bump:60,bf:22,bumpR:58,br:12,lampZ:[70,88],tail:[96,160],mold:[50,58],
        front:[{mir:1,cls:'an-lampf',p:[[0,70],[0,84],[26,88],[46,85],[40,72]]},{mir:1,cls:'an-lampin',p:[[5,73],[5,82],[22,85],[32,82],[28,74]]},
          {cls:'an-grille',p:[[-34,72],[34,72],[36,82],[-36,82]]},{cls:'an-badge',p:[[-5,82],[5,82],[5,76],[0,71],[-5,76]]},
          {cls:'an-grille',p:[[-56,42],[56,42],[60,58],[-60,58]]},{cls:'an-plate',p:[[-24,45],[24,45],[24,55],[-24,55]]},{mir:1,cls:'an-lampin',p:circle(12,50,3.5,12)}],
        side:[[0,70],[0,86],[-30,94],[-44,92],[-20,74]]}}
  };

  /* polígono con esquinas redondeadas (arco tangente); devuelve puntos y, por etiqueta, el índice del arco */
  function rounded(keys){const n=keys.length,out=[],at={};
    keys.forEach((B,i)=>{const A=keys[(i+n-1)%n],C=keys[(i+1)%n],s0=out.length;let r=B.r||0;
      const ux=A.x-B.x,uz=A.z-B.z,vx=C.x-B.x,vz=C.z-B.z,lu=Math.hypot(ux,uz),lv=Math.hypot(vx,vz),ang=Math.acos(Math.max(-1,Math.min(1,(ux*vx+uz*vz)/(lu*lv))));
      if(!r||ang>Math.PI-.02)out.push([B.x,B.z]);
      else{let tl=r/Math.tan(ang/2);const mx=.48*Math.min(lu,lv);if(tl>mx){tl=mx;r=tl*Math.tan(ang/2);}
        const p1=[B.x+ux/lu*tl,B.z+uz/lu*tl],p2=[B.x+vx/lv*tl,B.z+vz/lv*tl],bx=ux/lu+vx/lv,bz=uz/lu+vz/lv,bl=Math.hypot(bx,bz),d=r/Math.sin(ang/2),c=[B.x+bx/bl*d,B.z+bz/bl*d];
        const a1=Math.atan2(p1[1]-c[1],p1[0]-c[0]);let da=Math.atan2(p2[1]-c[1],p2[0]-c[0])-a1;while(da>Math.PI)da-=2*Math.PI;while(da<-Math.PI)da+=2*Math.PI;
        const k=Math.max(2,Math.ceil(Math.abs(da)/(Math.PI/14)));for(let j=0;j<=k;j++){const a=a1+da*j/k;out.push([c[0]+r*Math.cos(a),c[1]+r*Math.sin(a)]);}}
      const e=out.length-1;at[i]={s:s0,e,m:Math.round((s0+e)/2)};if(B.tag)at[B.tag]=at[i];});
    return {pts:out,at};}

  /* Perfil lateral en cm (x de la defensa trasera a la delantera, z hacia arriba) con los arcos de rueda */
  function perfil(v){
    const f=v.forma,L=v.ext[0]/10,H=v.ext[2]/10,W=(f.cuerpo||v.ext[1])/10,wb=(v.ejes||f.eje)/10,xf=L-f.fo,xr=xf-wb,rw=f.rw,ra=rw+f.gap;
    const keys=f.keys(L,H),R=rounded(keys);
    const a0=Math.asin(Math.max(-1,Math.min(1,(f.zb-rw)/ra))),arch=xw=>{const o=[];for(let i=0;i<=18;i++){const a=Math.PI-a0-(Math.PI-2*a0)*i/18;o.push([xw+ra*Math.cos(a),rw+ra*Math.sin(a)]);}return o;};
    const e0=R.at[0].e,A1=arch(xr),A2=arch(xf),ins=A1.length+A2.length;
    const ring=[...R.pts.slice(0,e0+1),...A1,...A2,...R.pts.slice(e0+1)];
    const isArch=new Set();for(let i=e0+1;i<e0+1+ins;i++)isArch.add(i);
    const at={};Object.entries(R.at).forEach(([k,o])=>{at[k]=o.s>e0?{s:o.s+ins,e:o.e+ins,m:o.m+ins}:o;});
    // normales hacia afuera en cada vértice (promedio de las dos aristas) y factor de inglete para el redondeo
    const N=ring.length,en=ring.map((a,i)=>{const b=ring[(i+1)%N],dx=b[0]-a[0],dz=b[1]-a[1],l=Math.hypot(dx,dz)||1;return [dz/l,-dx/l];});
    const vn=ring.map((_,i)=>{const p=en[(i+N-1)%N],q=en[i],s=norm([p[0]+q[0],p[1]+q[1]]),c=Math.sqrt(Math.max(0,(1+p[0]*q[0]+p[1]*q[1])/2));return [s[0],s[1],1/Math.max(.55,c)];});
    // x del frente a una altura z (para pegar faros y parrilla sobre la cara delantera aunque esté inclinada)
    const xAt=z=>{let best=-1;for(let i=0;i<N;i++){const a=ring[i],b=ring[(i+1)%N];if(a[0]<L*.6&&b[0]<L*.6)continue;if((a[1]-z)*(b[1]-z)<=0&&a[1]!==b[1]){const x=a[0]+(b[0]-a[0])*(z-a[1])/(b[1]-a[1]);if(x>best)best=x;}}return best<0?L:best;};
    return {L,H,W,xf,xr,rw,ra,ring,vn,isArch,at,xAt};
  }

  /* cilindro a lo largo de y (llantas): caras visibles sombreadas */
  function cylY(cx,cz,r,y0,y1,P,mat,s=30){const pts=circle(cx,cz,r,s),F=[];
    for(let i=0;i<s;i++){const a=pts[i],b=pts[(i+1)%s],n=norm([(a[0]+b[0])/2-cx,0,(a[1]+b[1])/2-cz]);if(!facing(n,P))continue;
      F.push({d:pathOf([[a[0],y1,a[1]],[b[0],y1,b[1]],[b[0],y0,b[1]],[a[0],y0,a[1]]].map(q=>iso(q,P)),true),b:bright(n),z:depth([(a[0]+b[0])/2,(y0+y1)/2,(a[1]+b[1])/2],P)});}
    return F.sort((p,q)=>p.z-q.z).map(f=>fill(f.d,mat,f.b)).join('');}
  /* caja alineada a los ejes: sólo las caras que miran al observador (espejos) */
  function box(x0,x1,y0,y1,z0,z1,P,mat){const c=(x,y,z)=>iso([x,y,z],P);
    const F=[[[1,0,0],[[x1,y0,z0],[x1,y1,z0],[x1,y1,z1],[x1,y0,z1]]],[[-1,0,0],[[x0,y0,z0],[x0,y1,z0],[x0,y1,z1],[x0,y0,z1]]],
      [[0,1,0],[[x0,y1,z0],[x1,y1,z0],[x1,y1,z1],[x0,y1,z1]]],[[0,-1,0],[[x0,y0,z0],[x1,y0,z0],[x1,y0,z1],[x0,y0,z1]]],
      [[0,0,1],[[x0,y0,z1],[x1,y0,z1],[x1,y1,z1],[x0,y1,z1]]]].filter(([n])=>facing(n,P));
    const pr=q=>pathOf(q.map(pt=>iso(pt,P)),true);
    return F.map(([n,q])=>fill(pr(q),mat,bright(n))).join('')+`<path class="an-l" d="${F.map(([,q])=>pr(q)).join('')}"/>`;}
  /* recorte de un polígono [x,z] por una horizontal */
  function clipZ(poly,z0,above){const o=[],n=poly.length;for(let i=0;i<n;i++){const a=poly[i],b=poly[(i+1)%n],ia=above?a[1]>=z0:a[1]<=z0,ib=above?b[1]>=z0:b[1]<=z0;
    if(ia)o.push(a);if(ia!==ib){const t=(z0-a[1])/(b[1]-a[1]);o.push([a[0]+(b[0]-a[0])*t,z0]);}}return o;}

  let UID=0;const FIT={};
  /* Figura completa de la furgoneta, en cualquier ángulo.
     opt: {id:'VAN-02', caja:true, corrida:[l,w,h] cm, az:58, el:28}. az = azimut de la cámara en grados (0 = de frente,
     90 = costado derecho con la puerta corrediza, 180 = atrás, 270 = costado del conductor); el = elevación (5–85). */
  function vanSvg(key,opt={}){
    const v=VANS[key],f=v.forma,p=perfil(v),{L,H,W,ring,vn,xf,xr,rw,ra,at}=p,uid='an'+(++UID),rc=f.rc;
    const AZ=((opt.az??58)%360+360)%360,EL=Math.max(5,Math.min(85,opt.el??28)),sA=Math.sin(AZ*RAD),cA=Math.cos(AZ*RAD);
    const SY=sA>=0?1:-1,FRONT=cA>0;           // costado visible (+1 derecho y = W, −1 izquierdo y = 0) y extremo visible
    setLight(AZ);
    const tum=z=>f.tb*Math.pow(Math.max(0,Math.min(1,(z-f.belt)/(H-f.belt))),1.25);
    const cL=v.caja[0]/10,cW=v.caja[1]/10,cH=v.caja[2]/10,cx0=6,cz0=f.piso;
    // escala fija al girar (la menor de 12 azimuts a esta elevación) y centrado en la vista actual
    const VW=720,VH=380,pad=24,M=34,bb=[[-M,-M,0],[L+M,-M,0],[-M,W+M,0],[L+M,W+M,0],[-M,-M,H],[L+M,-M,H],[-M,W+M,H],[L+M,W+M,H]];
    const ext=P=>{const q=bb.map(x=>iso(x,P)),xs=q.map(a=>a[0]),ys=q.map(a=>a[1]);return [Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];};
    const fk=key+'|'+Math.round(EL);let s=FIT[fk];if(s)s=+s;
    if(!s){s=Infinity;for(let a=0;a<360;a+=30){const e=ext(cam(a,EL,1));s=Math.min(s,(VW-2*pad)/(e[1]-e[0]),(VH-2*pad)/(e[3]-e[2]));}FIT[fk]=s;}
    // escala de esta vista, con tope: así la vista de ¾ conserva su tamaño y al girar no hay saltos bruscos
    {const e=ext(cam(AZ,EL,1));s=Math.min(s*1.45,(VW-2*pad)/(e[1]-e[0]),(VH-2*pad)/(e[3]-e[2]));}
    const P=cam(AZ,EL,s);P.o=[0,0];const e0=ext(P);P.o=[VW/2-(e0[0]+e0[1])/2,VH/2-(e0[2]+e0[3])/2];
    const I=q=>iso(q,P),out=[];
    const ySide=(z,dy=0)=>SY>0?W-tum(z)+dy:tum(z)-dy;
    const sideD=(pts,closed=true,dy=.15)=>pathOf(pts.map(([x,z])=>I([x,ySide(z,dy),z])),closed);

    /* --- material de cada pedazo de carrocería --- */
    const mat=(x,z,reg)=>{if((x>L-f.bf&&z<f.bump)||(x<f.br&&z<f.bumpR))return 'trim';
      if(reg!=='mid'&&x>L-12&&z>f.lampZ[0]&&z<f.lampZ[1])return 'lamp';
      if(reg!=='mid'&&x<3&&z>f.tail[0]&&z<f.tail[1])return 'tail';
      return 'body';};

    /* --- malla: perfil × sección transversal con aristas redondeadas --- */
    const K=3,cs=[];for(let j=0;j<=K;j++){const ph=j/K*Math.PI/2;cs.push({sd:-1,dy:rc*(1-Math.cos(ph)),off:-rc*(1-Math.sin(ph)),reg:'far'});}
    for(let j=K;j>=0;j--){const ph=j/K*Math.PI/2;cs.push({sd:1,dy:rc*(1-Math.cos(ph)),off:-rc*(1-Math.sin(ph)),reg:'near'});}
    const pt=(i,q)=>{const [x,z]=ring[i],[nx,nz,m]=vn[i],X=x+nx*q.off*m,Z=z+nz*q.off*m,t=tum(Z);return [X,q.sd<0?q.dy+t:W-q.dy-t,Z];};
    const RN=ring.length,G=Array.from({length:RN},(_,i)=>cs.map(q=>pt(i,q))),quads=[];
    for(let i=0;i<RN;i++){if(p.isArch.has(i))continue;   // el interior del arco se sustituye por el hueco oscuro detrás de la llanta
      const i2=(i+1)%RN,en=norm([ring[i2][1]-ring[i][1],0,-(ring[i2][0]-ring[i][0])]);
      for(let j=0;j<cs.length-1;j++){const A=G[i][j],B=G[i2][j],C=G[i2][j+1],D=G[i][j+1];
        const reg=cs[j].reg===cs[j+1].reg?cs[j].reg:'mid';let n=norm(cross(sub(B,A),sub(D,A)));
        const ref=reg==='mid'?en:reg==='far'?[en[0]*.5,-1,en[2]*.5]:[en[0]*.5,1,en[2]*.5];if(dot(n,ref)<0)n=n.map(x=>-x);
        if(!facing(n,P))continue;const c=[(A[0]+B[0]+C[0]+D[0])/4,(A[1]+B[1]+C[1]+D[1])/4,(A[2]+B[2]+C[2]+D[2])/4];
        quads.push({d:pathOf([A,B,C,D].map(I),true),b:bright(n),z:depth(c,P),m:mat(c[0],c[2],reg)});}}
    quads.sort((a,b)=>a.z-b.z);
    // costado visible: perfil reducido por el radio de arista (con la caída del techo arriba de la cintura)
    const capPts=ring.map(([x,z],i)=>[x-vn[i][0]*rc*vn[i][2],z-vn[i][1]*rc*vn[i][2]]);
    const capLo=clipZ(capPts,f.belt,false),capHi=clipZ(capPts,f.belt,true);
    const capD=sideD(capLo,true,0)+(capHi.length?sideD(capHi,true,0):'');

    /* --- pintado de atrás hacia adelante --- */
    out.push(`<path class="an-halo" d="${pathOf([[-10,-8,0],[L+10,-8,0],[L+10,W+8,0],[-10,W+8,0]].map(I),true)}"/>`);
    const wsAt=z=>{const a=ring[at.wsB.m],b=ring[at.wsT.m];return a[0]+(b[0]-a[0])*(z-a[1])/(b[1]-a[1]);};
    const mx=wsAt(f.belt+8)-rc-4;
    const mirror=sd=>{const yb=sd>0?W-tum(f.belt+10):tum(f.belt+10),y0=sd>0?W+9:-16,y1=sd>0?W+16:-9,ya=sd>0?W+11:-11;
      return `<path class="an-l" d="${pathOf([I([mx+2,yb,f.belt+8]),I([mx-4,ya,f.belt+12])])}${pathOf([I([mx+2,yb,f.belt+26]),I([mx-4,ya,f.belt+24])])}"/>`+box(mx-10,mx-1,y0,y1,f.belt+2,f.belt+33,P,'trim');};
    out.push(mirror(-SY));
    // hueco de las ruedas del lado visible y las cuatro llantas (antes que la carrocería: la carrocería las tapa donde toca)
    const a0=Math.asin(Math.max(-1,Math.min(1,(f.zb-rw)/ra)));
    [xr,xf].forEach(xw=>{const o=[];for(let i=0;i<=18;i++){const a=Math.PI-a0-(Math.PI-2*a0)*i/18;o.push([xw+(ra+rc*.6)*Math.cos(a),rw+(ra+rc*.6)*Math.sin(a)]);}
      out.push(`<path class="an-well" d="${pathOf(o.map(([x,z])=>I([x,SY>0?W-rc-2:rc+2,z])),true)}"/>`);});
    const wheel=(xw,sd)=>{const yo=sd>0?W-3:3,y0=sd>0?yo-f.tw:yo,y1=sd>0?yo:yo+f.tw;let o=cylY(xw,rw,rw,y0,y1,P,'tire');
      if(sd!==SY)return o;
      const on=(r,dy=0,n=34)=>pathOf(circle(xw,rw,r,n).map(([x,z])=>I([x,yo+sd*dy,z])),true),at3=(x,z,dy)=>I([x,yo+sd*dy,z]);
      o+=fill(on(rw),'tire',bright([0,sd,0])*.9)+`<path class="an-l an-faint" d="${on(rw*.8,.05)}"/>`;
      if(f.rin==='acero'){o+=`<path class="an-rim" d="${on(rw*.6,.1)}"/><path class="an-rimin" d="${on(rw*.42,.15)}"/>`;
        for(let k=0;k<6;k++){const a=(k+.5)/6*2*Math.PI;o+=`<path class="an-well" d="${pathOf(circle(xw+Math.cos(a)*rw*.5,rw+Math.sin(a)*rw*.5,rw*.06,10).map(([x,z])=>at3(x,z,.2)),true)}"/>`;}
        o+=`<path class="an-rim" d="${on(rw*.2,.3,18)}"/>`;}
      else{o+=`<path class="an-rim" d="${on(rw*.66,.1)}"/>`;for(let k=0;k<8;k++){const a=k/8*2*Math.PI,b=a+.32,r0=rw*.28,r1=rw*.56;
          o+=`<path class="an-rimin" d="${pathOf([[r0,a],[r1,a],[r1,b],[r0,b]].map(([r,t])=>at3(xw+r*Math.cos(t),rw+r*Math.sin(t),.2)),true)}"/>`;}
        o+=`<path class="an-badge" d="${on(rw*.14,.3,16)}"/>`;}
      for(let k=0;k<f.lugs;k++){const a=k/f.lugs*2*Math.PI,c=at3(xw+Math.cos(a)*rw*.13,rw+Math.sin(a)*rw*.13,.4);o+=`<circle class="an-dot" cx="${t1(c[0])}" cy="${t1(c[1])}" r=".8"/>`;}
      return o;};
    [-SY,SY].forEach(sd=>[xr,xf].sort((a,b)=>depth([a,0,0],P)-depth([b,0,0],P)).forEach(xw=>out.push(wheel(xw,sd))));
    // contorno de silueta y carrocería
    out.push(`<path class="an-ol" d="${quads.map(q=>q.d).join('')}${capD}"/>`);
    out.push(quads.map(q=>fill(q.d,q.m,q.b)).join(''));
    out.push(fill(sideD(capLo,true,0),'body',bright([0,SY,0])),capHi.length?fill(sideD(capHi,true,0),'body',bright(norm([0,SY,f.tb/(H-f.belt)]))):'');

    /* --- detalles del costado visible, recortados a su silueta --- */
    const D=[],trimS=bright([0,SY,0]);
    D.push(fill(sideD([[L-f.bf-2,-5],[L+5,-5],[L+5,f.bump],[L-f.bf-2,f.bump]]),'trim',trimS));
    D.push(fill(sideD([[-5,-5],[f.br+2,-5],[f.br+2,f.bumpR],[-5,f.bumpR]]),'trim',trimS));
    D.push(`<path class="an-seam" d="${sideD([[L-f.bf-2,f.bump],[L+5,f.bump]],false)}${sideD([[-5,f.bumpR],[f.br+2,f.bumpR]],false)}"/>`);
    if(f.mold)D.push(fill(sideD([[f.br,f.mold[0]],[L-f.bf,f.mold[0]],[L-f.bf,f.mold[1]],[f.br,f.mold[1]]]),'trim',trimS*.95));
    const sl=f.side.map(([dx,z])=>[p.xAt(z)-rc+dx,z]);D.push(fill(sideD(sl),'lamp',.95),`<path class="an-l" d="${sideD(sl)}"/>`);
    D.push(fill(sideD([[-2,f.tail[0]],[rc+3,f.tail[0]+3],[rc+3,f.tail[1]-3],[-2,f.tail[1]]]),'tail',.85));
    const xB=L-f.xB,winTop=ring[at.wsT.m][1]-4,aX=z=>wsAt(z)-rc-7;
    D.push(`<path class="an-glass" d="${sideD([[xB+5,f.belt+2],[aX(f.belt+2)-2,f.belt+2],[aX(winTop),winTop],[xB+9,winTop],[xB+5,winTop-4]],true,.2)}"/>`);
    D.push(`<path class="an-refl" d="${sideD([[aX(f.belt+2)-14,f.belt+2],[aX(f.belt+2)-4,f.belt+2],[aX(winTop)-26,winTop],[aX(winTop)-38,winTop]],true,.25)}"/>`);
    const dF=xf-ra-3,doorTop=winTop+4;
    D.push(`<path class="an-seam" d="${sideD([[dF,f.zb+rc],[dF,rw+ra-2],[aX(f.belt)+3,f.belt],[aX(doorTop)+3,doorTop],[xB,doorTop],[xB,f.zb+rc]],false)}"/>`);
    D.push(fill(sideD([[xB-24,f.belt-12],[xB-10,f.belt-12],[xB-10,f.belt-8],[xB-24,f.belt-8]]),'trim',.7));
    if(SY>0){ // lado del pasajero: puerta corrediza con su riel
      const s0=xB-4,s1=xB-4-f.slide,sb=f.zb+rc+2,st=winTop-2;
      D.push(`<path class="an-seam" d="${sideD([[s0,sb+6],[s0,st-6],[s0-6,st],[s1+6,st],[s1,st-6],[s1,sb+6],[s1+6,sb],[s0-6,sb]],true)}"/>`);
      D.push(`<path class="an-seam" d="${sideD([[s1,f.trackZ],[rc+4,f.trackZ]],false)}"/><path class="an-l an-faint" d="${sideD([[s1,f.trackZ-2.5],[rc+4,f.trackZ-2.5]],false)}"/>`);
      D.push(fill(sideD([[s0-22,f.belt-12],[s0-8,f.belt-12],[s0-8,f.belt-8],[s0-22,f.belt-8]]),'trim',.7));}
    else{ // lado del conductor: tapa del tanque
      D.push(`<path class="an-seam" d="${sideD(circle(xr+ra+30,f.belt-34,6,16))}"/>`);}
    D.push(`<path class="an-lit" d="${sideD([[dF-16,rw+ra-8],[dF-8,rw+ra-8],[dF-8,rw+ra-4],[dF-16,rw+ra-4]])}"/>`);
    // franja ámbar e identificador de la unidad (librea LATTIMEX), escrito sobre el plano del costado
    const sz=f.belt-30;D.push(`<path class="an-lit" d="${sideD([[rc+6,sz],[xB-8,sz],[xB-8,sz+3.5],[rc+6,sz+3.5]])}"/>`);
    if(opt.id){const x0=SY>0?rc+12:rc+62,z0=sz+5,y=ySide(z0,.3),o=I([x0,y,z0]),u=sub(I([x0+SY,y,z0]),o),w=sub(I([x0,y,z0-1]),o);
      D.push(`<text class="an-txt" font-size="11" transform="matrix(${[u[0],u[1],w[0],w[1],o[0],o[1]].map(x=>+x.toFixed(4)).join(' ')})">${esc(opt.id)}</text>`);}
    out.push(`<clipPath id="${uid}c"><path d="${capD}"/></clipPath><g clip-path="url(#${uid}c)">${D.join('')}</g>`);
    out.push(`<path class="an-seam" d="${sideD(capPts,true,.1)}"/>`);

    /* --- frente: faros, parrilla, emblema, toma baja y placa (si se ve) --- */
    if(FRONT){const onFront=pts=>pts.map(([y,z])=>I([p.xAt(z)+.25,y,z]));
      f.front.forEach(e=>{const sets=e.mir?[e.p.map(([u,z])=>[W-rc-u,z]),e.p.map(([u,z])=>[rc+u,z])]:[e.p.map(([u,z])=>[W/2+u,z])];
        sets.forEach(q=>out.push(`<path class="${e.cls}" d="${pathOf(onFront(q),true)}"/>`));
        const hw=Math.max(...e.p.map(q=>Math.abs(q[0])));
        (e.bars||[]).forEach(z=>out.push(`<path class="an-l an-faint" d="${pathOf(onFront([[W/2-hw+6,z],[W/2+hw-6,z]]))}"/>`));
        (e.chrome||[]).forEach(z=>out.push(`<path class="an-chrome" d="${pathOf(onFront([[W/2-hw+3,z],[W/2+hw-3,z]]))}"/>`));});}
    /* --- atrás: puertas de dos hojas, calaveras, placa y tercer freno (si se ve) --- */
    else{const xR=z=>{let best=1e9;for(let i=0;i<RN;i++){const a=ring[i],b=ring[(i+1)%RN];if(a[0]>L*.4&&b[0]>L*.4)continue;if((a[1]-z)*(b[1]-z)<=0&&a[1]!==b[1]){const x=a[0]+(b[0]-a[0])*(z-a[1])/(b[1]-a[1]);if(x<best)best=x;}}return best>1e8?0:best;};
      const onRear=pts=>pathOf(pts.map(([y,z])=>I([xR(z)-.25,y,z])),true),zt=H-12,zd=f.bumpR+2;
      out.push(`<path class="an-seam" d="${pathOf([I([xR(zd)-.25,W/2,zd]),I([xR(zt)-.25,W/2,zt])])}${pathOf([I([xR(zt)-.25,rc+4,zt]),I([xR(zt)-.25,W-rc-4,zt])])}"/>`);
      [[rc+1,rc+13],[W-rc-13,W-rc-1]].forEach(([y0,y1])=>out.push(fill(onRear([[y0,f.tail[0]],[y1,f.tail[0]],[y1,f.tail[1]],[y0,f.tail[1]]]),'tail',.8)));
      out.push(fill(onRear([[W/2-14,H-8],[W/2+14,H-8],[W/2+14,H-5],[W/2-14,H-5]]),'tail',.9));
      out.push(fill(onRear([[W/2-16,zd+8],[W/2-6,zd+8],[W/2-6,zd+12],[W/2-16,zd+12]]),'trim',.6));
      out.push(`<path class="an-plate" d="${onRear([[W/2-24,f.bumpR-16],[W/2+24,f.bumpR-16],[W/2+24,f.bumpR-5],[W/2-24,f.bumpR-5]])}"/>`);}
    // parabrisas con reflejo y limpiadores (sólo si mira al observador)
    const wi=[];for(let i=at.wsB.m;i<=at.wsT.m;i++)wi.push(i);
    const A0=ring[wi[0]],B0=ring[wi[wi.length-1]],wl=Math.hypot(B0[0]-A0[0],B0[1]-A0[1]),wn=[(B0[1]-A0[1])/wl,-(B0[0]-A0[0])/wl];
    if(facing([wn[0],0,wn[1]],P)){
      const wP=(i,yy,o=.35)=>{const [x,z]=ring[i];return I([x+vn[i][0]*o,yy(z),z+vn[i][1]*o]);};
      out.push(`<path class="an-glass" d="${pathOf([...wi.map(i=>wP(i,z=>W-rc-3-tum(z))),...wi.slice().reverse().map(i=>wP(i,z=>rc+3+tum(z)))],true)}"/>`);
      const wb0=wi[0],wt0=wi[wi.length-1];
      out.push(`<path class="an-refl" d="${pathOf([wP(wb0,()=>W*.62,.5),wP(wb0,()=>W*.48,.5),wP(wt0,()=>W*.3,.5),wP(wt0,()=>W*.44,.5)],true)}${pathOf([wP(wb0,()=>W*.42,.5),wP(wb0,()=>W*.38,.5),wP(wt0,()=>W*.2,.5),wP(wt0,()=>W*.24,.5)],true)}"/>`);
      const wF=(t,y)=>I([A0[0]+(B0[0]-A0[0])*t+wn[0]*.7,y,A0[1]+(B0[1]-A0[1])*t+wn[1]*.7]);
      out.push(`<path class="an-l" d="${pathOf([wF(.05,W*.52),wF(.15,W*.84)])}${pathOf([wF(.05,W*.16),wF(.15,W*.46)])}"/>`);}
    // nervaduras del techo (techo alto)
    if(f.ribs){const xr0=ring[at.roofF.e][0]-8;for(let x=xr0;x>rc+14;x-=30)out.push(`<path class="an-l an-faint" d="${pathOf([I([x,rc+tum(H)+3,H+.2]),I([x,W-rc-tum(H)-3,H+.2])])}"/>`);}
    out.push(mirror(SY));

    /* --- caja de carga (rayos X): medidas interiores del fabricante; y, si se pasa, la caja usada en la corrida --- */
    const cajaD=(l,w,h,cls)=>{const y0=(W-w)/2,c=(x,y,z)=>I([cx0+x,y0+y,cz0+z]),E=[[[0,0,0],[l,0,0]],[[0,w,0],[l,w,0]],[[0,0,h],[l,0,h]],[[0,w,h],[l,w,h]],[[0,0,0],[0,w,0]],[[l,0,0],[l,w,0]],[[0,0,h],[0,w,h]],[[l,0,h],[l,w,h]],[[0,0,0],[0,0,h]],[[l,0,0],[l,0,h]],[[0,w,0],[0,w,h]],[[l,w,0],[l,w,h]]];
      const ys=SY>0?w:0;return `<path class="${cls}-f" d="${pathOf([c(0,ys,0),c(l,ys,0),c(l,ys,h),c(0,ys,h)],true)}${pathOf([c(0,0,h),c(l,0,h),c(l,w,h),c(0,w,h)],true)}"/><path class="${cls}" d="${E.map(([a,b])=>pathOf([c(...a),c(...b)])).join('')}"/>`;};
    out.push(`<g class="an-cargo"${opt.caja===false?' hidden':''}>${cajaD(cL,cW,cH,'an-x')}${opt.corrida?cajaD(Math.min(opt.corrida[0],cL+40),opt.corrida[1],opt.corrida[2],'an-run'):''}</g>`);
    /* --- cotas exteriores (mm del fabricante), del lado que se ve --- */
    const dim=(a,b,ea,eb,txt,off,anchor)=>{const A=I(a),B=I(b),m=[(A[0]+B[0])/2,(A[1]+B[1])/2],sg=(u,w)=>pathOf([I(u),I(w)]),an=anchor||(m[0]<VW/2-40?'end':m[0]>VW/2+40?'start':'middle');
      const dx=an==='end'?-8:an==='start'?8:0;
      return `<path class="an-dim" d="${pathOf([A,B])}${ea?sg(ea[0],ea[1]):''}${eb?sg(eb[0],eb[1]):''}"/><circle class="an-dimdot" cx="${t1(A[0])}" cy="${t1(A[1])}" r="1.6"/><circle class="an-dimdot" cx="${t1(B[0])}" cy="${t1(B[1])}" r="1.6"/><text class="an-dimt" x="${t1(m[0]+dx+off[0])}" y="${t1(m[1]+off[1])}" text-anchor="${an}">${txt}</text>`;};
    const yS=SY>0?W:0,oS=SY,xE=FRONT?L:0,oE=FRONT?1:-1,xH=FRONT?0:L,oH=-oE;
    if(Math.abs(sA)>.2)out.push(dim([0,yS+oS*30,0],[L,yS+oS*30,0],[[0,yS+oS*4,0],[0,yS+oS*34,0]],[[L,yS+oS*4,0],[L,yS+oS*34,0]],`LARGO ${nf(v.ext[0])} mm`,[0,16],'middle'));
    out.push(dim([xH+oH*28,yS,0],[xH+oH*28,yS,H],[[xH+oH*4,yS,H],[xH+oH*32,yS,H]],null,`ALTO ${nf(v.ext[2])}`,[0,4]));
    if(Math.abs(cA)>.2)out.push(dim([xE+oE*26,0,0],[xE+oE*26,W,0],[[xE+oE*4,0,0],[xE+oE*30,0,0]],[[xE+oE*4,W,0],[xE+oE*30,W,0]],`ANCHO ${nf(v.ext[1])}${v.anchoConEspejos?' c/espejos':''}`,[0,10]));
    return `<svg class="an-svg" viewBox="0 0 ${VW} ${VH}" role="img" aria-label="${esc(v.marca+' '+v.modelo)}: ${nf(v.ext[0])} × ${nf(v.ext[1])} × ${nf(v.ext[2])} mm"><defs><filter id="anblur" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="7"/></filter></defs>${out.join('')}</svg>`;
  }
  return {VANS,vanSvg,cam,iso,depth};
})();
