/* LATTIMEX Planner · (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE). */
/* Capa de calles propia de LATTIMEX: dibuja el mapa sin teselas externas a partir de
   un archivo lattimex.roads.v1 (generado con `python -m lattimex map`).
   Datos de calles © colaboradores de OpenStreetMap · ODbL 1.0. */
window.LtxRoads=(function(){
  // autopista, principal, secundaria, local: [color, grosor, casco]
  var STYLE=[['#f6cf7a',4.2,'#d9a441'],['#ffffff',3.6,'#c8cdd6'],['#ffffff',2.6,'#c4c9d2'],['#ffffff',1.8,'#cdd1d9']];
  var MINZOOM=[0,0,12,14];
  // Grosor según el zoom: las calles se adelgazan al alejarse para no tapar la ciudad.
  function scale(z){return z>=16?1.25:z>=15?1:z>=14?.8:z>=13?.6:.45;}
  function decode(data){
    var p=data.precision||1e5;
    return data.layers.map(function(layer){
      return layer.map(function(flat){
        var out=[],lat=0,lng=0;
        for(var i=0;i<flat.length;i+=2){lat+=flat[i];lng+=flat[i+1];out.push([lat/p,lng/p]);}
        return out;
      });
    });
  }
  function draw(map,data){
    // Panel propio por debajo de las rutas y marcadores (overlayPane = 400).
    if(!map.getPane('ltxRoads')){map.createPane('ltxRoads');map.getPane('ltxRoads').style.zIndex=250;map.getPane('ltxRoads').style.pointerEvents='none';}
    var renderer=L.canvas({padding:.4,tolerance:0,pane:'ltxRoads'});
    var layers=decode(data),groups=[];
    map.getContainer().classList.add('ltx-roads-map');
    // primero todos los cascos, luego los rellenos, de menor a mayor jerarquía
    for(var pass=0;pass<2;pass++){
      for(var c=layers.length-1;c>=0;c--){
        if(!layers[c].length)continue;
        var s=STYLE[c]||STYLE[3];
        var line=L.polyline(layers[c],{renderer:renderer,pane:'ltxRoads',interactive:false,smoothFactor:1.4,
          color:pass?s[0]:s[2],weight:pass?s[1]:s[1]+1.6,opacity:1,lineCap:'round',lineJoin:'round'});
        groups.push({line:line,cls:c,w:pass?s[1]:s[1]+1.6});
      }
    }
    function sync(){
      var z=map.getZoom(),k=scale(z);
      groups.forEach(function(g){var on=z>=MINZOOM[g.cls];if(on&&!map.hasLayer(g.line))g.line.addTo(map);if(!on&&map.hasLayer(g.line))map.removeLayer(g.line);
        if(on)g.line.setStyle({weight:Math.max(.6,g.w*k)});});
      groups.forEach(function(g){if(map.hasLayer(g.line))g.line.bringToBack();});
    }
    map.on('zoomend',sync);sync();
    if(map.attributionControl)map.attributionControl.addAttribution(data.attribution||'© OpenStreetMap');
    return data.bbox;
  }
  async function fromUrl(map,url,headers){
    var r=await fetch(url,{headers:headers||{}});
    if(!r.ok)throw new Error('Mapa de calles no disponible ('+r.status+')');
    return draw(map,await r.json());
  }
  return {
    draw:draw,fromUrl:fromUrl,
    // Planner: calles del mapa del servidor local
    attachLocal:function(map){
      var start=map.getCenter(),z0=map.getZoom();
      return LTX.ready.then(function(){
        return fromUrl(map,LTX.api+'/api/map/roads',{'X-LATTIMEX-Runtime-Token':LTX.token()});
      }).then(function(bbox){
        // Encuadra la ciudad del usuario solo si nadie movió el mapa todavía.
        var same=map.getZoom()===z0&&map.getCenter().distanceTo(start)<1;
        if(bbox&&same)map.fitBounds([[bbox[0],bbox[1]],[bbox[2],bbox[3]]],{padding:[10,10]});
      }).catch(function(e){console.warn(e.message);});
    }
  };
})();
