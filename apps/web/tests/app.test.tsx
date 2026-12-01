import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { apiClient, GeoMineApiError, type ExplainResponse, type TargetsResponse } from "../src/api/client";
import { AnalystPanel } from "../src/components/AnalystPanel";
import { CoordinateForm } from "../src/components/CoordinateForm";
import { ExplainPanel } from "../src/components/ExplainPanel";
import { LayerPanel } from "../src/components/LayerPanel";
import { TargetsPanel } from "../src/components/TargetsPanel";

const SAMPLE_EXPLAIN: ExplainResponse = {
  cell_id: "c_374_399",
  query_lat: -20.7,
  query_lon: 140.5,
  cell_lat: -20.6979,
  cell_lon: 140.4941,
  score: 15.3,
  percentile: 76.1,
  components: { source: 0.17, energy: 0.11, pathway: 0.59, deposition: 0.05 },
  confidence: "medium",
  model: "baseline",
  model_version: "1.0.0",
  model_role: "primary",
  contributions: {
    component_log_terms: { source: -0.45, energy: -0.55, pathway: -0.13, deposition: -0.75 },
    intercept: null,
    families: [
      {
        family: "P3",
        label: "Lithospheric block boundaries",
        component: "pathway",
        contribution: -0.02,
        lift: 0.056,
      },
    ],
  },
  top_contributor: {
    family: "P3",
    layer_title: "Lithospheric block boundaries",
    component: "pathway",
    text: "Lithospheric block boundary zone nearby (pathway) (+0.056)",
  },
  top_drivers: [
    {
      text: "Lithospheric block boundary zone nearby (pathway) (+0.056)",
      family: "P3",
      component: "pathway",
      lift: 0.056,
      contribution: -0.02,
    },
  ],
  limiting_factors: [
    {
      text: "Mafic intrusive complex at depth (energy) (below typical, -0.072)",
      family: "D3",
      component: "energy",
      lift: -0.072,
      contribution: -0.547,
    },
  ],
  coverage: {
    evidence_bases_present: ["geophysics", "crustal_model"],
    evidence_bases_silent: ["geology_mapping"],
    missing_layers: 0,
    confidence: "medium",
    notes: "Supported by 2/3 evidence bases.",
  },
  nearest_known_deposit: {
    name: "Great Australia",
    distance_km: 3.05,
    type: "Ernest Henry-type copper-gold",
  },
  caveats: ["relative ranking, not a probability"],
  comparison: {
    ga_comprehensive: {
      score: 0.167,
      percentile: 74.3,
      percentile_diff: 1.8,
      largest_component_gap: { component: "source", gap_points: -2.7 },
    },
  },
};

describe("GeoMine Web", () => {
  it("maps API error JSON into GeoMineApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "out_of_bounds",
            message: "Coordinates are outside.",
            hint: "Coordinates look swapped; try lat=-20.7, lon=140.5.",
          },
        }),
        { status: 422 }
      )
    );
    await expect(apiClient.getCell(140.5, -20.7)).rejects.toMatchObject({
      name: "GeoMineApiError",
      status: 422,
      code: "out_of_bounds",
      hint: "Coordinates look swapped; try lat=-20.7, lon=140.5.",
    });
    vi.restoreAllMocks();
  });

  it("renders ExplainPanel components, drivers, coverage chips, caveats, and low-confidence warning", () => {
    const lowData: ExplainResponse = { ...SAMPLE_EXPLAIN, confidence: "low" };
    render(
      <ExplainPanel
        data={lowData}
        model="baseline"
        onChangeModel={vi.fn()}
        loading={false}
        error={null}
      />
    );
    expect(screen.getByText(/Low data coverage/i)).toBeInTheDocument();
    expect(screen.getByText("Percentile 76.1")).toBeInTheDocument();
    expect(screen.getByText("Source")).toBeInTheDocument();
    expect(screen.getByText("Present: geophysics")).toBeInTheDocument();
    expect(screen.getByText("Silent: geology_mapping")).toBeInTheDocument();
    expect(screen.getByText("relative ranking, not a probability")).toBeInTheDocument();
  });

  it("supports keyboard navigation and selection in TargetsPanel plus empty state", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const targetsData: TargetsResponse = {
      params: {},
      n_returned: 2,
      districts_represented: ["Tennant Creek"],
      targets: [
        {
          rank: 1,
          cell_id: "c_1",
          district: "Tennant Creek",
          lat: -19.9,
          lon: 134.8,
          score: 75.3,
          percentile: 100.0,
          confidence: "high",
          reason: "Mafic intrusive complex at depth (energy) (+0.473)",
          nearest_known_deposit: null,
          top_drivers: [],
        },
        {
          rank: 2,
          cell_id: "c_2",
          district: "Tennant Creek",
          lat: -19.3,
          lon: 133.9,
          score: 71.8,
          percentile: 100.0,
          confidence: "high",
          reason: "Metasomatised mantle (+0.448)",
          nearest_known_deposit: null,
          top_drivers: [],
        },
      ],
    };

    const { rerender } = render(
      <TargetsPanel
        data={targetsData}
        n={10}
        minKm={10}
        onChangeParams={vi.fn()}
        onSelectTarget={onSelect}
        selectedCellId={null}
        loading={false}
        error={null}
        onRetry={vi.fn()}
      />
    );

    const firstBtn = screen.getByRole("button", { name: /#1/i });
    firstBtn.focus();
    await user.keyboard("{ArrowDown}");
    const secondBtn = screen.getByRole("button", { name: /#2/i });
    expect(secondBtn).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith(targetsData.targets[1]);

    rerender(
      <TargetsPanel
        data={{ params: {}, n_returned: 0, districts_represented: [], message: "No targets matched.", targets: [] }}
        n={10}
        minKm={10}
        onChangeParams={vi.fn()}
        onSelectTarget={onSelect}
        selectedCellId={null}
        loading={false}
        error={null}
        onRetry={vi.fn()}
      />
    );
    expect(screen.getByText("No targets matched.")).toBeInTheDocument();
  });

  it("switches overlays in LayerPanel", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <LayerPanel
        layers={[
          { name: "baseline", title: "Baseline", description: "", bounds: [[0, 0], [1, 1]], legend: "", width: 10, height: 10 },
          { name: "logreg", title: "LogReg", description: "", bounds: [[0, 0], [1, 1]], legend: "", width: 10, height: 10 },
        ]}
        activeLayer="baseline"
        onSelectLayer={onSelect}
        opacity={0.75}
        onChangeOpacity={vi.fn()}
        showDeposits
        onToggleDeposits={vi.fn()}
        loading={false}
      />
    );
    await user.click(screen.getByRole("radio", { name: "LogReg" }));
    expect(onSelect).toHaveBeenCalledWith("logreg");
    expect(
      screen.getByText("Some inputs are coarse regional models, so large squares are expected.")
    ).toBeInTheDocument();
  });

  it("shows API hint for swapped coordinates in CoordinateForm", () => {
    render(
      <CoordinateForm
        places={[{ name: "Cloncurry", lat: -20.7, lon: 140.5, note: "approx" }]}
        onInspect={vi.fn()}
        errorMessage="Coordinates outside study area."
        errorHint="Coordinates look swapped; try lat=-20.7, lon=140.5."
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/swapped/i);
  });

  it("shows friendly message in AnalystPanel when /ask returns 503", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "ask").mockRejectedValueOnce(
      new GeoMineApiError(503, "analyst_unavailable", "Not enabled")
    );
    render(<AnalystPanel />);
    await user.type(screen.getByLabelText(/Ask an exploration question/i), "Why Cloncurry?");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/not available right now/i);
    });
    vi.restoreAllMocks();
  });

  it("renders AnalystPanel success, unverified warning, and 429 rate-limit states", async () => {
    const user = userEvent.setup();
    const spy = vi
      .spyOn(apiClient, "ask")
      .mockResolvedValueOnce({
        conversation_id: "conv-1",
        answer: "Score is 15.3 (76.1st percentile).",
        tool_calls: [
          {
            name: "explain_location",
            arguments: { lat: -20.7, lon: 140.5 },
            endpoint: "GET /explain",
            status: 200,
            duration_ms: 12.4,
          },
        ],
        groundedness: {
          checked: true,
          passed: true,
          n_numbers: 2,
          ungrounded_numbers: [],
          notes: "All figures verified.",
        },
        model: "mock-llm",
        timings: { llm_ms: 10.0, tools_ms: 12.4, total_ms: 22.4 },
      })
      .mockResolvedValueOnce({
        conversation_id: "conv-1",
        answer: "Verified fallback values.",
        tool_calls: [],
        groundedness: {
          checked: true,
          passed: false,
          n_numbers: 1,
          ungrounded_numbers: ["99.9"],
          notes: "Fallback used.",
        },
        model: "mock-llm",
        timings: { llm_ms: 5.0, tools_ms: 0.0, total_ms: 5.0 },
      })
      .mockRejectedValueOnce(
        new GeoMineApiError(429, "rate_limited", "Too many AI analyst requests.")
      );

    render(<AnalystPanel selectedPoint={{ lat: -20.7, lon: 140.5 }} selectedModel="baseline" />);
    await user.type(screen.getByLabelText(/Ask an exploration question/i), "Score here?");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));

    await waitFor(() => {
      expect(screen.getByText(/All 2 figures verified against tool results/i)).toBeInTheDocument();
      expect(screen.getByText(/Tool calls \(1\)/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/Ask an exploration question/i), "Follow up?");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));
    await waitFor(() => {
      expect(screen.getByText(/Unverified figures: 99.9/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/Ask an exploration question/i), "Third?");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Too many AI analyst requests/i);
    });
    expect(spy).toHaveBeenCalledTimes(3);
    vi.restoreAllMocks();
  });

  it("persists chat threads, passes history and memory, and supports switching previous chats", async () => {
    const user = userEvent.setup();
    const spy = vi
      .spyOn(apiClient, "ask")
      .mockResolvedValueOnce({
        conversation_id: "conv-mem-1",
        answer: "Saved your Tennant Creek focus.",
        tool_calls: [],
        groundedness: {
          checked: true,
          passed: true,
          n_numbers: 0,
          ungrounded_numbers: [],
          notes: "No figures.",
        },
        model: "mock-llm",
        timings: { llm_ms: 8.0, tools_ms: 0.0, total_ms: 8.0 },
      })
      .mockResolvedValueOnce({
        conversation_id: "conv-mem-1",
        answer: "Follow-up response referencing your history.",
        tool_calls: [],
        groundedness: {
          checked: true,
          passed: true,
          n_numbers: 0,
          ungrounded_numbers: [],
          notes: "No figures.",
        },
        model: "mock-llm",
        timings: { llm_ms: 9.0, tools_ms: 0.0, total_ms: 9.0 },
      })
      .mockResolvedValueOnce({
        conversation_id: "conv-mem-2",
        answer: "Started a fresh chat while recalling your previous chat.",
        tool_calls: [],
        groundedness: {
          checked: true,
          passed: true,
          n_numbers: 0,
          ungrounded_numbers: [],
          notes: "No figures.",
        },
        model: "mock-llm",
        timings: { llm_ms: 9.0, tools_ms: 0.0, total_ms: 9.0 },
      });

    render(<AnalystPanel />);
    const input = screen.getByLabelText(/Ask an exploration question/i);

    await user.type(input, "Remember that I focus on Tennant Creek.");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));
    await waitFor(() => {
      expect(screen.getByText(/Memory updated: I focus on Tennant Creek/i)).toBeInTheDocument();
    });

    await user.type(input, "Continue exploring there");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));
    await waitFor(() => {
      expect(screen.getByText(/Follow-up response referencing your history/i)).toBeInTheDocument();
    });

    // Second call should include prior turn in history and memory note in context
    const secondPayload = spy.mock.calls[1][0];
    expect(secondPayload.history).toEqual([
      { role: "user", content: "Remember that I focus on Tennant Creek." },
      { role: "assistant", content: "Saved your Tennant Creek focus." },
    ]);
    expect(secondPayload.context?.memory_notes).toContain("I focus on Tennant Creek");

    // Start new chat and verify previous chat stays in History & is passed as previous_chats
    await user.click(screen.getByRole("button", { name: /New chat/i }));
    await user.type(input, "What did I explore in my previous chat?");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));
    await waitFor(() => {
      expect(screen.getByText(/Started a fresh chat while recalling your previous chat/i)).toBeInTheDocument();
    });

    const thirdPayload = spy.mock.calls[2][0];
    expect(thirdPayload.context?.previous_chats?.[0]).toMatch(/Tennant Creek/i);

    // Open History drawer and switch back to the first chat
    await user.click(screen.getByRole("button", { name: /History \(2\)/i }));
    const firstHistoryItem = screen.getByRole("button", {
      name: /^Remember that I focus on Tennant Creek\..*turns/i,
    });
    await user.click(firstHistoryItem);
    expect(screen.getByText(/Follow-up response referencing your history/i)).toBeInTheDocument();

    vi.restoreAllMocks();
  });

  it("clears input immediately on submit and renders markdown tables and italics", async () => {
    const user = userEvent.setup();
    let resolveAsk!: (val: Awaited<ReturnType<typeof apiClient.ask>>) => void;
    const pending = new Promise<Awaited<ReturnType<typeof apiClient.ask>>>((res) => {
      resolveAsk = res;
    });
    vi.spyOn(apiClient, "ask").mockReturnValueOnce(pending);

    render(<AnalystPanel />);
    const input = screen.getByLabelText(/Ask an exploration question/i) as HTMLInputElement;
    await user.type(input, "Compare models");
    await user.click(screen.getByRole("button", { name: /Ask Analyst/i }));

    // Input should clear immediately while request is still in-flight
    expect(input.value).toBe("");
    expect(screen.getByText("Compare models")).toBeInTheDocument();

    resolveAsk({
      conversation_id: "conv-fmt-1",
      answer: [
        "#### Model Summary",
        "*Relative ranking only*",
        "",
        "| Model | AUC |",
        "| --- | --- |",
        "| baseline | 0.898 |",
      ].join("\n"),
      tool_calls: [],
      groundedness: {
        checked: true,
        passed: true,
        n_numbers: 1,
        ungrounded_numbers: [],
        notes: "Verified.",
      },
      model: "mock-llm",
      timings: { llm_ms: 5.0, tools_ms: 0.0, total_ms: 5.0 },
    });

    await waitFor(() => {
      expect(screen.getByText("Model Summary")).toBeInTheDocument();
      expect(screen.getByText("Relative ranking only")).toBeInTheDocument();
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("0.898")).toBeInTheDocument();
    });
    vi.restoreAllMocks();
  });

  it("keeps the permanent not-a-probability banner visible in App", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("offline"));
    const { App } = await import("../src/App");
    render(<App />);
    await waitFor(() => {
      expect(
        screen.getByText("Scores are a relative ranking, not a probability of finding a deposit.")
      ).toBeInTheDocument();
    });
    vi.restoreAllMocks();
  });
});
