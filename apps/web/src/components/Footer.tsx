import React from "react";
import type { HealthResponse } from "../api/client";

interface FooterProps {
  health: HealthResponse | null;
}

export const Footer: React.FC<FooterProps> = ({ health }) => {
  const versions = health
    ? Object.entries(health.model_versions)
        .map(([k, v]) => `${k}: ${v}`)
        .join(" | ")
    : "Model versions unavailable";

  return (
    <footer className="app-footer">
      <span>Contains data from Geoscience Australia, licensed under CC BY 4.0.</span>
      <span>{versions}</span>
    </footer>
  );
};
