import React from "react";
import type { LayerItem } from "../api/client";

interface LegendProps {
  layer: LayerItem | undefined;
}

export const Legend: React.FC<LegendProps> = ({ layer }) => {
  if (!layer) return null;
  return (
    <div className="panel-card" aria-label="Map layer legend">
      <div style={{ fontWeight: 700, fontSize: "0.82rem" }}>{layer.title}</div>
      <div className="legend-bar" aria-hidden="true" />
      <div className="legend-ticks">
        <span>0% (Low)</span>
        <span>50%</span>
        <span>100% (High)</span>
      </div>
      <div style={{ fontSize: "0.74rem", color: "var(--text-muted)", marginTop: "0.25rem" }}>
        {layer.legend}
      </div>
    </div>
  );
};
