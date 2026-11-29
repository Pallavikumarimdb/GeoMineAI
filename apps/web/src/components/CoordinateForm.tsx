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

  const handlePlaceChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const place = places.find((p) => p.name === e.target.value);
    if (place) selectPlace(place);
  };

  return (
    <section className="panel-card" aria-label="Coordinate lookup">
      <div className="section-head">
        <div className="icon-badge teal" aria-hidden="true">
          ⌖
        </div>
        <div>
          <h2>Jump to Location</h2>
          <span className="section-sub">Study districts &amp; coordinates</span>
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
            >
              <div>
                <div className="location-card-name">{p.name}</div>
                <div className="section-sub">{p.note}</div>
              </div>
              <span className="location-card-coords">
                {p.lat.toFixed(2)}, {p.lon.toFixed(2)}
              </span>
            </button>
          ))}
        </div>
      )}

      <div className="field-row">
        <label htmlFor="place-select">Reference town</label>
        <select id="place-select" defaultValue="" onChange={handlePlaceChange}>
          <option value="" disabled>
            Select a town...
          </option>
          {places.map((p) => (
            <option key={p.name} value={p.name}>
              {p.name} ({p.note})
            </option>
          ))}
        </select>
      </div>

      <form onSubmit={handleSubmit} noValidate>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
          <div className="field-row">
            <label htmlFor="coord-lat">Latitude (WGS84)</label>
            <input
              id="coord-lat"
              type="text"
              inputMode="decimal"
              value={latStr}
              onChange={(e) => setLatStr(e.target.value)}
            />
          </div>
          <div className="field-row">
            <label htmlFor="coord-lon">Longitude (WGS84)</label>
            <input
              id="coord-lon"
              type="text"
              inputMode="decimal"
              value={lonStr}
              onChange={(e) => setLonStr(e.target.value)}
            />
          </div>
        </div>
        <button type="submit" className="btn btn-primary" style={{ width: "100%", marginTop: "0.1rem" }}>
          🔍 Inspect Cell
        </button>
      </form>

      {localError && (
        <div style={{ marginTop: "0.45rem" }}>
          <ErrorState message={localError} />
        </div>
      )}
      {!localError && errorMessage && (
        <div style={{ marginTop: "0.45rem" }}>
          <ErrorState message={errorMessage} hint={errorHint} />
        </div>
      )}
    </section>
  );
};
