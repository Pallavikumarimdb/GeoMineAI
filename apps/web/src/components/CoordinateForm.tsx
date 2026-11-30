import React, { useState } from "react";
import type { PlaceItem } from "../api/client";
import { ErrorState } from "./ErrorState";

interface CoordinateFormProps {
  places: PlaceItem[];
  onInspect: (lat: number, lon: number) => void;
  errorMessage?: string | null;
  errorHint?: string;
}

export const CoordinateForm: React.FC<CoordinateFormProps> = ({
  places,
  onInspect,
  errorMessage,
  errorHint,
}) => {
  const [latStr, setLatStr] = useState("-20.70");
  const [lonStr, setLonStr] = useState("140.50");
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const lat = Number(latStr);
    const lon = Number(lonStr);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      setLocalError("Please enter valid numeric latitude and longitude.");
      return;
    }
    setLocalError(null);
    onInspect(lat, lon);
  };

  const selectPlace = (place: PlaceItem) => {
    setLatStr(String(place.lat));
    setLonStr(String(place.lon));
    setLocalError(null);
    onInspect(place.lat, place.lon);
  };

  return (
    <section className="panel-card" aria-label="Coordinate lookup">
      <div className="section-head">
        <div className="icon-badge teal" aria-hidden="true">
          ⌖
        </div>
        <div>
          <h2>Jump to Location</h2>
          <span className="section-sub">Quick-start districts or enter coordinates</span>
        </div>
      </div>

      {places.length > 0 && (
        <div className="location-list" aria-label="Quick study locations">
          {places.map((p) => (
            <button
              key={p.name}
              type="button"
              className="location-card"
              onClick={() => selectPlace(p)}
              title={`${p.name} — ${p.note}`}
            >
              <span className="location-main">
                <span className="location-card-name">{p.name}</span>
                <span className="location-note">{p.note}</span>
              </span>
              <span className="location-card-coords">
                {p.lat.toFixed(2)}, {p.lon.toFixed(2)}
              </span>
            </button>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
          <div className="field-row">
            <label htmlFor="coord-lat">Latitude</label>
            <input
              id="coord-lat"
              type="text"
              inputMode="decimal"
              placeholder="-20.70"
              value={latStr}
              onChange={(e) => setLatStr(e.target.value)}
            />
          </div>
          <div className="field-row">
            <label htmlFor="coord-lon">Longitude</label>
            <input
              id="coord-lon"
              type="text"
              inputMode="decimal"
              placeholder="140.50"
              value={lonStr}
              onChange={(e) => setLonStr(e.target.value)}
            />
          </div>
        </div>
        <button
          type="submit"
          className="btn btn-primary"
          style={{ width: "100%", marginTop: "0.15rem" }}
        >
          <svg
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
            aria-hidden="true"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          Inspect cell
        </button>
      </form>

      {localError && (
        <div style={{ marginTop: "0.5rem" }}>
          <ErrorState message={localError} />
        </div>
      )}
      {!localError && errorMessage && (
        <div style={{ marginTop: "0.5rem" }}>
          <ErrorState message={errorMessage} hint={errorHint} />
        </div>
      )}
    </section>
  );
};
