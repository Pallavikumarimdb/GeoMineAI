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
        <div role="radiogroup" aria-label="Score overlay">
          {(
            [
              {
                label: "Prospectivity",
                items: layers.filter((l) => l.name === "baseline" || l.name === "logreg"),
              },
              {
                label: "Components",
                items: layers.filter(
                  (l) =>
                    l.name.startsWith("comp_") ||
                    l.title.toLowerCase().startsWith("component")
                ),
              },
              {
                label: "Reference",
                items: layers.filter(
                  (l) =>
                    l.name !== "baseline" &&
                    l.name !== "logreg" &&
                    !l.name.startsWith("comp_") &&
                    !l.title.toLowerCase().startsWith("component")
                ),
              },
            ] as const
          )
            .filter((g) => g.items.length > 0)
            .map((group) => (
              <div className="layer-group" key={group.label}>
                <div className="layer-group-label">{group.label}</div>
                <div className="radio-list">
                  {group.items.map((lyr) => {
                    const isSelected = activeLayer === lyr.name;
                    return (
                      <label
                        key={lyr.name}
                        className={`radio-item ${isSelected ? "active" : ""}`}
                      >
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
              </div>
            ))}
        </div>
      </fieldset>
    )}

    <div className="panel-divider" />

    <div className="field-row">
      <div className="field-label-row">
        <label htmlFor="overlay-opacity">Overlay opacity</label>
        <span className="value-tag">{Math.round(opacity * 100)}%</span>
      </div>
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

    <label className="radio-item" style={{ marginTop: "0.3rem" }}>
      <input
        type="checkbox"
        checked={showDeposits}
        onChange={(e) => onToggleDeposits(e.target.checked)}
      />
      <span>Show known IOCG deposits</span>
      <span className="value-tag" style={{ marginLeft: "auto" }}>
        28
      </span>
    </label>
    <p
      style={{
        margin: "0.5rem 0 0",
        fontSize: "0.68rem",
        color: "var(--text-muted)",
        lineHeight: 1.4,
      }}
    >
      Some inputs are coarse regional models, so large squares are expected.
    </p>
  </section>
);
