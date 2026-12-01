import React from "react";
import type { LayerItem } from "../api/client";

interface LegendProps {
  layer: LayerItem | undefined;
}

const DEFAULT_PALETTE = [
  "#440154",
  "#482878",
  "#3e4989",
  "#31688e",
  "#26828e",
  "#1f9e89",
  "#35b779",
  "#6ece58",
  "#fde725",
];

export const Legend: React.FC<LegendProps> = ({ layer }) => {
  if (!layer) return null;
  const stops = layer.palette && layer.palette.length >= 2 ? layer.palette : DEFAULT_PALETTE;
  return (
    <div className="panel-card" aria-label="Map layer legend">
      <div
        style={{
          display: "flex",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: "0.5rem",
        }}
      >
        <span style={{ fontWeight: 650, fontSize: "0.75rem" }}>{layer.title}</span>
        <span style={{ fontSize: "0.63rem", color: "var(--text-muted)" }}>Relative score</span>
      </div>
      <div
        className="legend-bar"
        aria-hidden="true"
        style={{ background: `linear-gradient(90deg, ${stops.join(", ")})` }}
      />
      <div className="legend-ticks">
        <span>Low (0)</span>
        <span>50</span>
        <span>High (100)</span>
      </div>
      <div style={{ fontSize: "0.66rem", color: "var(--text-muted)", marginTop: "0.3rem", lineHeight: 1.4 }}>
        {layer.legend}
      </div>
      <div className="legend-markers" aria-label="Map marker legend">
        <span className="legend-marker-item">
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
            <circle cx="5" cy="5" r="3.8" fill="#38bdf8" stroke="#07090f" strokeWidth="1.2" />
          </svg>
          Tennant Creek
        </span>
        <span className="legend-marker-item">
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
            <polygon points="5,1 9,5 5,9 1,5" fill="#10b981" stroke="#07090f" strokeWidth="1.2" />
          </svg>
          Cloncurry–Mt Isa
        </span>
        <span className="legend-marker-item">
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
            <circle cx="5" cy="5" r="3.5" fill="#f59e0b" stroke="#ffffff" strokeWidth="1.4" />
          </svg>
          Selected
        </span>
      </div>
    </div>
  );
};
