import React, { useState, useMemo } from 'react';
import {
  Flame,
  Wind,
  Compass,
  Mountain,
  Droplets,
  Clock,
  Play,
  RotateCcw,
  Shield,
  AlertOctagon,
  Layers,
  MapPin,
  TrendingUp,
  Activity
} from 'lucide-react';

const PRESET_IGNITIONS = [
  { name: 'Wayanad (Kurichiad Range)', lat: 11.68, lon: 76.13, fuel: 'Dry Deciduous & Bamboo' },
  { name: 'Nilgiris (Mudumalai Buffer)', lat: 11.49, lon: 76.73, fuel: 'Dry Thorn & Shrub' },
  { name: 'Idukki (Marayoor Sandalwood)', lat: 9.85, lon: 76.97, fuel: 'Montane Shola Grassland' },
  { name: 'Kolhapur (Radhanagari Corridor)', lat: 16.70, lon: 74.24, fuel: 'Semi-Evergreen Edge' },
  { name: 'Pune (Bhimashankar Ridge)', lat: 18.52, lon: 73.85, fuel: 'Secondary Scrub Forest' }
];

export default function FireSpreadSimulatorView({ onNavigateToMap, customIgnition }) {
  // Inputs
  const [selectedIgnition, setSelectedIgnition] = useState(() => customIgnition || PRESET_IGNITIONS[0]);

  React.useEffect(() => {
    if (customIgnition) {
      setSelectedIgnition(customIgnition);
    }
  }, [customIgnition]);
  const [windSpeed, setWindSpeed] = useState(24); // km/h
  const [windDirection, setWindDirection] = useState(240); // degrees (WSW)
  const [slopeAngle, setSlopeAngle] = useState(18); // degrees
  const [fuelMoisture, setFuelMoisture] = useState(8); // % (10-hr dead fuel moisture)
  const [simulationHorizon, setSimulationHorizon] = useState(6); // hours
  const [isPlaying, setIsPlaying] = useState(false);

  // Rothermel physical spread approximation
  const spreadPhysics = useMemo(() => {
    // Effective wind factor: phi_w = c * (windSpeed)^b
    const phi_w = 0.045 * Math.pow(windSpeed, 1.25);
    // Slope factor: phi_s = 5.275 * (tan(slope))^2
    const slopeRad = (slopeAngle * Math.PI) / 180;
    const phi_s = 5.275 * Math.pow(Math.tan(slopeRad), 2);
    // Moisture damping coefficient
    const moistureFactor = Math.max(0.1, (1 - 2.59 * (fuelMoisture / 30) + 5.11 * Math.pow(fuelMoisture / 30, 2)));

    // Forward Rate of Spread (R0 base * (1 + phi_w + phi_s) * moisture)
    const baseR0 = 0.22; // km/h
    const forwardROS = Math.min(4.8, baseR0 * (1 + phi_w + 0.6 * phi_s) * moistureFactor);
    
    // Flank and Backing spread
    // Length-to-width ratio: L/W = 1 + 0.125 * windSpeed
    const lengthToWidth = 1 + 0.11 * windSpeed;
    const flankROS = forwardROS / lengthToWidth;
    const backingROS = flankROS * 0.28;

    // Projected distance after simulationHorizon
    const headDistanceKm = forwardROS * simulationHorizon;
    const flankDistanceKm = flankROS * simulationHorizon;
    const backDistanceKm = backingROS * simulationHorizon;

    // Projected elliptical area (A = pi * (head + back) * flank) in hectares (1 km² = 100 ha)
    const totalLengthKm = headDistanceKm + backDistanceKm;
    const areaSqKm = (Math.PI * (totalLengthKm / 2) * flankDistanceKm);
    const areaHectares = Math.round(areaSqKm * 100);

    // Perimeter approximation (Ramanujan formula for ellipse)
    const a = totalLengthKm / 2;
    const b = flankDistanceKm;
    const perimeterKm = (Math.PI * (3 * (a + b) - Math.sqrt((3 * a + b) * (a + 3 * b)))).toFixed(1);

    // Flame length Byram proxy: L = 0.0775 * I^(0.46)
    const firelineIntensityKWm = Math.round(300 * forwardROS * (1 / (fuelMoisture / 10)));
    const flameLengthM = (0.0775 * Math.pow(Math.max(10, firelineIntensityKWm), 0.46)).toFixed(1);

    // Crew staging requirements
    const requiredBlowers = Math.ceil(areaHectares / 25) + 2;
    const waterTendersNeeded = Math.ceil(areaHectares / 60) + 1;

    return {
      forwardROS: forwardROS.toFixed(2),
      lengthToWidth: lengthToWidth.toFixed(2),
      headDistanceKm: headDistanceKm.toFixed(2),
      areaHectares,
      perimeterKm,
      flameLengthM,
      firelineIntensityKWm,
      requiredBlowers,
      waterTendersNeeded
    };
  }, [windSpeed, slopeAngle, fuelMoisture, simulationHorizon]);

  // Cardinal direction helper
  const getCardinal = (angle) => {
    const directions = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
    const idx = Math.round(angle / 22.5) % 16;
    return directions[idx];
  };

  return (
    <div className="flex h-full w-full flex-col overflow-y-auto bg-slate-950 p-6 text-slate-100">
      
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-5 md:flex-row md:items-center">
        <div>
          <div className="flex items-center gap-2">
            <span className="flex h-2.5 w-2.5 rounded-full bg-amber-500 animate-pulse"></span>
            <span className="text-xs font-bold uppercase tracking-wider text-amber-400">
              Rothermel / Huygens Dynamic Spread Model
            </span>
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white brand-font mt-1">
            Wildfire Spread & Perimeter Containment Simulator
          </h2>
          <p className="text-xs text-slate-400">
            Physics-driven forward propagation engine modeling topography, surface wind vectors, and fuel moisture.
          </p>
        </div>

        {/* Quick Result Badges */}
        <div className="flex flex-wrap gap-2.5">
          <div className="glass-card flex items-center gap-2 px-3 py-2">
            <TrendingUp className="h-4 w-4 text-orange-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Forward Spread</div>
              <div className="text-sm font-bold text-orange-400">{spreadPhysics.forwardROS} km/h</div>
            </div>
          </div>

          <div className="glass-card flex items-center gap-2 px-3 py-2">
            <Flame className="h-4 w-4 text-red-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Flame Length</div>
              <div className="text-sm font-bold text-red-400">{spreadPhysics.flameLengthM} m</div>
            </div>
          </div>

          <div className="glass-card flex items-center gap-2 px-3 py-2">
            <Layers className="h-4 w-4 text-amber-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Burn Horizon ({simulationHorizon}h)</div>
              <div className="text-sm font-bold text-amber-400">{spreadPhysics.areaHectares} ha</div>
            </div>
          </div>
        </div>
      </div>

      {/* Main Grid: Parameters on Left, Real-time Huygens Canvas & Tactical on Right */}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        
        {/* Left Column: Environmental & Terrain Parameters (5 cols) */}
        <div className="space-y-5 lg:col-span-5">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 backdrop-blur-xl">
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300 flex items-center gap-2 border-b border-slate-800 pb-3">
              <Compass className="h-4 w-4 text-orange-400" />
              Simulation Boundary Conditions
            </h3>

            {/* Ignition Preset Selector */}
            <div className="mt-4">
              <label className="text-xs font-semibold text-slate-300">Target Ignition Corridor</label>
              <select
                value={selectedIgnition.name}
                onChange={(e) => {
                  const target = PRESET_IGNITIONS.find(p => p.name === e.target.value);
                  if (target) setSelectedIgnition(target);
                }}
                className="mt-1.5 w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-orange-500 focus:outline-none"
              >
                {PRESET_IGNITIONS.map(p => (
                  <option key={p.name} value={p.name}>{p.name} ({p.fuel})</option>
                ))}
              </select>
              <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
                <span>Coordinates: {selectedIgnition.lat}°N, {selectedIgnition.lon}°E</span>
                <span className="text-orange-400">{selectedIgnition.fuel}</span>
              </div>
            </div>

            {/* Surface Wind Speed Slider */}
            <div className="mt-5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-slate-300">
                  <Wind className="h-3.5 w-3.5 text-cyan-400" />
                  Mid-flame Wind Speed
                </span>
                <span className="font-bold font-mono text-cyan-300">{windSpeed} km/h</span>
              </div>
              <input
                type="range"
                min="5"
                max="60"
                value={windSpeed}
                onChange={(e) => setWindSpeed(Number(e.target.value))}
                className="w-full h-1.5 rounded-lg bg-slate-800 accent-cyan-500 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-500">
                <span>5 km/h (Light)</span>
                <span>30 km/h (Moderate)</span>
                <span>60 km/h (Gale)</span>
              </div>
            </div>

            {/* Wind Azimuth / Direction */}
            <div className="mt-5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-slate-300">
                  <Compass className="h-3.5 w-3.5 text-orange-400" />
                  Wind Azimuth (Direction)
                </span>
                <span className="font-bold font-mono text-orange-300">
                  {windDirection}° ({getCardinal(windDirection)})
                </span>
              </div>
              <input
                type="range"
                min="0"
                max="360"
                value={windDirection}
                onChange={(e) => setWindDirection(Number(e.target.value))}
                className="w-full h-1.5 rounded-lg bg-slate-800 accent-orange-500 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-500">
                <span>0° (North)</span>
                <span>90° (East)</span>
                <span>180° (South)</span>
                <span>270° (West)</span>
              </div>
            </div>

            {/* Topographic Slope */}
            <div className="mt-5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-slate-300">
                  <Mountain className="h-3.5 w-3.5 text-amber-400" />
                  Terrain Slope Angle
                </span>
                <span className="font-bold font-mono text-amber-300">{slopeAngle}° Gradient</span>
              </div>
              <input
                type="range"
                min="0"
                max="45"
                value={slopeAngle}
                onChange={(e) => setSlopeAngle(Number(e.target.value))}
                className="w-full h-1.5 rounded-lg bg-slate-800 accent-amber-500 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-500">
                <span>0° (Plateau)</span>
                <span>20° (Ghat Ridge)</span>
                <span>45° (Escarpment)</span>
              </div>
            </div>

            {/* Dead Fuel Moisture */}
            <div className="mt-5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-slate-300">
                  <Droplets className="h-3.5 w-3.5 text-emerald-400" />
                  10-Hour Dead Fuel Moisture
                </span>
                <span className={`font-bold font-mono ${
                  fuelMoisture <= 6 ? 'text-red-400' : fuelMoisture <= 12 ? 'text-amber-400' : 'text-emerald-400'
                }`}>
                  {fuelMoisture}% {fuelMoisture <= 6 ? '(Critical Drought)' : fuelMoisture <= 12 ? '(High Risk)' : '(Moderate)'}
                </span>
              </div>
              <input
                type="range"
                min="3"
                max="25"
                value={fuelMoisture}
                onChange={(e) => setFuelMoisture(Number(e.target.value))}
                className="w-full h-1.5 rounded-lg bg-slate-800 accent-emerald-500 cursor-pointer"
              />
              <div className="flex justify-between text-[10px] text-slate-500">
                <span>3% (Desiccated)</span>
                <span>12% (Standard Dry)</span>
                <span>25% (Moist)</span>
              </div>
            </div>

            {/* Time Horizon Slider */}
            <div className="mt-5 space-y-2 border-t border-slate-800/80 pt-4">
              <div className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-slate-300 font-bold">
                  <Clock className="h-3.5 w-3.5 text-orange-400" />
                  Spread Prediction Horizon
                </span>
                <span className="rounded bg-orange-500/20 px-2 py-0.5 font-bold font-mono text-orange-300">
                  +{simulationHorizon} Hours
                </span>
              </div>
              <div className="flex gap-2 pt-1">
                {[1, 3, 6, 12, 24].map(h => (
                  <button
                    key={h}
                    onClick={() => setSimulationHorizon(h)}
                    className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
                      simulationHorizon === h
                        ? 'bg-orange-500 text-white shadow-sm'
                        : 'border border-slate-800 bg-slate-950 text-slate-400 hover:text-white'
                    }`}
                  >
                    {h}h
                  </button>
                ))}
              </div>
            </div>

          </div>
        </div>

        {/* Right Column: Visual Huygens Elliptical Simulation & Tactical Output (7 cols) */}
        <div className="space-y-5 lg:col-span-7">
          
          {/* Dynamic SVG Huygens Spread Display */}
          <div className="relative flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/60 p-6 backdrop-blur-xl">
            <div className="absolute left-5 top-5 flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-red-500 animate-ping"></span>
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Projected Huygens Fire Front Contours
              </span>
            </div>

            <div className="absolute right-5 top-5 flex items-center gap-2 text-xs">
              <span className="text-slate-400 text-[11px]">Wind Vector:</span>
              <span className="font-mono font-bold text-cyan-300">
                {windSpeed} km/h @ {windDirection}°
              </span>
            </div>

            {/* SVG Simulation Graphic */}
            <div className="mt-8 flex items-center justify-center">
              <svg width="340" height="340" viewBox="-170 -170 340 340" className="overflow-visible">
                {/* Background Compass Rose Circles */}
                <circle cx="0" cy="0" r="140" fill="none" stroke="#1e293b" strokeWidth="1" strokeDasharray="3 3" />
                <circle cx="0" cy="0" r="95" fill="none" stroke="#1e293b" strokeWidth="1" strokeDasharray="3 3" />
                <circle cx="0" cy="0" r="50" fill="none" stroke="#1e293b" strokeWidth="1" strokeDasharray="3 3" />
                <line x1="-150" y1="0" x2="150" y2="0" stroke="#1e293b" strokeWidth="1" />
                <line x1="0" y1="-150" x2="0" y2="150" stroke="#1e293b" strokeWidth="1" />

                {/* Compass labels */}
                <text x="0" y="-155" fill="#64748b" fontSize="10" textAnchor="middle">N</text>
                <text x="160" y="3" fill="#64748b" fontSize="10" textAnchor="start">E</text>
                <text x="0" y="165" fill="#64748b" fontSize="10" textAnchor="middle">S</text>
                <text x="-160" y="3" fill="#64748b" fontSize="10" textAnchor="end">W</text>

                {/* Wind Vector Arrow */}
                <g transform={`rotate(${windDirection - 90})`}>
                  <line x1="0" y1="0" x2="135" y2="0" stroke="#06b6d4" strokeWidth="2.5" markerEnd="url(#arrow)" />
                  <polygon points="135,-4 145,0 135,4" fill="#06b6d4" />
                </g>

                {/* Outer 24h/12h Contour Ellipse */}
                <g transform={`rotate(${windDirection - 90})`}>
                  {/* Horizon Ellipse */}
                  <ellipse
                    cx={Math.min(65, spreadPhysics.headDistanceKm * 8)}
                    cy="0"
                    rx={Math.min(115, spreadPhysics.headDistanceKm * 10 + 20)}
                    ry={Math.min(60, (spreadPhysics.headDistanceKm * 10 + 20) / spreadPhysics.lengthToWidth)}
                    fill="rgba(239, 68, 68, 0.15)"
                    stroke="#ef4444"
                    strokeWidth="2"
                    strokeDasharray="4 2"
                  />

                  {/* Mid 3h / 6h Contour Ellipse */}
                  <ellipse
                    cx={Math.min(35, spreadPhysics.headDistanceKm * 4)}
                    cy="0"
                    rx={Math.min(65, spreadPhysics.headDistanceKm * 6 + 10)}
                    ry={Math.min(35, (spreadPhysics.headDistanceKm * 6 + 10) / spreadPhysics.lengthToWidth)}
                    fill="rgba(249, 115, 22, 0.25)"
                    stroke="#f97316"
                    strokeWidth="2"
                  />

                  {/* Immediate 1h Core Ellipse */}
                  <ellipse
                    cx={Math.min(15, spreadPhysics.headDistanceKm * 1.5)}
                    cy="0"
                    rx={Math.min(28, spreadPhysics.headDistanceKm * 2.5 + 5)}
                    ry={Math.min(16, (spreadPhysics.headDistanceKm * 2.5 + 5) / spreadPhysics.lengthToWidth)}
                    fill="rgba(245, 158, 11, 0.45)"
                    stroke="#fbbf24"
                    strokeWidth="2"
                  />
                </g>

                {/* Ignition Point Pin */}
                <circle cx="0" cy="0" r="6" fill="#ef4444" stroke="#ffffff" strokeWidth="2" />
                <circle cx="0" cy="0" r="14" fill="none" stroke="#ef4444" strokeWidth="1.5" className="animate-ping" />
              </svg>
            </div>

            <div className="mt-4 flex items-center justify-center gap-6 text-[11px] text-slate-400">
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-amber-400"></span> 1h Core Front
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-orange-500"></span> Mid Horizon
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-red-500"></span> +{simulationHorizon}h Extent
              </span>
            </div>
          </div>

          {/* Tactical Resource Staging Card */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 backdrop-blur-xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                <Shield className="h-4 w-4 text-emerald-400" />
                Incident Incident Command Staging Plan
              </h3>
              <span className="rounded bg-red-500/20 px-2 py-0.5 text-[10px] font-bold text-red-300">
                Priority 1 Containment
              </span>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-center">
                <div className="text-[10px] text-slate-400 uppercase">Projected Perimeter</div>
                <div className="mt-1 text-lg font-bold text-white">{spreadPhysics.perimeterKm} km</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-center">
                <div className="text-[10px] text-slate-400 uppercase">Fireline Intensity</div>
                <div className="mt-1 text-lg font-bold text-orange-400">{spreadPhysics.firelineIntensityKWm} kW/m</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-center">
                <div className="text-[10px] text-slate-400 uppercase">Leaf Blower Crews</div>
                <div className="mt-1 text-lg font-bold text-emerald-400">{spreadPhysics.requiredBlowers} Squads</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-center">
                <div className="text-[10px] text-slate-400 uppercase">Water Tenders</div>
                <div className="mt-1 text-lg font-bold text-cyan-400">{spreadPhysics.waterTendersNeeded} Units</div>
              </div>
            </div>

            <div className="mt-4 rounded-xl border border-amber-500/20 bg-amber-500/10 p-3 text-xs text-amber-200 flex items-start gap-2">
              <AlertOctagon className="h-4 w-4 flex-shrink-0 text-amber-400 mt-0.5" />
              <span>
                <strong>Tactical Containment Buffer:</strong> Construct counter-fire fuelbreak at minimum 1.5x flame length ({ (spreadPhysics.flameLengthM * 1.5).toFixed(1) }m wide) on the downwind ridge before head fire arrival ({spreadPhysics.headDistanceKm} km buffer).
              </span>
            </div>

          </div>

        </div>

      </div>
    </div>
  );
}
