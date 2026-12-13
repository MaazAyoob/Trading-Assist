import React, { useEffect, useState } from 'react';
import { useShallow } from 'zustand/react/shallow';
import { useMarketStore } from '../../stores/marketStore';
import { fetchProfileMetrics } from '../../services/api';
import { ShieldAlert, Zap, Clock, DollarSign, BarChart2, AlertTriangle } from 'lucide-react';

export const ProfileMetrics: React.FC = () => {
  const { symbol, selectedProfileId, activeProfileResult, profilesList } = useMarketStore(
    useShallow((s) => ({
      symbol: s.symbol,
      selectedProfileId: s.selectedProfileId,
      activeProfileResult: s.activeProfileResult,
      profilesList: s.profilesList,
    }))
  );
  const [metrics, setMetrics] = useState<any | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const isCustom1h = selectedProfileId === 'ANALYSIS_1H_CUSTOM';
  const effectiveProfileId = isCustom1h ? 'TRADING_15M_V1' : selectedProfileId;
  const profile = profilesList.find((p) => p.profile_id === effectiveProfileId);

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setError(null);

    fetchProfileMetrics(effectiveProfileId, symbol, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setMetrics(data);
          setIsLoading(false);
        }
      })
      .catch((err) => {
        if (controller.signal.aborted || err?.name === 'AbortError' || err?.name === 'CanceledError') {
          return;
        }
        setMetrics(null);
        setError(err instanceof Error ? err.message : 'Failed to load profile benchmark metrics');
        setIsLoading(false);
      });

    return () => {
      controller.abort();
    };
  }, [effectiveProfileId, symbol]);

  const costTiers = activeProfileResult?.cost_sensitivity || [];
  const fwd = metrics?.forward_returns || {};
  const density = metrics?.signal_density;

  return (
    <div className="p-4 bg-slate-950/90 border border-slate-800 rounded-xl space-y-4 font-mono select-none">
      {/* Synthetic Benchmark Notice */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-amber-950/30 border border-amber-700/40 text-[11px] font-sans text-amber-200">
        <div className="flex items-center gap-1.5">
          <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
          <span>
            <strong>Synthetic Research Benchmark:</strong> Horizon returns & density below are computed on synthetic multi-timeframe calibration data for {symbol}, not live exchange history.
            {isCustom1h && ' (1h timeframe falls back to TRADING 15m profile benchmark.)'}
          </span>
        </div>
        {isLoading && <span className="text-[10px] font-mono text-amber-300">Loading...</span>}
      </div>

      {error && (
        <div className="px-3 py-2 rounded-lg bg-rose-950/40 border border-rose-500/40 text-xs text-rose-300 font-sans">
          Benchmark unavailable: {error}
        </div>
      )}

      {/* Header Banner */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold text-slate-100 font-sans">
              {profile?.display_name || effectiveProfileId} Horizon Research Metrics
            </span>
            <span className="text-[10px] px-1.5 py-0.2 rounded bg-indigo-950/60 border border-indigo-700/50 text-indigo-300 font-bold">
              {profile?.primary_timeframe || (isCustom1h ? '15m baseline' : '—')} Primary
            </span>
          </div>
          <p className="text-xs text-slate-400 font-sans mt-0.5">
            Holding Horizon: <strong className="text-slate-200">{profile?.expected_holding_horizon || '—'}</strong>
          </p>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <div className="bg-slate-900 px-2.5 py-1 rounded border border-slate-800 text-slate-300 flex items-center gap-1.5">
            <Zap className="w-3.5 h-3.5 text-indigo-400" />
            <span>
              Signals/Day:{' '}
              <strong className="text-emerald-400">
                {density?.signals_per_day !== undefined ? density.signals_per_day : '—'}
              </strong>
            </span>
          </div>
          <div className="bg-slate-900 px-2.5 py-1 rounded border border-slate-800 text-slate-300 flex items-center gap-1.5">
            <BarChart2 className="w-3.5 h-3.5 text-teal-400" />
            <span>
              Clustering:{' '}
              <strong className="text-slate-200">
                {density?.clustering_factor !== undefined
                  ? `${(density.clustering_factor * 100).toFixed(1)}%`
                  : '—'}
              </strong>
            </span>
          </div>
        </div>
      </div>

      {/* Grid 1: Forward Returns Horizon (1C, 3C, 5C, 10C, 20C) */}
      <div>
        <div className="text-xs font-bold text-slate-300 uppercase tracking-wider mb-2 flex items-center gap-1.5 font-sans">
          <Clock className="w-3.5 h-3.5 text-indigo-400" />
          Forward Returns Across Candlestick Horizons
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
          {['1C', '3C', '5C', '10C', '20C'].map((hKey) => {
            const hData = fwd[hKey];
            const median = hData?.median_return_pct;
            const posRate = hData?.positive_rate_pct;
            return (
              <div key={hKey} className="bg-slate-900/80 p-2.5 rounded-lg border border-slate-800 text-center">
                <div className="text-[10px] text-slate-400 font-bold uppercase mb-1">
                  Horizon {hKey}
                </div>
                <div className="text-sm font-black text-slate-100 font-mono">
                  {typeof median === 'number'
                    ? `${median >= 0 ? '+' : ''}${median.toFixed(2)}%`
                    : '—'}
                </div>
                <div className="text-[10px] text-slate-400 mt-1 flex justify-between px-1">
                  <span>Pos Rate:</span>
                  <span className="text-emerald-400 font-bold">
                    {typeof posRate === 'number' ? `${posRate.toFixed(1)}%` : '—'}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Grid 2: Transaction Cost Sensitivity Table */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <div className="text-xs font-bold text-slate-300 uppercase tracking-wider flex items-center gap-1.5 font-sans">
            <DollarSign className="w-3.5 h-3.5 text-indigo-400" />
            Transaction Cost Sensitivity Analysis
          </div>
          {activeProfileResult?.cost_warning && (
            <div className="flex items-center gap-1 text-[11px] font-sans text-amber-400 bg-amber-950/40 px-2 py-0.5 rounded border border-amber-800/60">
              <ShieldAlert className="w-3 h-3 text-amber-400" />
              <span>{activeProfileResult.cost_warning}</span>
            </div>
          )}
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-800">
          {costTiers.length === 0 ? (
            <div className="p-4 text-center text-xs text-slate-400 font-sans">
              {activeProfileResult
                ? 'No cost-sensitivity tiers emitted for current market/profile state.'
                : 'Awaiting live profile evaluation result...'}
            </div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900 text-slate-400 text-[10px] uppercase tracking-wider font-semibold border-b border-slate-800">
                <tr>
                  <th className="p-2">Fee Tier</th>
                  <th className="p-2">Round-Trip Cost</th>
                  <th className="p-2">Raw Return</th>
                  <th className="p-2">Cost-Adjusted Return</th>
                  <th className="p-2">Cost Viability</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {costTiers.map((tier) => (
                  <tr key={tier.cost_bps} className="hover:bg-slate-900/40">
                    <td className="p-2 font-bold text-indigo-300 font-mono">
                      {tier.cost_bps} bps
                    </td>
                    <td className="p-2 text-slate-300 font-mono">
                      {(tier.cost_bps * 0.02).toFixed(2)}%
                    </td>
                    <td className="p-2 font-mono text-slate-200">
                      {tier.raw_analytical_return_pct >= 0 ? '+' : ''}{tier.raw_analytical_return_pct.toFixed(2)}%
                    </td>
                    <td className={`p-2 font-mono font-bold ${tier.estimated_cost_adjusted_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {tier.estimated_cost_adjusted_return_pct >= 0 ? '+' : ''}{tier.estimated_cost_adjusted_return_pct.toFixed(2)}%
                    </td>
                    <td className="p-2">
                      <span className={`text-[10px] px-1.5 py-0.2 rounded font-bold ${
                        tier.is_cost_viable ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30' : 'bg-rose-500/10 text-rose-400 border border-rose-500/30'
                      }`}>
                        {tier.is_cost_viable ? 'VIABLE' : 'DRAGGED'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
};
