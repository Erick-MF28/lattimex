/* Comercial Planner v2.0 · caricaturas de operarios (SVG generado; no son fotos de nadie).
   Los rasgos salen de un número guardado por operario (avatar_seed), nunca de su nombre: «Cambiar caricatura» elige
   otro. Uniforme azul noche con franja ámbar de la identidad v3; algunos llevan gorra LATTIMEX. */
window.LtxAvatar=(function(){
  'use strict';
  const PIEL=['#F6D3B3','#EDBB92','#D9A06F','#C08552','#9C6A42','#6E4A2E'];
  const PELO=['#1E1A17','#3B2A20','#5A3B26','#8A5A35','#B8863B','#6F6F73','#C9C6C0'];
  const FONDO=['#E1E5FF','#FFEEDE','#DFF5EC','#F1E7FF','#FCE8E6','#E6F1FA'];
  const rnd=s=>{let x=(s>>>0)||1;return ()=>{x^=x<<13;x>>>=0;x^=x>>>17;x^=x<<5;x>>>=0;return x/4294967296;};};
  const pick=(r,a)=>a[Math.floor(r()*a.length)];

  function svg(seed,o={}){
    const r=rnd(Number(seed)*2654435761+7),size=o.size||96,uid='av'+Math.floor(r()*1e9);
    const piel=pick(r,PIEL),pelo=pick(r,PELO),fondo=pick(r,FONDO);
    const peinado=pick(r,['corto','rapado','rizado','largo','coleta','copete','calvo']);
    const gorra=r()<.3,lentes=r()<.28,vello=r()<.4?pick(r,['bigote','barba','candado']):'';
    const ceja=pick(r,['recta','arco','gruesa']),boca=pick(r,['sonrisa','abierta','media']);
    const cara=pick(r,['ovalo','redonda','cuadrada']);
    const rx=cara==='redonda'?27:cara==='cuadrada'?26:25,ry=cara==='redonda'?28:31;
    const P=[];
    P.push(`<circle cx="60" cy="60" r="58" fill="${fondo}"/>`);
    // pelo de atrás (largo y coleta)
    if(peinado==='largo')P.push(`<path d="M32 52 Q30 98 44 104 L76 104 Q90 98 88 52 Z" fill="${pelo}"/>`);
    if(peinado==='coleta')P.push(`<path d="M84 40 Q102 50 94 76 Q90 66 86 58 Z" fill="${pelo}"/>`);
    // uniforme: hombros, cuello y franja ámbar
    P.push(`<path d="M18 118 Q20 90 46 84 L74 84 Q100 90 102 118 Z" fill="#1D2A4A"/>`,
      `<path d="M46 84 L60 98 L74 84" fill="none" stroke="#F59E0B" stroke-width="4" stroke-linejoin="round"/>`,
      `<rect x="70" y="100" width="14" height="5" rx="1.5" fill="#F59E0B"/>`);
    P.push(`<rect x="52" y="72" width="16" height="16" rx="6" fill="${piel}"/>`,
      `<path d="M52 82 Q60 88 68 82" fill="rgba(0,0,0,.12)"/>`);
    // cabeza y orejas
    P.push(`<ellipse cx="${60-rx}" cy="58" rx="5" ry="7" fill="${piel}"/><ellipse cx="${60+rx}" cy="58" rx="5" ry="7" fill="${piel}"/>`);
    P.push(cara==='cuadrada'?`<rect x="${60-rx}" y="${54-ry}" width="${2*rx}" height="${2*ry}" rx="16" fill="${piel}"/>`
      :`<ellipse cx="60" cy="54" rx="${rx}" ry="${ry}" fill="${piel}"/>`);
    // pelo de arriba
    const top={corto:`M${35} 46 Q36 22 60 21 Q84 22 85 46 Q78 34 60 33 Q42 34 35 46 Z`,
      rapado:`M${37} 40 Q40 24 60 24 Q80 24 83 40 Q72 31 60 31 Q48 31 37 40 Z`,
      rizado:`M33 48 Q28 30 40 24 Q44 14 56 18 Q64 10 74 18 Q88 18 88 34 Q94 42 86 50 Q82 36 60 34 Q40 36 33 48 Z`,
      largo:`M34 50 Q32 22 60 20 Q88 22 86 50 Q80 32 60 31 Q44 31 34 50 Z`,
      coleta:`M34 48 Q34 22 60 21 Q86 22 86 48 Q78 32 60 32 Q42 32 34 48 Z`,
      copete:`M35 46 Q34 26 52 20 Q66 12 80 22 Q88 30 85 46 Q80 30 64 32 Q50 30 35 46 Z`,
      calvo:`M38 34 Q44 28 50 30 M82 34 Q76 28 70 30`}[peinado];
    P.push(peinado==='calvo'?`<path d="${top}" fill="none" stroke="${pelo}" stroke-width="4" stroke-linecap="round"/>`:`<path d="${top}" fill="${pelo}"/>`);
    if(gorra)P.push(`<path d="M33 40 Q34 16 60 16 Q86 16 87 40 Z" fill="#F59E0B"/>`,`<path d="M58 38 Q84 36 98 44 Q80 47 58 44 Z" fill="#B45309"/>`,
      `<circle cx="60" cy="18" r="2.5" fill="#B45309"/>`,`<rect x="50" y="26" width="20" height="5" rx="1" fill="#1D2A4A"/>`);
    // cejas
    const cj={recta:'M44 45 L54 44 M66 44 L76 45',arco:'M43 46 Q49 41 55 45 M65 45 Q71 41 77 46',gruesa:'M43 45 Q49 42 55 44 M65 44 Q71 42 77 45'}[ceja];
    P.push(`<path d="${cj}" fill="none" stroke="${peinado==='calvo'?'#3B2A20':pelo}" stroke-width="${ceja==='gruesa'?4:3}" stroke-linecap="round"/>`);
    // ojos
    P.push(`<ellipse cx="49" cy="52" rx="4" ry="5" fill="#fff"/><ellipse cx="71" cy="52" rx="4" ry="5" fill="#fff"/>`,
      `<circle cx="49.6" cy="53" r="2.6" fill="#2A2320"/><circle cx="71.6" cy="53" r="2.6" fill="#2A2320"/>`,
      `<circle cx="50.5" cy="52" r=".9" fill="#fff"/><circle cx="72.5" cy="52" r=".9" fill="#fff"/>`);
    if(lentes)P.push(`<g fill="none" stroke="#1D2A4A" stroke-width="2.2"><rect x="40" y="45" width="18" height="14" rx="5"/><rect x="62" y="45" width="18" height="14" rx="5"/><path d="M58 51 L62 51"/></g>`);
    // nariz, mejillas, boca
    P.push(`<path d="M60 55 Q57 63 60 65 Q62 65 63 64" fill="none" stroke="rgba(0,0,0,.28)" stroke-width="2" stroke-linecap="round"/>`,
      `<circle cx="42" cy="64" r="4" fill="#E8836B" opacity=".25"/><circle cx="78" cy="64" r="4" fill="#E8836B" opacity=".25"/>`);
    if(vello==='barba')P.push(`<path d="M37 60 Q40 86 60 88 Q80 86 83 60 Q78 76 60 77 Q42 76 37 60 Z" fill="${pelo}"/>`);
    if(vello==='candado')P.push(`<path d="M50 72 Q60 84 70 72 Q66 80 60 80 Q54 80 50 72 Z" fill="${pelo}"/>`);
    if(vello==='bigote'||vello==='candado'||vello==='barba')P.push(`<path d="M49 69 Q55 65 60 68 Q65 65 71 69 Q65 71 60 70 Q55 71 49 69 Z" fill="${pelo}"/>`);
    P.push({sonrisa:`<path d="M51 72 Q60 80 69 72" fill="none" stroke="#7A2E22" stroke-width="2.6" stroke-linecap="round"/>`,
      abierta:`<path d="M51 71 Q60 82 69 71 Z" fill="#7A2E22"/><path d="M54 72 Q60 75 66 72" fill="#fff"/>`,
      media:`<path d="M53 73 Q61 77 68 72" fill="none" stroke="#7A2E22" stroke-width="2.6" stroke-linecap="round"/>`}[boca]);
    return `<svg class="avatar" viewBox="0 0 120 120" width="${size}" height="${size}" role="img" aria-label="${o.label?String(o.label).replace(/"/g,'&quot;'):'Caricatura del operario'}"><defs><clipPath id="${uid}"><circle cx="60" cy="60" r="58"/></clipPath></defs><g clip-path="url(#${uid})">${P.join('')}</g></svg>`;
  }
  return {svg};
})();
