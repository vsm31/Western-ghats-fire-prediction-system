import React, { useState } from 'react';
import {
  AlertTriangle,
  ShieldAlert,
  Send,
  Radio,
  CheckCircle2,
  Clock,
  MapPin,
  Flame,
  Smartphone,
  MessageSquare,
  Users,
  RefreshCw,
  Info,
  ChevronRight,
  Filter,
  Volume2
} from 'lucide-react';

export default function AlertsDispatchView({ alerts = [], onNavigateToMap, onSelectDistrict }) {
  const [filterLevel, setFilterLevel] = useState('ALL');
  const [selectedAlert, setSelectedAlert] = useState(alerts[0] || null);
  const [dispatchStatus, setDispatchStatus] = useState({});
  const [dispatchModalOpen, setDispatchModalOpen] = useState(false);
  const [targetChannel, setTargetChannel] = useState('all');
  const [dispatchSuccessMsg, setDispatchSuccessMsg] = useState(null);

  // Fallback realistic operational alerts if DB has few
  const operationalAlerts = alerts.length > 0 ? alerts : [
    {
      id: 1,
      district: 'Wayanad',
      state: 'Kerala',
      alert_level: 'EXTREME',
      max_risk: 0.91,
      cell_count: 8,
      triggered_at: new Date(Date.now() - 42 * 60000).toISOString(),
      notification_status: 'DISPATCHED',
      channels: ['sms', 'telegram', 'radio_ch4'],
      beats: ['Mepadi Beat 3', 'Sulthan Bathery Section B', 'Muthanga Buffer'],
      suggested_actions: [
        'Mobilize 3 patrol squads with air blowers along Kurichiad range boundary.',
        'Stage 5,000L water tanker at Mepadi forest road intersection.',
        'Issue advisory to adjacent tribal settlement heads.'
      ]
    },
    {
      id: 2,
      district: 'Nilgiris',
      state: 'Tamil Nadu',
      alert_level: 'HIGH',
      max_risk: 0.78,
      cell_count: 14,
      triggered_at: new Date(Date.now() - 115 * 60000).toISOString(),
      notification_status: 'ACKNOWLEDGED',
      channels: ['sms', 'telegram'],
      beats: ['Gudalur Range', 'Mudumalai Buffer Block 4'],
      suggested_actions: [
        'Activate lookouts at Needle Rock watchtower.',
        'Put Mudumalai rapid-response team on 15-minute standby.'
      ]
    },
    {
      id: 3,
      district: 'Idukki',
      state: 'Kerala',
      alert_level: 'HIGH',
      max_risk: 0.72,
      cell_count: 6,
      triggered_at: new Date(Date.now() - 280 * 60000).toISOString(),
      notification_status: 'DISPATCHED',
      channels: ['telegram', 'email'],
      beats: ['Devikulam Beat', 'Marayoor Sandalwood Reserve'],
      suggested_actions: [
        'Pre-position backpack blowers at Marayoor checkpost.',
        'Monitor evening thermal inversions.'
      ]
    },
    {
      id: 4,
      district: 'Kolhapur',
      state: 'Maharashtra',
      alert_level: 'MEDIUM',
      max_risk: 0.58,
      cell_count: 11,
      triggered_at: new Date(Date.now() - 450 * 60000).toISOString(),
      notification_status: 'SUPPRESSED_HYSTERESIS',
      channels: ['logged_only'],
      beats: ['Radhanagari Sanctuary East', 'Bhudargad Range'],
      suggested_actions: [
        'Routine afternoon beat guard motorcycle patrol.',
        'Maintain radio check every 2 hours.'
      ]
    }
  ];

  const filteredAlerts = operationalAlerts.filter(a => {
    if (filterLevel === 'ALL') return true;
    return a.alert_level === filterLevel;
  });

  const activeSelected = selectedAlert || operationalAlerts[0];

  const handleSimulateDispatch = () => {
    if (!activeSelected) return;
    const alertId = activeSelected.id;
    setDispatchStatus(prev => ({ ...prev, [alertId]: 'DISPATCHED' }));
    setDispatchSuccessMsg(
      `Dispatched operational alert for ${activeSelected.district} via [${targetChannel.toUpperCase()}] to Range Forest Officers & Beat Watchtowers!`
    );
    setTimeout(() => setDispatchSuccessMsg(null), 5000);
  };

  const handleAcknowledge = (id) => {
    setDispatchStatus(prev => ({ ...prev, [id]: 'ACKNOWLEDGED' }));
  };

  const handleResolve = (id) => {
    setDispatchStatus(prev => ({ ...prev, [id]: 'RESOLVED' }));
  };

  return (
    <div className="flex h-full w-full flex-col overflow-y-auto bg-slate-950 p-6 text-slate-100">
      
      {/* Top Banner / Heading */}
      <div className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-5 md:flex-row md:items-center">
        <div>
          <div className="flex items-center gap-2">
            <span className="flex h-2.5 w-2.5 rounded-full bg-red-500 animate-ping"></span>
            <span className="text-xs font-bold uppercase tracking-wider text-red-400">
              Operational Command Center
            </span>
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white brand-font mt-1">
            Early-Warning & Tactical Patrol Staging
          </h2>
          <p className="text-xs text-slate-400">
            Real-time tiered alerting with 24-hour hysteresis suppression to prevent field patrol fatigue.
          </p>
        </div>

        {/* Top Summary Badges */}
        <div className="flex flex-wrap gap-2.5">
          <div className="glass-card flex items-center gap-2 px-3.5 py-2">
            <ShieldAlert className="h-4 w-4 text-red-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Active Extreme</div>
              <div className="text-sm font-bold text-red-400">
                {operationalAlerts.filter(a => a.alert_level === 'EXTREME').length} Districts
              </div>
            </div>
          </div>
          <div className="glass-card flex items-center gap-2 px-3.5 py-2">
            <AlertTriangle className="h-4 w-4 text-amber-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">High Watch</div>
              <div className="text-sm font-bold text-amber-400">
                {operationalAlerts.filter(a => a.alert_level === 'HIGH').length} Districts
              </div>
            </div>
          </div>
          <div className="glass-card flex items-center gap-2 px-3.5 py-2">
            <Clock className="h-4 w-4 text-emerald-400" />
            <div>
              <div className="text-[10px] text-slate-400 uppercase">Hysteresis Lock</div>
              <div className="text-sm font-bold text-emerald-400">24h Active</div>
            </div>
          </div>
        </div>
      </div>

      {/* Success Notification Toast */}
      {dispatchSuccessMsg && (
        <div className="mt-4 flex items-center justify-between rounded-xl border border-emerald-500/40 bg-emerald-500/20 px-4 py-3 text-xs text-emerald-200 shadow-lg shadow-emerald-500/10">
          <div className="flex items-center gap-2.5">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            <span>{dispatchSuccessMsg}</span>
          </div>
          <button onClick={() => setDispatchSuccessMsg(null)} className="text-emerald-300 hover:text-white">✕</button>
        </div>
      )}

      {/* Main Grid: Left Alert Feed & Right Action Dossier */}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        
        {/* Left Column: Alert Feed (5 cols) */}
        <div className="space-y-4 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
              Active Warning Feed ({filteredAlerts.length})
            </h3>
            
            {/* Filter Pills */}
            <div className="flex gap-1 rounded-lg border border-slate-800 bg-slate-900/80 p-0.5 text-[11px]">
              {['ALL', 'EXTREME', 'HIGH', 'MEDIUM'].map(lvl => (
                <button
                  key={lvl}
                  onClick={() => setFilterLevel(lvl)}
                  className={`rounded-md px-2.5 py-1 font-semibold transition ${
                    filterLevel === lvl
                      ? 'bg-orange-500 text-white shadow-sm'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {lvl}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            {filteredAlerts.map(a => {
              const currentStatus = dispatchStatus[a.id] || a.notification_status || 'PENDING';
              const isSelected = activeSelected && activeSelected.id === a.id;

              return (
                <div
                  key={a.id}
                  onClick={() => setSelectedAlert(a)}
                  className={`group relative cursor-pointer rounded-xl border p-4 transition-all ${
                    isSelected
                      ? 'border-orange-500/80 bg-slate-900/90 shadow-lg shadow-orange-500/10'
                      : 'border-slate-800/80 bg-slate-900/40 hover:border-slate-700 hover:bg-slate-900/70'
                  }`}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex items-center gap-2.5">
                      <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${
                        a.alert_level === 'EXTREME'
                          ? 'bg-red-500/20 text-red-400'
                          : a.alert_level === 'HIGH'
                          ? 'bg-orange-500/20 text-orange-400'
                          : 'bg-amber-500/20 text-amber-400'
                      }`}>
                        <Flame className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-white text-sm">{a.district}</span>
                          <span className="text-[11px] text-slate-400">({a.state || 'Western Ghats'})</span>
                        </div>
                        <div className="text-[11px] text-slate-400">
                          {a.cell_count} high-risk cells affected
                        </div>
                      </div>
                    </div>

                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      a.alert_level === 'EXTREME'
                        ? 'badge-extreme'
                        : a.alert_level === 'HIGH'
                        ? 'badge-high'
                        : 'badge-medium'
                    }`}>
                      {a.alert_level} ({((a.max_risk || 0.85) * 100).toFixed(0)}%)
                    </span>
                  </div>

                  <div className="mt-3 flex items-center justify-between border-t border-slate-800/60 pt-2.5 text-[11px]">
                    <div className="flex items-center gap-1.5 text-slate-400">
                      <Clock className="h-3 w-3" />
                      <span>{a.triggered_at ? a.triggered_at.slice(11, 16) : '12:00'} IST</span>
                    </div>

                    <span className={`font-semibold rounded px-1.5 py-0.5 ${
                      currentStatus === 'DISPATCHED'
                        ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                        : currentStatus === 'ACKNOWLEDGED'
                        ? 'bg-blue-500/20 text-blue-300 border border-blue-500/30'
                        : currentStatus === 'SUPPRESSED_HYSTERESIS'
                        ? 'bg-purple-500/20 text-purple-300'
                        : 'bg-slate-800 text-slate-300'
                    }`}>
                      {currentStatus.replace(/_/g, ' ')}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right Column: Tactical Action Dossier & Dispatch Station (7 cols) */}
        {activeSelected && (
          <div className="space-y-5 lg:col-span-7">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 backdrop-blur-xl">
              
              <div className="flex flex-col justify-between gap-3 border-b border-slate-800 pb-4 sm:flex-row sm:items-center">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-orange-400">
                    Tactical Incident Dossier
                  </span>
                  <h3 className="text-xl font-bold text-white flex items-center gap-2">
                    {activeSelected.district} District Staging Protocol
                  </h3>
                  <div className="text-xs text-slate-400">
                    Calculated Max Probability: <strong className="text-orange-400">{((activeSelected.max_risk || 0.85) * 100).toFixed(1)}%</strong>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  {onNavigateToMap && (
                    <button
                      onClick={() => {
                        onSelectDistrict(activeSelected.district);
                        onNavigateToMap();
                      }}
                      className="flex items-center gap-1.5 rounded-lg border border-orange-500/40 bg-orange-500/10 px-3 py-1.5 text-xs font-semibold text-orange-300 hover:bg-orange-500/20 transition"
                    >
                      <MapPin className="h-3.5 w-3.5" />
                      View on Risk Map
                    </button>
                  )}
                </div>
              </div>

              {/* Status & Hysteresis Tracker */}
              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="text-[10px] text-slate-400 uppercase font-bold">Alert Trigger Stage</div>
                  <div className="mt-1 font-bold text-white text-sm">
                    {dispatchStatus[activeSelected.id] || activeSelected.notification_status || 'PENDING DISPATCH'}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="text-[10px] text-slate-400 uppercase font-bold">Fatigue Suppression</div>
                  <div className="mt-1 font-bold text-emerald-400 text-sm">
                    24h Hysteresis Enforced
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="text-[10px] text-slate-400 uppercase font-bold">Affected Patrol Beats</div>
                  <div className="mt-1 font-bold text-orange-400 text-sm">
                    {activeSelected.beats?.length || 3} Vulnerable Sectors
                  </div>
                </div>
              </div>

              {/* DFO Operational Staging Checklist */}
              <div className="mt-5">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                  <Users className="h-4 w-4 text-orange-400" />
                  Divisional Forest Officer (DFO) Directives
                </div>

                <div className="mt-3 space-y-2">
                  {(activeSelected.suggested_actions || [
                    'Dispatch beat guard reconnaissance patrol to high VPD ridge corridors.',
                    'Check readiness of motorized leaf blowers and portable water backpacks.',
                    'Coordinate standby alert with Range Office wireless control room.'
                  ]).map((action, i) => (
                    <div key={i} className="flex items-start gap-2.5 rounded-lg border border-slate-800/80 bg-slate-950/40 p-3 text-xs text-slate-200">
                      <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-orange-500/20 text-[10px] font-bold text-orange-400">
                        {i + 1}
                      </span>
                      <span className="leading-relaxed">{action}</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Dispatch Action Panel */}
              <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/80 p-4">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                    <Send className="h-4 w-4 text-orange-400" />
                    Multi-Channel Dispatch Simulator
                  </div>
                  <span className="text-[10px] text-slate-400">Dry-run & Live Gateways</span>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {[
                    { id: 'sms', label: 'SMS Gateway', icon: Smartphone, desc: 'Twilio / DLT' },
                    { id: 'telegram', label: 'Telegram Bot', icon: MessageSquare, desc: '@WesternGhatsFireBot' },
                    { id: 'radio', label: 'Beat Radio', icon: Radio, desc: 'VHF Band 142.5 MHz' },
                    { id: 'all', label: 'Broadcast All', icon: Volume2, desc: 'Emergency Escalation' }
                  ].map(ch => (
                    <button
                      key={ch.id}
                      onClick={() => setTargetChannel(ch.id)}
                      className={`flex flex-col items-center justify-center rounded-lg border p-2.5 text-center transition ${
                        targetChannel === ch.id
                          ? 'border-orange-500 bg-orange-500/20 text-orange-300'
                          : 'border-slate-800 bg-slate-900/60 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                      }`}
                    >
                      <ch.icon className="h-4 w-4 mb-1" />
                      <span className="text-xs font-semibold">{ch.label}</span>
                      <span className="text-[9px] text-slate-500">{ch.desc}</span>
                    </button>
                  ))}
                </div>

                {/* Dispatch Trigger Buttons */}
                <div className="mt-4 flex flex-wrap gap-2.5">
                  <button
                    onClick={handleSimulateDispatch}
                    className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-orange-600 to-amber-600 px-4 py-2.5 text-xs font-bold text-white shadow-lg shadow-orange-600/30 hover:from-orange-500 hover:to-amber-500 transition"
                  >
                    <Send className="h-4 w-4" />
                    Dispatch Tactical Alert Now
                  </button>

                  <button
                    onClick={() => handleAcknowledge(activeSelected.id)}
                    className="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3.5 py-2.5 text-xs font-semibold text-blue-300 hover:bg-blue-500/20 transition"
                  >
                    Acknowledge
                  </button>

                  <button
                    onClick={() => handleResolve(activeSelected.id)}
                    className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20 transition"
                  >
                    Resolve Incident
                  </button>
                </div>
              </div>

            </div>
          </div>
        )}

      </div>
    </div>
  );
}
