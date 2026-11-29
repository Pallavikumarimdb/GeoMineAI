import type { components } from "./generated";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type MetaResponse = components["schemas"]["MetaResponse"];
export type CellResponse = components["schemas"]["CellResponse"];
export type ExplainResponse = components["schemas"]["ExplainResponse"];
export type TargetsResponse = components["schemas"]["TargetsResponse"];
export type TargetItem = components["schemas"]["TargetItem"];
export type CompareRequest = components["schemas"]["CompareRequest"];
export type CompareResponse = components["schemas"]["CompareResponse"];
export type PlacesResponse = components["schemas"]["PlacesResponse"];
export type PlaceItem = components["schemas"]["PlaceItem"];
export type LayersResponse = components["schemas"]["LayersResponse"];
export type LayerItem = components["schemas"]["LayerItem"];
export type AskRequest = components["schemas"]["AskRequest"];
export type AskResponse = components["schemas"]["AskResponse"];

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    hint?: string;
  };
}

export class GeoMineApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly hint?: string;

  constructor(status: number, code: string, message: string, hint?: string) {
    super(message);
    this.name = "GeoMineApiError";
    this.status = status;
    this.code = code;
    this.hint = hint;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const text = await res.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }
  if (!res.ok) {
    const errObj = (parsed as ApiErrorBody | null)?.error;
    if (errObj && typeof errObj.code === "string" && typeof errObj.message === "string") {
      throw new GeoMineApiError(res.status, errObj.code, errObj.message, errObj.hint);
    }
    throw new GeoMineApiError(res.status, "http_error", `Request failed (${res.status})`);
  }
  return parsed as T;
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>("/health"),
  getMeta: () => requestJson<MetaResponse>("/meta"),
  getPlaces: () => requestJson<PlacesResponse>("/places"),
  getLayers: () => requestJson<LayersResponse>("/layers"),
  getDeposits: () => requestJson<GeoJSON.FeatureCollection>("/deposits"),
  getFootprint: () => requestJson<GeoJSON.FeatureCollection>("/layers/footprint.geojson"),
  getCell: (lat: number, lon: number, model: "baseline" | "logreg" = "baseline") =>
    requestJson<CellResponse>(`/cell?lat=${lat}&lon=${lon}&model=${model}`),
  getExplain: (lat: number, lon: number, model: "baseline" | "logreg" = "baseline") =>
    requestJson<ExplainResponse>(`/explain?lat=${lat}&lon=${lon}&model=${model}`),
  getTargets: (params: {
    n: number;
    min_km_from_known: number;
    min_spacing_km?: number;
    model?: "baseline" | "logreg";
  }) => {
    const q = new URLSearchParams({
      n: String(params.n),
      min_km_from_known: String(params.min_km_from_known),
      min_spacing_km: String(params.min_spacing_km ?? 20),
      model: params.model ?? "baseline",
    });
    return requestJson<TargetsResponse>(`/targets?${q.toString()}`);
  },
  compare: (body: CompareRequest) =>
    requestJson<CompareResponse>("/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  ask: (body: AskRequest, signal?: AbortSignal) =>
    requestJson<AskResponse>("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
};
