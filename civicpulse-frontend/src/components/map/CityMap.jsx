import { useEffect, useMemo, useRef, useState } from 'react'
import L from 'leaflet'
import { Circle, CircleMarker, GeoJSON, LayersControl, MapContainer, Marker, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'
import { LocateFixed, Maximize2, Minimize2 } from 'lucide-react'

export const CITY_CENTER = [17.735, 83.29] // city core (complaint maps)
export const GVMC_CENTER = [17.75, 83.23] // whole GVMC area, all 98 wards (ward maps, zoom 11)

// Ward choropleth: ColorBrewer YlOrRd (7 classes), the standard sequential scale for 'how much'
const SCALE = ['#FFFFB2', '#FED976', '#FEB24C', '#FD8D3C', '#FC4E2A', '#E31A1C', '#B10026']
export const scaleColor = (v, max) => SCALE[Math.min(SCALE.length - 1, Math.floor((v / (max || 1)) * (SCALE.length - 1)))]
// Risk: ColorBrewer OrRd (3 classes). Ordered light→dark, readable for red-green colourblind users
export const RISK_FILL = { High: '#D7301F', Medium: '#FC8D59', Low: '#FDD49E' }

// Base maps. "Street" is the default: colourful and detailed, like food-delivery and ride apps. No API keys needed.
const BASEMAPS = [
  // OpenStreetMap's own colourful map: no key needed (keep the attribution; fine for a project's light use)
  { name: 'Street', url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' },
  { name: 'Light', url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', maxZoom: 16,
    attribution: 'Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors' },
  { name: 'Satellite', url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', maxZoom: 19,
    attribution: 'Imagery &copy; Esri, Maxar, Earthstar Geographics' },
]
const PIN_LIMIT = 300 // above this many complaints the map uses small dots, which stay fast with thousands of points

// Teardrop pin in the category colour (a larger pin with a ring for the selected complaint or chosen location)
const pinCache = new Map()
export function pinIcon(color = '#0EA5E9', { selected = false, safety = false } = {}) {
  const key = `${color}-${selected}-${safety}`
  if (!pinCache.has(key)) {
    const s = selected ? 40 : 30
    const dot = safety ? '<path d="M12 6.5v4.2M12 13.2v.3" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>' : '<circle cx="12" cy="9.5" r="3.4" fill="#fff"/>'
    pinCache.set(key, L.divIcon({
      className: 'cp-pin',
      html: `<svg width="${s}" height="${s}" viewBox="0 0 24 24" style="filter:drop-shadow(0 2px 2px rgba(0,0,0,.35))">
        <path d="M12 1.5c-4.4 0-8 3.4-8 7.8 0 5.6 6.6 12 7.3 12.7.4.4 1 .4 1.4 0 .7-.7 7.3-7.1 7.3-12.7 0-4.4-3.6-7.8-8-7.8z" fill="${color}" stroke="${selected ? '#1B2733' : '#fff'}" stroke-width="${selected ? 1.6 : 1.2}"/>${dot}</svg>`,
      iconSize: [s, s], iconAnchor: [s / 2, s - 1], tooltipAnchor: [0, -s + 6],
    }))
  }
  return pinCache.get(key)
}

// ---- production phase P6: the map tells its page what it shows, and draws server-made clusters
function ViewWatcher({ onChange }) {
  const map = useMap()
  const report = () => {
    const b = map.getBounds()
    onChange({ zoom: map.getZoom(), bbox: [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()] })
  }
  useMapEvents({ moveend: report })
  useEffect(report, []) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

const clusterIcons = new Map()
function clusterIcon(count, urgent) {
  const size = count < 10 ? 30 : count < 100 ? 36 : count < 1000 ? 44 : 52
  const key = `${size}-${urgent}-${count}`
  if (!clusterIcons.has(key)) {
    const label = count >= 10000 ? `${Math.round(count / 1000)}k` : count >= 1000 ? `${(count / 1000).toFixed(1)}k` : String(count)
    clusterIcons.set(key, L.divIcon({
      className: '',
      iconSize: [size, size],
      html: `<div style="width:${size}px;height:${size}px;border-radius:50%;display:grid;place-items:center;font:700 12px system-ui;color:#fff;background:${urgent ? '#B91C1C' : '#245A98'};box-shadow:0 0 0 4px ${urgent ? 'rgba(185,28,28,.25)' : 'rgba(36,90,152,.25)'}">${label}</div>`,
    }))
  }
  return clusterIcons.get(key)
}

function ClusterLayer({ items }) {
  const map = useMap()
  return items.map(([lat, lng, count, safety, high]) => (
    <Marker key={`${lat},${lng}`} position={[lat, lng]} icon={clusterIcon(count, safety > 0)}
      keyboard title={`${count} complaints${safety ? `, ${safety} safety` : ''}. Press to zoom in.`}
      eventHandlers={{ click: () => map.setView([lat, lng], Math.min(map.getZoom() + 2, 18)) }}>
      <Tooltip>{count} complaints · {high} high priority{safety ? ` · ${safety} safety` : ''}<br />Click to zoom in</Tooltip>
    </Marker>
  ))
}

function FitTo({ bounds }) {
  const map = useMap()
  useEffect(() => { if (bounds) map.fitBounds(bounds, { padding: [20, 20] }) }, [bounds, map])
  return null
}

function ClickHandler({ onClick }) {
  useMapEvents({ click: (e) => onClick([e.latlng.lat, e.latlng.lng]) })
  return null
}

// Full-screen and "my location" buttons, drawn over the map's top-left corner below the zoom buttons
function MapButtons({ boxRef }) {
  const map = useMap()
  const [full, setFull] = useState(false)
  const [msg, setMsg] = useState('')
  const ownRef = useRef(null)
  useEffect(() => { // clicks and scrolls on these buttons must not reach the map (e.g. move a chosen location)
    if (ownRef.current) { L.DomEvent.disableClickPropagation(ownRef.current); L.DomEvent.disableScrollPropagation(ownRef.current) }
  }, [])
  useEffect(() => {
    const onChange = () => { setFull(document.fullscreenElement === boxRef.current); setTimeout(() => map.invalidateSize(), 150) }
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [map, boxRef])
  const toggle = () => (document.fullscreenElement ? document.exitFullscreen() : boxRef.current?.requestFullscreen?.())
  const locate = () => {
    if (!navigator.geolocation) return setMsg('Location is not available in this browser')
    setMsg('Finding you…')
    navigator.geolocation.getCurrentPosition(
      (p) => { setMsg(''); map.flyTo([p.coords.latitude, p.coords.longitude], 16) },
      () => setMsg('Location permission was not given'),
      { enableHighAccuracy: true, timeout: 8000 },
    )
  }
  const btn = 'grid h-[34px] w-[34px] place-items-center bg-white text-slate-700 hover:bg-slate-50'
  return (
    <div ref={ownRef} className="leaflet-top leaflet-left" style={{ top: 80 }}>
      <div className="leaflet-control leaflet-bar overflow-hidden">
        <button type="button" className={btn} title={full ? 'Exit full screen' : 'Full screen'} aria-label={full ? 'Exit full screen' : 'Full screen'}
          onClick={toggle}>
          {full ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
        </button>
        <button type="button" className={`${btn} border-t border-slate-200`} title="My location" aria-label="My location"
          onClick={locate}>
          <LocateFixed className="h-4 w-4" />
        </button>
      </div>
      {msg && <div className="leaflet-control rounded-md bg-white px-2 py-1 text-[11px] text-slate-600 shadow">{msg}</div>}
    </div>
  )
}

/**
 * Reusable map.
 * - wardsGeo: GeoJSON of wards
 * - wardValues: { [wardId]: number } for density colouring, or wardRisk: { [wardId]: 'High'|'Medium'|'Low' }
 * - complaints: [{ id, lat, lng, category, ... }] drawn as pins (up to 300) or dots (more)
 * - hotspots: [{ id, center, radiusM, count }]
 * - pin: [lat, lng] of a chosen location (for example where a citizen reports a problem), drawn as a large pin
 */
export default function CityMap({
  wardsGeo, wardValues, wardRisk, complaints = [], hotspots = [], categoryColor = {},
  selectedWard, onWardClick, onComplaintClick, selectedComplaintId,
  showWards = true, showComplaints = true, showHotspots = true, height = 420, zoom = 12, fitBounds,
  center = CITY_CENTER, onMapClick, pin, children, label, clusters, onViewChange,
}) {
  const boxRef = useRef(null)
  const max = wardValues ? Math.max(...Object.values(wardValues), 1) : 1
  const styleKey = `${JSON.stringify(wardValues ?? wardRisk ?? {}).length}-${max}-${selectedWard}-${showWards}`
  const usePins = complaints.length <= PIN_LIMIT
  const coloured = Boolean(wardRisk || wardValues)

  const wardStyle = (f) => {
    const id = f.properties.id
    const sel = String(selectedWard) === String(id)
    let fillColor = '#1B2733', fillOpacity = 0.02
    if (wardRisk) { fillColor = RISK_FILL[wardRisk[id]] ?? '#94A3B8'; fillOpacity = 0.55 }
    else if (wardValues) { fillColor = scaleColor(wardValues[id] ?? 0, max); fillOpacity = 0.6 }
    return { color: sel ? '#1B2733' : coloured ? '#475569' : '#334155', weight: sel ? 3 : coloured ? 1 : 1.2, opacity: coloured ? 0.8 : 0.55, fillColor, fillOpacity, dashArray: sel ? null : '4 3' }
  }

  // draw the selected complaint last, so its pin sits on top
  const ordered = useMemo(() => (selectedComplaintId ? [...complaints.filter((c) => c.id !== selectedComplaintId), ...complaints.filter((c) => c.id === selectedComplaintId)] : complaints), [complaints, selectedComplaintId])

  return (
    <div ref={boxRef} className="relative rounded-xl bg-white" style={{ height }} role="region"
      aria-label={label ?? `Map of Visakhapatnam${showComplaints && complaints.length ? ` with ${complaints.length} complaints` : ''}. Use the arrow keys to move and + / − to zoom.`}>
      <MapContainer center={center} zoom={zoom} scrollWheelZoom preferCanvas style={{ height: '100%', width: '100%' }} className="rounded-xl z-0">
        <LayersControl position="topright">
          {BASEMAPS.map((b, i) => (
            <LayersControl.BaseLayer key={b.name} name={b.name} checked={i === 0}>
              <TileLayer url={b.url} attribution={b.attribution} maxZoom={b.maxZoom} />
            </LayersControl.BaseLayer>
          ))}
        </LayersControl>
        <MapButtons boxRef={boxRef} />
        {fitBounds && <FitTo bounds={fitBounds} />}
        {onMapClick && <ClickHandler onClick={onMapClick} />}
        {onViewChange && <ViewWatcher onChange={onViewChange} />}
        {showComplaints && clusters?.length > 0 && <ClusterLayer items={clusters} />}
        {children}
        {showWards && wardsGeo && (
          <GeoJSON
            key={styleKey}
            data={wardsGeo}
            style={wardStyle}
            onEachFeature={(f, layer) => {
              const p = f.properties
              const label = p.name && p.name !== `Ward ${p.number}` ? `Ward ${p.number} · ${p.name}` : `Ward ${p.number}`
              const extra = wardRisk ? `Risk: ${wardRisk[p.id] ?? '—'}` : wardValues ? `${wardValues[p.id] ?? 0} complaints` : (p.zone ?? '')
              layer.bindTooltip(`<strong>${label}</strong><br/>${extra}`, { sticky: true })
              if (onWardClick) layer.on('click', () => onWardClick(p.id))
            }}
          />
        )}
        {showHotspots && hotspots.map((h) => (
          <Circle key={h.id} center={h.center} radius={h.radiusM} pathOptions={{ color: '#E23744', weight: 2, dashArray: '6 4', fillColor: '#E23744', fillOpacity: 0.1 }}>
            <Tooltip><strong>{h.id}</strong> · {h.count} complaints<br />{h.openCount} open, {h.overdueCount} overdue</Tooltip>
          </Circle>
        ))}
        {showComplaints && ordered.map((c) => {
          const sel = c.id === selectedComplaintId
          const color = categoryColor[c.category] ?? '#0EA5E9'
          const events = onComplaintClick ? { click: () => onComplaintClick(c) } : undefined
          if (usePins || sel) {
            return (
              <Marker key={c.id} position={[c.lat, c.lng]} icon={pinIcon(color, { selected: sel, safety: c.safety })} eventHandlers={events} zIndexOffset={sel ? 1000 : c.safety ? 500 : 0}>
                <Tooltip>{c.id} · {c.status}</Tooltip>
              </Marker>
            )
          }
          return (
            <CircleMarker key={c.id} center={[c.lat, c.lng]} radius={c.safety ? 6 : 4.5}
              pathOptions={{ color: '#fff', weight: 1, fillColor: color, fillOpacity: 0.9 }} eventHandlers={events}>
              <Tooltip>{c.id} · {c.status}</Tooltip>
            </CircleMarker>
          )
        })}
        {pin && <Marker position={pin} icon={pinIcon('#E23744', { selected: true })} zIndexOffset={2000} />}
      </MapContainer>
    </div>
  )
}
