import React, { useState } from 'react';
import {
  CloudRain,
  Wind,
  Droplets,
  Thermometer,
  Compass,
  AlertTriangle,
  Sun,
  Activity,
  Layers,
  MapPin,
  TrendingDown,
  Info
} from 'lucide-react';

const ECOREGION_STATIONS = [
  {
    id: 'nilgiris',
    name: 'Nilgiri Biosphere Reserve',
    location: 'Wayanad – Nilgiris Buffer (11.5°N, 76.5°E)',
    elevation: '1,120 m',
    tempMax: 33.8,
    humidity: 34,
    vpd: 2.85,
    soilMoisture: 0.12,
    daysSinceRain: 18,
    precip7d: 0.0,
    nesterovIndex: 3840,
    status: 'CRITICAL ARIDITY',
    ndviAnomaly: -0.14
  },
  {
    id: 'cardamom',
    name: 'South Western Ghats (Cardamom Hills)',
    location: 'Idukki – Periyar Foothills (9.8°N, 77.1°E)',
    elevation: '940 m',
    tempMax: 31.4,
    humidity: 48,
    vpd: 1.95,
    soilMoisture: 0.19,
    daysSinceRain: 9,
    precip7d: 4.2,
    nesterovIndex: 1980,
    status: 'MODERATE RISK',
    ndviAnomaly: -0.04
  },
  {
    id: 'central',
    name: 'Central Western Ghats Moist Deciduous',
    location: 'Uttara Kannada – Shimoga Belt (14.2°N, 74.8°E)',
    elevation: '620 m',
    tempMax: 34.2,
    humidity: 38,
    vpd: 2.45,
    soilMoisture: 0.14,
    daysSinceRain: 14,
    precip7d: 0.0,
    nesterovIndex: 2890,
    status: 'HIGH RISK',
    ndviAnomaly: -0.09
  },
  {
    id: 'sahyadri',
    name: 'Northern Western Ghats (Sahyadri)',
    location: 'Pune – Mahabaleshwar Escarpment (18.1°N, 73.6°E)',
    elevation: '850 m',
    tempMax: 36.1,
    humidity: 26,
    vpd: 3.42,
    soilMoisture: 0.08,
    daysSinceRain: 27,
    precip7d: 0.0,
    nesterovIndex: 4520,
    status: 'EXTREME ARIDITY',
    ndviAnomaly: -0.22
  }
];

export default function WeatherTelemetryView() {
  const [selectedStation, setSelectedStation] = useState(ECOREGION_STATIONS[0]);

  return (
    <div className="flex h-full w-full flex-col overflow-y-auto bg-slate-950 p-6 text-slate-100">
      
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-5 md:flex-row md:items-center">
        <div>
          <div className="flex items-center gap-2">
            <span className="flex h-2.5 w-2.5 rounded-full bg-cyan-500"></span>
            <span className="text-xs font-bold uppercase tracking-wider text-cyan-400">
              ERA5-Land & Remote Sensing Telemetry
            </span>
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white brand-font mt-1">
            Drought & Microclimate Environmental Telemetry
          </h2>
          <p className="text-xs text-slate-400">
            Strictly lag-1 verified meteorological indicators driving fine fuel desiccation across Western Ghats.
          </p>
        </div>

        {/* Aggregate Stats */}
        <div className="flex flex-wrap gap-2.5">
          <div className="glass-card flex items-center gap-2 px-3 py-2">
            <Sun className="h-4 w-4 text-amber-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Max Regional VPD</div>
              <div className="text-sm font-bold text-amber-400">3.42 kPa (Sahyadri)</div>
            </div>
          </div>

          <div className="glass-card flex items-center gap-2 px-3 py-2">
            <Droplets className="h-4 w-4 text-red-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Min Soil Moisture</div>
              <div className="text-sm font-bold text-red-400">0.08 m³/m³</div>
            </div>
          </div>
        </div>
      </div>

      {/* Main Grid: Stations List & Detailed Gauges */}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        
        {/* Left Column: Ecoregion Station Cards (5 cols) */}
        <div className="space-y-4 lg:col-span-5">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
            Regional Telemetry Sectors
          </h3>

          <div className="space-y-3">
            {ECOREGION_STATIONS.map(st => {
              const isSelected = selectedStation.id === st.id;

              return (
                <div
                  key={st.id}
                  onClick={() => setSelectedStation(st)}
                  className={`cursor-pointer rounded-xl border p-4 transition-all ${
                    isSelected
                      ? 'border-cyan-500/80 bg-slate-900/90 shadow-lg shadow-cyan-500/10'
                      : 'border-slate-800/80 bg-slate-900/40 hover:border-slate-700 hover:bg-slate-900/70'
                  }`}
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="font-bold text-white text-sm">{st.name}</div>
                      <div className="text-[11px] text-slate-400">{st.location}</div>
                    </div>
                    <span className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                      st.status.includes('EXTREME') || st.status.includes('CRITICAL')
                        ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                        : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                    }`}>
                      {st.status}
                    </span>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-800/60 pt-2.5 text-[11px]">
                    <div>
                      <span className="text-slate-400">VPD: </span>
                      <strong className="text-amber-300">{st.vpd} kPa</strong>
                    </div>
                    <div>
                      <span className="text-slate-400">Dry Days: </span>
                      <strong className="text-orange-400">{st.daysSinceRain}d</strong>
                    </div>
                    <div>
                      <span className="text-slate-400">Soil: </span>
                      <strong className="text-cyan-300">{st.soilMoisture}</strong>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right Column: Deep Environmental Gauges & Metrics (7 cols) */}
        <div className="space-y-5 lg:col-span-7">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 backdrop-blur-xl">
            
            <div className="border-b border-slate-800 pb-3">
              <span className="text-[10px] font-bold uppercase tracking-wider text-cyan-400">
                Live Sensor Telemetry Feed
              </span>
              <h3 className="text-xl font-bold text-white mt-0.5">
                {selectedStation.name}
              </h3>
              <div className="text-xs text-slate-400">
                Station Elevation: {selectedStation.elevation} • Coordinates: {selectedStation.location}
              </div>
            </div>

            {/* 4 Primary Weather Gauges */}
            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
              
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-center">
                <div className="text-[10px] uppercase font-bold text-slate-400">Vapor Pressure Deficit</div>
                <div className="mt-1 text-2xl font-extrabold text-amber-400">{selectedStation.vpd}</div>
                <div className="text-[10px] text-slate-500">kPa (Atmospheric Dryness)</div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-center">
                <div className="text-[10px] uppercase font-bold text-slate-400">Days Since Rain</div>
                <div className="mt-1 text-2xl font-extrabold text-orange-400">{selectedStation.daysSinceRain}</div>
                <div className="text-[10px] text-slate-500">Consecutive Days</div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-center">
                <div className="text-[10px] uppercase font-bold text-slate-400">Soil Moisture (0-7cm)</div>
                <div className="mt-1 text-2xl font-extrabold text-cyan-400">{selectedStation.soilMoisture}</div>
                <div className="text-[10px] text-slate-500">m³/m³ (Volumetric)</div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-center">
                <div className="text-[10px] uppercase font-bold text-slate-400">Nesterov Index</div>
                <div className="mt-1 text-2xl font-extrabold text-red-400">{selectedStation.nesterovIndex}</div>
                <div className="text-[10px] text-slate-500">Cumulative Aridity Score</div>
              </div>

            </div>

            {/* Secondary Meteorological Rows */}
            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 text-xs">
              <div className="rounded-lg border border-slate-800/80 bg-slate-900/60 p-3">
                <div className="text-slate-400 text-[11px]">Surface Max Temp</div>
                <div className="mt-1 font-mono font-bold text-white text-base">{selectedStation.tempMax}°C</div>
                <div className="text-[10px] text-slate-500">7-day rolling peak</div>
              </div>

              <div className="rounded-lg border border-slate-800/80 bg-slate-900/60 p-3">
                <div className="text-slate-400 text-[11px]">Relative Humidity</div>
                <div className="mt-1 font-mono font-bold text-cyan-300 text-base">{selectedStation.humidity}%</div>
                <div className="text-[10px] text-slate-500">Minimum midday value</div>
              </div>

              <div className="rounded-lg border border-slate-800/80 bg-slate-900/60 p-3">
                <div className="text-slate-400 text-[11px]">Vegetation NDVI Anomaly</div>
                <div className="mt-1 font-mono font-bold text-red-400 text-base">{selectedStation.ndviAnomaly}</div>
                <div className="text-[10px] text-slate-500">Desiccation deficit vs normal</div>
              </div>
            </div>

            {/* Physical Interpretation Box */}
            <div className="mt-5 rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs text-slate-300">
              <div className="flex items-center gap-2 font-bold text-white uppercase text-[11px]">
                <Info className="h-4 w-4 text-orange-400" />
                Wildfire Fuel Mechanics Insight
              </div>
              <p className="mt-2 text-[11px] text-slate-400 leading-relaxed">
                When <strong>Vapor Pressure Deficit exceeds 2.5 kPa</strong> and <strong>Days Since Rain surpasses 12 days</strong>, 1-hour and 10-hour dead fuels (dry leaf litter, fallen bamboo leaves, twigs) reach moisture levels below 8%, enabling rapid flame ignition from even minor spark sources.
              </p>
            </div>

          </div>
        </div>

      </div>
    </div>
  );
}
