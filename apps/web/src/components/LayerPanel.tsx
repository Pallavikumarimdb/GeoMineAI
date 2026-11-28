import React from "react";
import type { LayerItem } from "../api/client";

interface LayerPanelProps {
  layers: LayerItem[];
  activeLayer: string;
  onSelectLayer: (name: string) => void;
  opacity: number;
  onChangeOpacity: (val: number) => void;
  showDeposits: boolean;
  onToggleDeposits: (val: boolean) => void;
  loading: boolean;
}

export const LayerPanel: React.FC<LayerPanelProps> = ({
  layers,
  activeLayer,
  onSelectLayer,
  opacity,
  onChangeOpacity,
  showDeposits,
  onToggleDeposits,
  loading,
}) => (
  <section className="panel-card" aria-label="Map layers">
    <div className="section-head">
      <div className="icon-badge violet" aria-hidden="true">
        ◈
      </div>
      <div>
        <h2>Map Layers</h2>
        <span className="section-sub">Prospectivity &amp; component overlays</span>
      </div>
    </div>

    {loading ? (
      <div className="skeleton" aria-label="Loading layers" />
    ) : (
      <fieldset style={{ border: "none", padding: 0, margin: 0 }}>
        <legend className="sr-only">Active prospectivity overlay</legend>
        <div className="radio-list" role="radiogroup" aria-label="Score overlay">
          {layers.map((lyr) => {
            const isSelected = activeLayer === lyr.name;
            return (
              <label key={lyr.name} className={`radio-item ${isSelected ? "active" : ""}`}>
                <input
                  type="radio"
                  name="overlay-layer"
                  value={lyr.name}
                  checked={isSelected}
                  onChange={() => onSelectLayer(lyr.name)}
                />
                <span>{lyr.title}</span>
              </label>
            );
          })}
        </div>
      </fieldset>
    )}

    <div className="field-row" style={{ marginTop: "0.7rem" }}>
      <label htmlFor="overlay-opacity">Overlay opacity ({Math.round(opacity * 100)}%)</label>
      <input
        id="overlay-opacity"
        type="range"
        min={0}
        max={1}
        step={0.05}
        value={opacity}
        onChange={(e) => onChangeOpacity(Number(e.target.value))}
      />
    </div>

    <label className="radio-item" style={{ marginTop: "0.35rem" }}>
      <input
        type="checkbox"
        checked={showDeposits}
        onChange={(e) => onToggleDeposits(e.target.checked)}
      />
      <span>Show 28 known IOCG deposits</span>
    </label>
  </section>
);
