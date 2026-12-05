/* LATTIMEX Planner · (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE). */
/* COPIA DE PROTOTIPO de planner/iso3d.js (no sustituye al original hasta que el autor apruebe el diseño).
   Único cambio: las cajas se pintan como paquetes al estilo Anatomy (wheresryan22/anatomy, MIT): cartón en tres
   tonos, cinta, etiqueta del color de su parada y cinta naranja si son frágiles (función paquete, opt.style).
   Vista isométrica 3D del acomodo de carga (misma que la demo de lattimex.com).
   Orden de dibujo exacto: pares traslapados en pantalla se resuelven con un rayo al centro de la
   intersección; los ciclos de oclusión se rompen partiendo cajas en piezas sin costuras visibles. */
window.LtxIso=(function(){
  'use strict';
  var norm=function(v){var n=Math.hypot(v[0],v[1],v[2]);return v.map(function(c){return c/n;});};
  var dot=function(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];};
  /* Cámara giratoria (prototipo, 23-nov): F = dirección hacia el observador por azimut y elevación. VIEW0 = vista original. */
  var F,Rv,Uv,D2R=Math.PI/180;
  var VIEW0=[Math.atan2(-0.82,0.5)/D2R,Math.asin(0.62/Math.hypot(0.5,0.82,0.62))/D2R];
  function setView(az,el){el=Math.max(5,Math.min(85,el));var a=az*D2R,e=el*D2R;F=[Math.cos(e)*Math.cos(a),Math.cos(e)*Math.sin(a),Math.sin(e)];
    Rv=norm([-F[1],F[0],0]);Uv=norm([-F[2]*F[0],-F[2]*F[1],1-F[2]*F[2]]);}
  setView(VIEW0[0],VIEW0[1]);
  var P=function(x,y,z){return [dot([x,y,z],Rv),-dot([x,y,z],Uv)];};
  var GRAD=['#f59e0b','#e0662f','#8b5cf6','#2747d9'];
  var hex=function(h){return [1,3,5].map(function(i){return parseInt(h.slice(i,i+2),16);});};
  var toHex=function(c){return '#'+c.map(function(v){return Math.max(0,Math.min(255,Math.round(v))).toString(16).padStart(2,'0');}).join('');};
  function gradColor(t){var s=Math.min(GRAD.length-1.0001,Math.max(0,t)*(GRAD.length-1)),i=Math.floor(s),f=s-i,a=hex(GRAD[i]),b=hex(GRAD[i+1]);return a.map(function(v,k){return v+(b[k]-v)*f;});}
  var shade=function(c,k){return toHex(k>=0?c.map(function(v){return v+(255-v)*k;}):c.map(function(v){return v*(1+k);}));};
  var esc=function(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});};

  function cross(o,a,b){return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]);}
  function hull(pts){
    pts=pts.slice().sort(function(a,b){return a[0]-b[0]||a[1]-b[1];});
    var lo=[],up=[],i;
    for(i=0;i<pts.length;i++){while(lo.length>1&&cross(lo[lo.length-2],lo[lo.length-1],pts[i])<=0)lo.pop();lo.push(pts[i]);}
    for(i=pts.length-1;i>=0;i--){while(up.length>1&&cross(up[up.length-2],up[up.length-1],pts[i])<=0)up.pop();up.push(pts[i]);}
    return lo.slice(0,-1).concat(up.slice(0,-1));
  }
  function clip(subj,win){
    var out=subj;
    for(var i=0;i<win.length&&out.length;i++){
      var a=win[i],b=win[(i+1)%win.length],inp=out;out=[];
      for(var j=0;j<inp.length;j++){
        var p=inp[j],q=inp[(j+1)%inp.length],d1=cross(a,b,p),d2=cross(a,b,q),pi=d1>1e-9,qi=d2>1e-9;
        if(pi)out.push(p);
        if(pi!==qi){var t=d1/(d1-d2);out.push([p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t]);}
      }
    }
    return out;
  }
  function area(pg){var s=0;for(var i=0;i<pg.length;i++){var q=pg[(i+1)%pg.length];s+=pg[i][0]*q[1]-q[0]*pg[i][1];}return Math.abs(s)/2;}
  function prof(b,sx,sy){
    var t0=-1e12,t1=1e12,lo=[b.x,b.y,b.z],hi=[b.x+b.l,b.y+b.w,b.z+b.h];
    for(var d=0;d<3;d++){
      var o=sx*Rv[d]-sy*Uv[d],f=F[d];
      if(Math.abs(f)<1e-12){if(o<lo[d]||o>hi[d])return null;continue;}
      var a=(lo[d]-o)/f,c=(hi[d]-o)/f;if(a>c){var tmp=a;a=c;c=tmp;}
      t0=Math.max(t0,a);t1=Math.min(t1,c);
    }
    return t0<=t1+1e-6?t1:null;
  }
  function sil(b){
    var pts=[];[0,b.l].forEach(function(dx){[0,b.w].forEach(function(dy){[0,b.h].forEach(function(dz){pts.push(P(b.x+dx,b.y+dy,b.z+dz));});});});
    var hl=hull(pts);
    return {hl:hl,x0:Math.min.apply(null,hl.map(function(p){return p[0];})),x1:Math.max.apply(null,hl.map(function(p){return p[0];})),
            y0:Math.min.apply(null,hl.map(function(p){return p[1];})),y1:Math.max.apply(null,hl.map(function(p){return p[1];}))};
  }
  function grafo(pcs){
    var S=pcs.map(sil),n=pcs.length,adj=pcs.map(function(){return [];});
    for(var i=0;i<n;i++)for(var j=i+1;j<n;j++){
      var a=S[i],b=S[j];
      if(a.x1<=b.x0||b.x1<=a.x0||a.y1<=b.y0||b.y1<=a.y0)continue;
      var pg=clip(a.hl,b.hl);if(pg.length<3||area(pg)<1e-3)continue;
      var cx=0,cy=0;pg.forEach(function(p){cx+=p[0];cy+=p[1];});cx/=pg.length;cy/=pg.length;
      var ta=prof(pcs[i],cx,cy),tb=prof(pcs[j],cx,cy);
      if(ta===null||tb===null||Math.abs(ta-tb)<1e-9)continue;
      if(ta<tb)adj[i].push(j);else adj[j].push(i);
    }
    return adj;
  }
  function ciclos(adj){
    var n=adj.length,idx=new Array(n).fill(-1),low=new Array(n),on=new Array(n).fill(false),st=[],out=new Set(),c=0;
    function visit(v){
      idx[v]=low[v]=c++;st.push(v);on[v]=true;
      adj[v].forEach(function(w){if(idx[w]<0){visit(w);low[v]=Math.min(low[v],low[w]);}else if(on[w])low[v]=Math.min(low[v],idx[w]);});
      if(low[v]===idx[v]){var comp=[],w;do{w=st.pop();on[w]=false;comp.push(w);}while(w!==v);if(comp.length>1)comp.forEach(function(x){out.add(x);});}
    }
    for(var v=0;v<n;v++)if(idx[v]<0)visit(v);
    return out;
  }
  function ordenDibujo(B){
    var pcs=B.map(function(b){return Object.assign({},b,{o:b});}),adj=grafo(pcs);
    for(var it=0;it<8;it++){
      var cyc=ciclos(adj);if(!cyc.size)break;
      var next=[];
      pcs.forEach(function(p,i){
        if(!cyc.has(i)){next.push(p);return;}
        var d=p.l>=p.w&&p.l>=p.h?'l':p.w>=p.h?'w':'h',ax={l:'x',w:'y',h:'z'}[d],half=p[d]/2,a=Object.assign({},p),b=Object.assign({},p);
        a[d]=half;b[d]=half;b[ax]=p[ax]+half;next.push(a,b);
      });
      pcs=next;adj=grafo(pcs);
    }
    var n=pcs.length,indeg=new Array(n).fill(0);adj.forEach(function(l){l.forEach(function(j){indeg[j]++;});});
    var depth=function(b){return dot([b.x+b.l/2,b.y+b.w/2,b.z+b.h/2],F);},ready=[],order=[];
    for(var i=0;i<n;i++)if(!indeg[i])ready.push(i);
    while(ready.length){ready.sort(function(p,q){return depth(pcs[q])-depth(pcs[p]);});var k=ready.pop();order.push(k);adj[k].forEach(function(j){if(!--indeg[j])ready.push(j);});}
    if(order.length<n)for(i=0;i<n;i++)if(order.indexOf(i)<0)order.push(i);
    return {pcs:pcs,order:order};
  }

  // boxes: [{k,x,y,z,l,w,h,rank,tip}] · cargo: [L,W,H] · stops: número de paradas (degradado de color)
  function render(boxes,cargo,opt){ // opt.view = [azimut, elevación] en grados (opcional)
    opt=opt||{};
    setView(opt.view?opt.view[0]:VIEW0[0],opt.view?opt.view[1]:VIEW0[1]);
    var SX=F[0]>0?1:-1,SYv=F[1]<0?-1:1;   // caras visibles: x+ (puerta) o x− (cabina); y− o y+
    var L=cargo[0],W=cargo[1],H=cargo[2],n=Math.max(2,opt.stops||2),dark=!!opt.dark;
    var fr=opt.frame||cargo,corners=[];
    [0,fr[0]].forEach(function(x){[0,fr[1]].forEach(function(y){[0,fr[2]].forEach(function(z){corners.push(P(x,y,z));});});});
    var minX=Math.min.apply(null,corners.map(function(c){return c[0];})),maxX=Math.max.apply(null,corners.map(function(c){return c[0];}));
    var minY=Math.min.apply(null,corners.map(function(c){return c[1];})),maxY=Math.max.apply(null,corners.map(function(c){return c[1];}));
    if(opt.view){ // lienzo fijo al girar: el ancho máximo es la diagonal de la planta; el alto depende de la elevación
      var Dg=Math.hypot(fr[0],fr[1]),sE=F[2],cE=Math.sqrt(1-sE*sE),cc=P(fr[0]/2,fr[1]/2,fr[2]/2),hx=Dg/2,hy=(Dg*sE+fr[2]*cE)/2;
      minX=cc[0]-hx;maxX=cc[0]+hx;minY=cc[1]-hy-6;maxY=cc[1]+hy+6;}
    var pad=(opt.pad||16)+(opt.cotas?34:0),s=opt.scale||1.4,vw=(maxX-minX)*s+pad*2,vh=(maxY-minY)*s+pad*2;
    var Q=function(x,y,z){var p=P(x,y,z);return [(p[0]-minX)*s+pad,(p[1]-minY)*s+pad];};
    var poly=function(pts){return pts.map(function(p){return p[0].toFixed(1)+','+p[1].toFixed(1);}).join(' ');};
    var seg=function(a,b){var p=Q.apply(null,a),q=Q.apply(null,b);return 'M'+p[0].toFixed(1)+' '+p[1].toFixed(1)+'L'+q[0].toFixed(1)+' '+q[1].toFixed(1);};
    var wall=dark?'rgba(122,162,255,.07)':'rgba(13,22,40,.045)',edge=dark?'rgba(154,170,210,.55)':'rgba(13,22,40,.45)',grid=dark?'rgba(122,162,255,.12)':'rgba(13,22,40,.08)';
    var out='<svg viewBox="0 0 '+vw.toFixed(0)+' '+vh.toFixed(0)+'" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+esc(opt.label||'Acomodo 3D')+'">';
    // opt.tint: caja de carga vacía en color sólido (tarjetas de flota), con caras sombreadas.
    var tint=opt.tint?hex(opt.tint):null,rgba=function(a){return 'rgba('+tint.join(',')+','+a+')';};
    var walls=tint?[rgba(.30),rgba(.16),rgba(.22)]:[wall,wall,wall];
    if(tint){edge=shade(tint,-.25);grid=rgba(.35);}
    var XW=SX>0?0:L,YW=SYv<0?W:0;   // pared del fondo en x y en y (las del lado del observador no se pintan)
    out+='<polygon points="'+poly([Q(0,0,0),Q(L,0,0),Q(L,W,0),Q(0,W,0)])+'" fill="'+walls[0]+'"/>';
    out+='<polygon points="'+poly([Q(XW,0,0),Q(XW,W,0),Q(XW,W,H),Q(XW,0,H)])+'" fill="'+walls[1]+'"/>';
    out+='<polygon points="'+poly([Q(0,YW,0),Q(L,YW,0),Q(L,YW,H),Q(0,YW,H)])+'" fill="'+walls[2]+'"/>';
    var g='';for(var x=50;x<L;x+=50)g+=seg([x,0,0],[x,W,0]);for(var y=50;y<W;y+=50)g+=seg([0,y,0],[L,y,0]);
    out+='<path d="'+g+'" stroke="'+grid+'" stroke-width="1" fill="none"/>';
    var EDG=[],cn=[[0,0,0],[L,0,0],[0,W,0],[L,W,0],[0,0,H],[L,0,H],[0,W,H],[L,W,H]];
    for(var a1=0;a1<8;a1++)for(var b1=a1+1;b1<8;b1++){var df=[0,1,2].filter(function(d){return cn[a1][d]!==cn[b1][d];});if(df.length===1)EDG.push([cn[a1],cn[b1]]);}
    var atrasE=function(e){return (e[0][0]===XW&&e[1][0]===XW)||(e[0][1]===YW&&e[1][1]===YW);};
    out+='<path d="'+EDG.filter(atrasE).map(function(e){return seg(e[0],e[1]);}).join('')+'" stroke="'+edge+'" stroke-width="'+(tint?2:1.2)+'" stroke-linejoin="round" fill="none"/>';
    var r=ordenDibujo(boxes),sk=dark?'rgba(7,13,25,.6)':'rgba(13,22,40,.38)',paq=opt.style!=='color';
    // Paquetes al estilo Anatomy: cartón en tres tonos por la dirección de la luz (tapa, frente, costado), cinta,
    // etiqueta con el color de su parada y cinta naranja si es frágil. opt.style='color' conserva la vista anterior.
    var KR=dark?['#A98B63','#8C704D','#735B3D']:['#E6CB9E','#D2AC77','#B98F5D'];
    var eq=function(u,v){return Math.abs(u-v)<1e-6;},P4=function(a){return '<polygon points="'+poly(a.map(function(v){return Q.apply(null,v);}))+'"';};
    function paquete(p,o,c){
      var d='',top=o.z+o.h,tw=Math.min(9,o.w*.2),yc=o.y+o.w/2,ty0=Math.max(p.y,yc-tw/2),ty1=Math.min(p.y+p.w,yc+tw/2);
      var tape=o.fragile?(dark?'#F28B3C':'#E0662F'):(dark?'rgba(40,28,14,.38)':'rgba(120,84,40,.26)');
      if(eq(p.z+p.h,top)&&ty1>ty0)d+=P4([[p.x,ty0,top],[p.x+p.l,ty0,top],[p.x+p.l,ty1,top],[p.x,ty1,top]])+' fill="'+tape+'"/>';
      var X=o.x+o.l,XE=SX>0?X:o.x,zz=Math.max(p.z,top-Math.min(o.h*.45,20)),z1=Math.min(p.z+p.h,top);
      if((SX>0?eq(p.x+p.l,X):eq(p.x,o.x))&&ty1>ty0&&z1>zz)d+=P4([[XE,ty0,zz],[XE,ty1,zz],[XE,ty1,z1],[XE,ty0,z1]])+' fill="'+tape+'"/>';
      var YL=SYv<0?o.y:o.y+o.w;   // la etiqueta va en el costado largo que se ve
      if((SYv<0?eq(p.y,o.y):eq(p.y+p.w,o.y+o.w))&&o.l>=12&&o.h>=9){
        var lw=Math.min(o.l*.45,28),lh=Math.min(o.h*.55,17),mx=Math.min(4,o.l*.08),mz=Math.min(4,o.h*.12);
        var x0=Math.max(p.x,X-mx-lw),x1=Math.min(p.x+p.l,X-mx),zb=Math.max(p.z,top-mz-lh),zt=Math.min(p.z+p.h,top-mz),zm=Math.max(zb,Math.min(zt,top-mz-lh*.38));
        if(x1>x0&&zt>zb){
          d+=P4([[x0,YL,zb],[x1,YL,zb],[x1,YL,zt],[x0,YL,zt]])+' fill="'+(dark?'#E8EDF7':'#FFFFFF')+'"/>';
          if(zt>zm)d+=P4([[x0,YL,zm],[x1,YL,zm],[x1,YL,zt],[x0,YL,zt]])+' fill="'+toHex(c)+'"/>';
          var bc='';for(var b=0;b<5;b++){var bx=X-mx-lw*(.18+b*.15);if(bx>x0&&bx<x1&&zm-1>top-mz-lh+1)bc+=seg([bx,YL,Math.max(zb,top-mz-lh+1.5)],[bx,YL,Math.min(zm-1,zt)]);}
          if(bc)d+='<path d="'+bc+'" stroke="#0D1628" stroke-width="'+(lw>18?.9:.6)+'" fill="none"/>';
        }
      }
      return d;
    }
    out+=r.order.map(function(i){
      var p=r.pcs[i],o=p.o,c=gradColor((o.rank-1)/(n-1)),x=p.x,y=p.y,z=p.z,l=p.l,w=p.w,h=p.h;
      var cf=paq?[KR[1],KR[2],KR[0]]:[shade(c,0),shade(c,-.24),shade(c,.3)];
      var yf=SYv<0?y:y+w,xf=SX>0?x+l:x;
      var faces=[[[x,yf,z],[x+l,yf,z],[x+l,yf,z+h],[x,yf,z+h],cf[0]],[[xf,y,z],[xf,y+w,z],[xf,y+w,z+h],[xf,y,z+h],cf[1]],[[x,y,z+h],[x+l,y,z+h],[x+l,y+w,z+h],[x,y+w,z+h],cf[2]]];
      var lo=[o.x,o.y,o.z],hi=[o.x+o.l,o.y+o.w,o.z+o.h];
      var real=function(u,v){return [0,1,2].filter(function(d){return eq(u[d],v[d]);}).every(function(d){return eq(u[d],lo[d])||eq(u[d],hi[d]);});};
      var edges='';faces.forEach(function(f){for(var e=0;e<4;e++){var u=f[e],v=f[(e+1)%4];if(real(u,v))edges+=seg(u,v);}});
      return '<g class="bx'+(opt.hidden?' off':'')+'" data-k="'+o.k+'" data-rank="'+o.rank+'"><title>'+esc(o.tip||'')+'</title>'+
        faces.map(function(f){return '<polygon points="'+poly(f.slice(0,4).map(function(v){return Q.apply(null,v);}))+'" fill="'+f[4]+'" stroke="'+f[4]+'" stroke-width=".6" stroke-linejoin="round"/>';}).join('')+
        (paq?paquete(p,o,c):'')+'<path d="'+edges+'" stroke="'+(paq?(dark?'rgba(20,14,6,.75)':'rgba(80,54,24,.55)'):sk)+'" stroke-width="'+(paq?.6:.7)+'" fill="none" stroke-linecap="round"/></g>';
    }).join('');
    out+='<path d="'+EDG.filter(function(e){return !atrasE(e);}).map(function(e){return seg(e[0],e[1]);}).join('')+'" stroke="'+edge+'" stroke-width="'+(tint?1.8:1.2)+'" stroke-dasharray="'+(tint?'5 4':'4 4')+'" fill="none"/>';
    if(opt.cotas){ // 2.0.5: cotas de la caja (largo, ancho y alto interiores en cm) sobre las aristas del lado del observador
      var XO=SX>0?L:0,YO=SYv<0?0:W,sx=XO===L?1:-1,sy=YO===0?-1:1,o=Math.max(10,.07*Math.max(L,W,H)),cc=dark?'#9fb4ff':'#2747d9';
      var nf=function(v){return (Math.round(v*10)/10).toLocaleString((window.I18N?I18N.loc:'es-MX'))+' cm';};
      var cota=function(a,b,dv,txt){var a2=[a[0]+dv[0],a[1]+dv[1],a[2]+dv[2]],b2=[b[0]+dv[0],b[1]+dv[1],b[2]+dv[2]],m=Q((a2[0]+b2[0])/2,(a2[1]+b2[1])/2,(a2[2]+b2[2])/2);   // texto sobre la línea, con halo
        return '<path d="'+seg(a,a2)+seg(b,b2)+'" stroke="'+cc+'" stroke-width=".8" opacity=".55" fill="none"/><path d="'+seg(a2,b2)+'" stroke="'+cc+'" stroke-width="1.3" fill="none"/>'+
          [a2,b2].map(function(v){var q=Q.apply(null,v);return '<circle cx="'+q[0].toFixed(1)+'" cy="'+q[1].toFixed(1)+'" r="2.2" fill="'+cc+'"/>';}).join('')+
          '<text class="cota" x="'+m[0].toFixed(0)+'" y="'+(m[1]+4).toFixed(0)+'" text-anchor="middle" font-size="12" font-weight="700" fill="'+cc+'" font-family="Cascadia Code,Consolas,monospace" stroke="'+(dark?'#0c1528':'#ffffff')+'" stroke-width="7" paint-order="stroke" stroke-linejoin="round">'+txt+'</text>';};
      out+='<g class="cotas" aria-hidden="true">'+cota([0,YO,0],[L,YO,0],[0,sy*o,0],'Largo '+nf(L))+cota([XO,0,0],[XO,W,0],[sx*o,0,0],'Ancho '+nf(W))+
        cota([XO,YO,0],[XO,YO,H],[sx*o*.7,sy*o*.7,0],'Alto '+nf(H))+'</g>';
    }
    if(opt.labels!==false){
      var d=opt.cotas?Q(L,W/2,H):Q(L,W/2,0),c0=Q(0,0,H);   // con cotas, PUERTA va arriba para no taparlas
      out+='<text x="'+(d[0]+8).toFixed(0)+'" y="'+(d[1]+(opt.cotas?-8:14)).toFixed(0)+'" font-size="11" font-weight="800" fill="'+(dark?'#fbbf4a':'#b45309')+'" font-family="Cascadia Code,Consolas,monospace" letter-spacing="1" stroke="'+(dark?'#0c1528':'#ffffff')+'" stroke-width="3" paint-order="stroke" stroke-linejoin="round">PUERTA</text>';
      out+='<text x="'+c0[0].toFixed(0)+'" y="'+(c0[1]-8).toFixed(0)+'" font-size="11" font-weight="800" fill="'+(dark?'#9aa6bf':'#5f6779')+'" font-family="Cascadia Code,Consolas,monospace" letter-spacing="1" stroke="'+(dark?'#0c1528':'#ffffff')+'" stroke-width="3" paint-order="stroke" stroke-linejoin="round">CABINA</text>';
    }
    return out+'</svg>';
  }

  // Animación de carga en el orden en que el empacador colocó las cajas (índice k).
  function loader(root,n,onStep,onDone){
    var k=0,timer=null,playing=false;
    function show(upTo){k=upTo;root.querySelectorAll('.bx').forEach(function(g){g.classList.toggle('off',+g.dataset.k>=upTo);});if(onStep)onStep(k);}
    function step(){if(k>=n){playing=false;if(onDone)onDone();return;}show(k+1);timer=setTimeout(step,k<10?140:k<40?60:30);}
    return {
      play:function(from){clearTimeout(timer);playing=true;if(from!==undefined)show(from);timer=setTimeout(step,200);},
      pause:function(){clearTimeout(timer);playing=false;},
      set:function(v){clearTimeout(timer);playing=false;show(v);},
      get playing(){return playing;},get k(){return k;}
    };
  }
  function verify(boxes,cargo){
    var L=cargo[0],W=cargo[1],H=cargo[2],e=1e-6,over=0,out=0,minSup=1;
    boxes.forEach(function(a,i){
      if(a.x<-e||a.y<-e||a.z<-e||a.x+a.l>L+e||a.y+a.w>W+e||a.z+a.h>H+e)out++;
      var sup=0;
      boxes.forEach(function(b,j){
        if(j===i)return;
        var ox=Math.min(a.x+a.l,b.x+b.l)-Math.max(a.x,b.x),oy=Math.min(a.y+a.w,b.y+b.w)-Math.max(a.y,b.y);
        if(j<i&&ox>e&&oy>e&&Math.min(a.z+a.h,b.z+b.h)-Math.max(a.z,b.z)>e)over++;
        if(a.z>e&&Math.abs(b.z+b.h-a.z)<1e-3&&ox>0&&oy>0)sup+=ox*oy;
      });
      if(a.z>e)minSup=Math.min(minSup,sup/(a.l*a.w));
    });
    return {over:over,out:out,minSup:minSup};
  }
  return {render:render,loader:loader,verify:verify,VIEW0:VIEW0,color:function(t){return toHex(gradColor(t));}};
})();
