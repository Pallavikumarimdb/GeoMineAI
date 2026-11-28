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

  const handlePlaceChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const place = places.find((p) => p.name === e.target.value);
    if (!place) return;
    setLatStr(String(place.lat));
    setLonStr(String(place.lon));
    setLocalError(null);
    onInspect(place.lat, place.lon);
  };

  return (
    <section className="panel-card" aria-label="Coordinate lookup">
      <h2>Jump to Location</h2>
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
        <div className="field-row">
          <label htmlFor="coord-lat">Latitude (WGS84 / GDA94)</label>
          <input
            id="coord-lat"
            type="text"
            inputMode="decimal"
            value={latStr}
            onChange={(e) => setLatStr(e.target.value)}
          />
        </div>
        <div className="field-row">
          <label htmlFor="coord-lon">Longitude (WGS84 / GDA94)</label>
          <input
            id="coord-lon"
            type="text"
            inputMode="decimal"
            value={lonStr}
            onChange={(e) => setLonStr(e.target.value)}
          />
        </div>
        <button type="submit" className="btn btn-primary" style={{ width: "100%" }}>
          Inspect Cell
        </button>
      </form>

      {localError && (
        <div style={{ marginTop: "0.4rem" }}>
          <ErrorState message={localError} />
        </div>
      )}
      {!localError && errorMessage && (
        <div style={{ marginTop: "0.4rem" }}>
          <ErrorState message={errorMessage} hint={errorHint} />
        </div>
      )}
    </section>
  );
};
