import React from "react";
import type { LayerItem } from "../api/client";

interface LegendProps {
  layer: LayerItem | undefined;
}

export const Legend: React.FC<LegendProps> = ({ layer }) => {
  if (!layer) return null;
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
      <div className="legend-bar" aria-hidden="true" />
      <div className="legend-ticks">
        <span>Low</span>
        <span>50%</span>
        <span>High</span>
      </div>
      <div style={{ fontSize: "0.66rem", color: "var(--text-muted)", marginTop: "0.3rem", lineHeight: 1.4 }}>
        {layer.legend}
      </div>
    </div>
  );
};
