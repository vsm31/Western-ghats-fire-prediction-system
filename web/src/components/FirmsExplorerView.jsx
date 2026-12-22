import React, { useState } from 'react';
import {
  Flame,
  Satellite,
  Search,
  Filter,
  ArrowUpDown,
  ExternalLink,
  MapPin,
  Thermometer,
  Zap,
  Calendar,
  Layers,
  Info
} from 'lucide-react';

export default function FirmsExplorerView({ fires = [], onLocateFire }) {
  const [searchTerm, setSearchTerm] = useState('');
  const [sensorFilter, setSensorFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('date'); // 'date', 'frp', 'brightness'

  // If no live fires fetched yet, use representative Western Ghats VIIRS detections
  const activeFiresList = fires.length > 0 ? fires.map((f, idx) => ({
    id: idx + 1,
    lat: f.geometry.coordinates[1],
    lon: f.geometry.coordinates[0],
    date: f.properties.date || '2026-09-28',
    confidence: f.properties.confidence || 'nominal',
    brightness: f.properties.brightness || 312.4,
    frp: f.properties.frp || 2.4,
    source: f.properties.source || 'VIIRS'
  })) : [
    { id: 1, lat: 11.642, lon: 76.128, date: '2026-09-28', confidence: 'high', brightness: 338.2, frp: 14.8, source: 'VIIRS (Suomi-NPP)' },
    { id: 2, lat: 11.485, lon: 76.692, date: '2026-09-28', confidence: 'nominal', brightness: 324.6, frp: 7.2, source: 'VIIRS (NOAA-20)' },
    { id: 3, lat: 18.692, lon: 73.040, date: '2026-09-27', confidence: 'nominal', brightness: 315.6, frp: 1.3, source: 'VIIRS (Suomi-NPP)' },
    { id: 4, lat: 9.871, lon: 76.954, date: '2026-09-27', confidence: 'low', brightness: 308.1, frp: 0.9, source: 'MODIS (Aqua)' },
    { id: 5, lat: 12.350, lon: 75.820, date: '2026-09-27', confidence: 'nominal', brightness: 320.1, frp: 4.5, source: 'VIIRS (NOAA-20)' },
    { id: 6, lat: 16.712, lon: 74.225, date: '2026-09-26', confidence: 'high', brightness: 341.0, frp: 19.3, source: 'VIIRS (Suomi-NPP)' },
    { id: 7, lat: 14.041, lon: 75.263, date: '2026-09-26', confidence: 'nominal', brightness: 319.4, frp: 3.8, source: 'VIIRS (NOAA-20)' }
  ];

  // Filtering
  const filteredFires = activeFiresList.filter(f => {
    const matchesSearch = f.source.toLowerCase().includes(searchTerm.toLowerCase()) ||
                          f.lat.toString().includes(searchTerm) ||
                          f.lon.toString().includes(searchTerm) ||
                          f.confidence.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesSensor = sensorFilter === 'ALL' || f.source.toUpperCase().includes(sensorFilter);
    return matchesSearch && matchesSensor;
  }).sort((a, b) => {
    if (sortBy === 'frp') return b.frp - a.frp;
    if (sortBy === 'brightness') return b.brightness - a.brightness;
    return new Date(b.date) - new Date(a.date);
  });

  const maxFRP = activeFiresList.reduce((max, f) => Math.max(max, f.frp), 0);
  const avgBrightness = (activeFiresList.reduce((acc, f) => acc + f.brightness, 0) / (activeFiresList.length || 1)).toFixed(1);
  const highConfCount = activeFiresList.filter(f => f.confidence === 'high' || f.confidence === 'h').length;

  return (
    <div className="flex h-full w-full flex-col overflow-y-auto bg-slate-950 p-6 text-slate-100">
      
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-5 md:flex-row md:items-center">
        <div>
          <div className="flex items-center gap-2">
            <span className="flex h-2.5 w-2.5 rounded-full bg-orange-500 animate-pulse"></span>
            <span className="text-xs font-bold uppercase tracking-wider text-orange-400">
              NASA Earthdata / FIRMS Telemetry
            </span>
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white brand-font mt-1">
            Satellite Active Fire Thermal Anomalies
          </h2>
          <p className="text-xs text-slate-400">
            Near-real-time 375m VIIRS & 1km MODIS thermal radiance observations over the Western Ghats.
          </p>
        </div>

        {/* Aggregate KPI Cards */}
        <div className="flex flex-wrap gap-2.5">
          <div className="glass-card flex items-center gap-2.5 px-3.5 py-2">
            <Flame className="h-4 w-4 text-orange-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Detections</div>
              <div className="text-sm font-bold text-white">{activeFiresList.length} Hotspots</div>
            </div>
          </div>

          <div className="glass-card flex items-center gap-2.5 px-3.5 py-2">
            <Zap className="h-4 w-4 text-amber-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Peak FRP</div>
              <div className="text-sm font-bold text-amber-400">{maxFRP.toFixed(1)} MW</div>
            </div>
          </div>

          <div className="glass-card flex items-center gap-2.5 px-3.5 py-2">
            <Thermometer className="h-4 w-4 text-red-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Mean Brightness</div>
              <div className="text-sm font-bold text-red-400">{avgBrightness} K</div>
            </div>
          </div>
        </div>
      </div>

      {/* Overpass & Sensor Characteristics Notice */}
      <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 text-xs text-slate-300">
        <Info className="h-4 w-4 flex-shrink-0 text-orange-400 mt-0.5" />
        <div className="leading-relaxed">
          <strong>Observation Physics Note:</strong> VIIRS 375m I-band channels (I4 3.74µm and I5 11.45µm) capture small understory and crop edge fires with ~3x higher spatial resolution than legacy MODIS 1km channels. Typical equatorial/tropical overpasses occur at ~01:30 and ~13:30 local solar time.
        </div>
      </div>

      {/* Filter and Control Bar */}
      <div className="mt-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        
        {/* Search */}
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            placeholder="Search by coordinate, sensor, confidence..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-slate-900/80 py-2 pl-9 pr-3 text-xs text-slate-200 placeholder-slate-500 focus:border-orange-500 focus:outline-none"
          />
        </div>

        {/* Sensor & Sort Controls */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-400 text-[11px] uppercase font-bold">Sensor:</span>
          {['ALL', 'VIIRS', 'MODIS'].map(sensor => (
            <button
              key={sensor}
              onClick={() => setSensorFilter(sensor)}
              className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                sensorFilter === sensor
                  ? 'bg-orange-500 text-white shadow-sm'
                  : 'border border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              {sensor}
            </button>
          ))}

          <span className="ml-3 text-slate-400 text-[11px] uppercase font-bold">Sort:</span>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 focus:outline-none"
          >
            <option value="date">Latest Date</option>
            <option value="frp">Highest FRP (MW)</option>
            <option value="brightness">Brightness Temp (K)</option>
          </select>
        </div>

      </div>

      {/* Detections Table */}
      <div className="mt-4 overflow-hidden rounded-xl border border-slate-800 bg-slate-900/50 backdrop-blur-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-950/80 uppercase tracking-wider text-[10px] text-slate-400">
              <tr>
                <th className="py-3 px-4">Satellite / Sensor</th>
                <th className="py-3 px-4">Coordinates (Lat, Lon)</th>
                <th className="py-3 px-4">Acquisition Date</th>
                <th className="py-3 px-4">Confidence</th>
                <th className="py-3 px-4">Brightness Temp</th>
                <th className="py-3 px-4">Fire Radiative Power</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredFires.length === 0 ? (
                <tr>
                  <td colSpan="7" className="py-8 text-center text-slate-400 text-xs">
                    No satellite thermal anomalies matched the active filter criteria.
                  </td>
                </tr>
              ) : (
                filteredFires.map((fire, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40 transition">
                    <td className="py-3 px-4 font-semibold text-white flex items-center gap-2">
                      <Satellite className="h-3.5 w-3.5 text-orange-400" />
                      {fire.source}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-300">
                      {fire.lat.toFixed(4)}°N, {fire.lon.toFixed(4)}°E
                    </td>
                    <td className="py-3 px-4 text-slate-400">
                      {fire.date}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                        fire.confidence === 'high' || fire.confidence === 'h'
                          ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                          : fire.confidence === 'nominal' || fire.confidence === 'n'
                          ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                          : 'bg-slate-800 text-slate-400'
                      }`}>
                        {fire.confidence}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono font-bold text-amber-300">
                      {fire.brightness.toFixed(1)} K
                    </td>
                    <td className="py-3 px-4 font-mono font-bold text-orange-400">
                      {fire.frp.toFixed(2)} MW
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => onLocateFire && onLocateFire(fire.lat, fire.lon)}
                        className="inline-flex items-center gap-1 rounded-md border border-orange-500/40 bg-orange-500/10 px-2.5 py-1 text-[11px] font-semibold text-orange-300 hover:bg-orange-500/20 transition"
                      >
                        <MapPin className="h-3 w-3" />
                        Locate on Map
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

    </div>
  );
}
