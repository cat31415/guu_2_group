(() => {
  const el = document.getElementById('property-map');
  if (!el) return;
  const notice = document.getElementById('map-notice');
  if (!window.L) {notice.hidden = false; return;}
  const data = JSON.parse(document.getElementById('map-data').textContent);
  const config = JSON.parse(document.getElementById('map-config').textContent);
  const map = L.map(el, {scrollWheelZoom: false}).setView([55.751244, 37.618423], 11);
  let loaded = false;
  const tiles = L.tileLayer(config.tileUrl, {maxZoom:19, attribution:config.attribution});
  tiles.on('tileerror', () => {if (!loaded) notice.hidden = false;});
  tiles.on('tileload', () => {loaded = true; notice.hidden = true;});
  tiles.addTo(map);
  const markers = new Map();
  const icon = L.divIcon({className:'map-pin', iconSize:[18,18], iconAnchor:[9,9]});
  data.forEach(item => {
    // All user text is inserted as text nodes, never interpolated into HTML.
    const popup = document.createElement('div');
    const title = document.createElement('strong'); title.textContent = item.title;
    const address = document.createElement('div'); address.textContent = item.address;
    const price = document.createElement('div'); price.textContent = `${Number(item.price).toLocaleString('ru-RU')} ₽ · ${item.status}`;
    const link = document.createElement('a'); link.href = item.url; link.textContent = 'Открыть карточку →';
    popup.append(title, address, price, link);
    const marker = L.marker([item.lat,item.lng], {icon, title:item.title}).addTo(map).bindPopup(popup);
    markers.set(String(item.id), marker);
  });
  if (data.length) map.fitBounds(data.map(item => [item.lat,item.lng]), {padding:[55,55],maxZoom:14});
  document.querySelectorAll('[data-marker-id]').forEach(button => {
    button.addEventListener('click', () => {
      const marker = markers.get(button.dataset.markerId);
      if (marker) {map.setView(marker.getLatLng(),14);marker.openPopup();el.scrollIntoView({behavior:'smooth',block:'center'});}
    });
  });
})();
