import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOTS_ENABLED = process.env.SCREENSHOTS === "1";
const SCREENSHOT_DIR = path.resolve(process.cwd(), "../../docs/screenshots");

async function maybeScreenshot(page: Page, filename: string) {
  if (!SCREENSHOTS_ENABLED) return;
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, filename), fullPage: false });
}

test.describe("GeoMine E2E", () => {
  test("a. load page: overlay visible, 28 deposit markers, footer attribution, and not-a-probability banner", async ({
    page,
  }) => {
    await page.goto("/");

    const overlay = page.locator("img.leaflet-image-layer");
    await expect(overlay).toBeVisible();
    await expect
      .poll(async () => overlay.evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth > 0))
      .toBe(true);

    await expect(page.locator('path.leaflet-interactive[fill-opacity="0.95"]')).toHaveCount(28);
    await expect(page.locator(".app-footer")).toContainText("baseline:");
    await expect(page.locator(".leaflet-control-attribution")).toBeVisible();
    await expect(page.locator(".permanent-banner")).toContainText(
      "Scores are a relative ranking, not a probability of finding a deposit."
    );
    await expect(
      page.getByText("Some inputs are coarse regional models, so large squares are expected.")
    ).toBeVisible();

    // Verify initial view fits the study-area overlay within the map viewport
    const fitsViewport = await page.evaluate(() => {
      const mapEl = document.querySelector(".map-container");
      const imgEl = document.querySelector("img.leaflet-image-layer");
      if (!mapEl || !imgEl) return false;
      const mr = mapEl.getBoundingClientRect();
      const ir = imgEl.getBoundingClientRect();
      return (
        ir.width > 50 &&
        ir.height > 50 &&
        ir.left >= mr.left - 30 &&
        ir.right <= mr.right + 30 &&
        ir.top >= mr.top - 30 &&
        ir.bottom <= mr.bottom + 30
      );
    });
    expect(fitsViewport).toBe(true);

    await maybeScreenshot(page, "desktop_map.png");
  });

  test("b. alignment: Ernest Henry & Warrego marker clicks and 28-deposit overlay pixel check", async ({
    page,
    baseURL,
  }) => {
    await page.goto("/");
    const depositMarkers = page.locator('path.leaflet-interactive[fill-opacity="0.95"]:not([fill="#f59e0b"])');
    await expect(depositMarkers).toHaveCount(28);

    const depositsRes = await page.request.get(`${baseURL}/deposits`);
    expect(depositsRes.ok()).toBeTruthy();
    const depositsGeo = (await depositsRes.json()) as {
      features: Array<{
        geometry: { type: string; coordinates: [number, number] };
        properties: { name: string };
      }>;
    };

    const layersRes = await page.request.get(`${baseURL}/layers`);
    expect(layersRes.ok()).toBeTruthy();
    const layersJson = (await layersRes.json()) as {
      layers: Array<{ name: string; bounds: [[number, number], [number, number]] }>;
    };
    const baselineLayer = layersJson.layers.find((l) => l.name === "baseline");
    expect(baselineLayer).toBeDefined();

    // Click Ernest Henry and Warrego markers on the map and compare ExplainPanel percentile with GET /cell
    for (const targetName of ["Ernest Henry", "Warrego"]) {
      const feat = depositsGeo.features.find((f) =>
        f.properties.name.toLowerCase().includes(targetName.toLowerCase())
      );
      expect(feat, `Missing deposit ${targetName}`).toBeDefined();
      const [lon, lat] = feat!.geometry.coordinates;

      const cellRes = await page.request.get(`${baseURL}/cell?lat=${lat}&lon=${lon}`);
      expect(cellRes.ok()).toBeTruthy();
      const cellData = (await cellRes.json()) as { percentile: number };

      const idx = depositsGeo.features.indexOf(feat!);
      const marker = depositMarkers.nth(idx);
      await marker.click({ force: true });

      const pctBadge = page.locator(".pct-badge");
      await expect(pctBadge).toBeVisible();
      const pctText = await pctBadge.innerText();
      expect(pctText).toMatch(/^Percentile \d+\.\d$/);
      const shownPct = parseFloat(pctText.replace(/^[^\d.]+/, ""));
      expect(Math.abs(shownPct - cellData.percentile)).toBeLessThanOrEqual(1.0);
    }

    // Check all 28 deposits + low-percentile cells against baseline.png via Web Mercator projection
    const probeCells: Array<{ name: string; lat: number; lon: number; percentile: number }> = [];
    for (const feat of depositsGeo.features) {
      const [lon, lat] = feat.geometry.coordinates;
      const res = await page.request.get(`${baseURL}/cell?lat=${lat}&lon=${lon}`);
      expect(res.ok()).toBeTruthy();
      const body = (await res.json()) as { percentile: number };
      probeCells.push({ name: feat.properties.name, lat, lon, percentile: body.percentile });
    }
    // Also probe grid points across the study area to verify low-percentile cells (<= 25) are coloured
    for (const [lat, lon] of [
      [-15.2, 134.0],
      [-15.5, 137.0],
      [-16.0, 139.0],
      [-17.0, 136.5],
      [-18.0, 136.0],
      [-21.2, 138.0],
    ]) {
      const res = await page.request.get(`${baseURL}/cell?lat=${lat}&lon=${lon}`);
      if (res.ok()) {
        const body = (await res.json()) as { percentile: number };
        probeCells.push({ name: `low-probe(${lat},${lon})`, lat, lon, percentile: body.percentile });
      }
    }

    const mismatches = await page.evaluate(
      async ({
        bounds,
        deposits,
      }: {
        bounds: [[number, number], [number, number]];
        deposits: Array<{ name: string; lat: number; lon: number; percentile: number }>;
      }) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.src = "/layers/baseline.png";
        await new Promise<void>((resolve, reject) => {
          img.onload = () => resolve();
          img.onerror = () => reject(new Error("Failed to load /layers/baseline.png"));
        });

        const canvas = document.createElement("canvas");
        canvas.width = img.naturalWidth;
        canvas.height = img.naturalHeight;
        const ctx = canvas.getContext("2d")!;
        ctx.drawImage(img, 0, 0);

        const mercY = (latDeg: number) => {
          const rad = (latDeg * Math.PI) / 180;
          return Math.log(Math.tan(Math.PI / 4 + rad / 2));
        };

        const [[south, west], [north, east]] = bounds;
        const yMin = mercY(south);
        const yMax = mercY(north);

        const bad: string[] = [];
        for (const d of deposits) {
          const xFrac = (d.lon - west) / (east - west);
          const yFrac = (yMax - mercY(d.lat)) / (yMax - yMin);
          const px = Math.min(canvas.width - 1, Math.max(0, Math.round(xFrac * (canvas.width - 1))));
          const py = Math.min(canvas.height - 1, Math.max(0, Math.round(yFrac * (canvas.height - 1))));
          const [r, g, b, a] = ctx.getImageData(px, py, 1, 1).data;
          if (a === 0) {
            bad.push(`${d.name}: transparent pixel`);
            continue;
          }
          // Viridis sequential ramp: low (<= 25) is dark violet/blue (b > r); high (>= 75) is green-yellow (g >= 110)
          if (d.percentile <= 25 && b <= r) {
            bad.push(`${d.name}: low pct=${d.percentile} expected b>r, got rgb=(${r},${g},${b})`);
          }
          if (d.percentile >= 75 && g < 110) {
            bad.push(`${d.name}: high pct=${d.percentile} expected g>=110, got rgb=(${r},${g},${b})`);
          }
        }
        return bad;
      },
      { bounds: baselineLayer!.bounds, deposits: probeCells }
    );

    console.log(`[E2E alignment] checked ${probeCells.length} cells (28 deposits + low probes), mismatches=${mismatches.length}`);
    expect(probeCells.length).toBeGreaterThanOrEqual(28);
    expect(mismatches.length, `Overlay mismatches: ${mismatches.join("; ")}`).toBeLessThanOrEqual(2);
  });

  test("c. inspect Cloncurry and Tennant Creek: score, 4 bars, 3 drivers, coverage chips, GA comparison", async ({
    page,
  }) => {
    await page.goto("/");

    for (const [idx, [lat, lon]] of (
      [
        ["-20.70", "140.50"],
        ["-19.65", "134.19"],
      ] as const
    ).entries()) {
      await page.fill("#coord-lat", lat);
      await page.fill("#coord-lon", lon);
      await page.click('button:has-text("Inspect Cell")');

      await expect(page.locator(".score-num")).toBeVisible();
      await expect(page.locator(".bar-row")).toHaveCount(4);
      await expect(page.locator(".explain-panel .callout")).toContainText(/Primary driver:/i);
      await expect(page.locator(".chip-row .chip").first()).toBeVisible();
      const details = page.locator(".explain-panel details.details-card");
      if (!(await details.evaluate((el) => (el as HTMLDetailsElement).open))) {
        await details.locator("summary").click();
      }
      await expect(page.getByText(/GA Map Comparison/i)).toBeVisible();
      if (idx === 0) {
        await maybeScreenshot(page, "explain_panel_cloncurry.png");
      }
    }

    await maybeScreenshot(page, "explain_panel.png");
  });

  test("d. keyboard only navigation with visible focus check", async ({ page }) => {
    await page.goto("/");

    const assertVisibleFocus = async () => {
      const hasFocusStyle = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        if (!el || el === document.body) return false;
        const st = getComputedStyle(el);
        return st.outlineStyle !== "none" || st.boxShadow !== "none";
      });
      expect(hasFocusStyle).toBe(true);
    };

    // Tab until we reach #coord-lat
    for (let i = 0; i < 30; i++) {
      await page.keyboard.press("Tab");
      const id = await page.evaluate(() => document.activeElement?.id ?? "");
      if (id === "coord-lat") break;
    }
    await expect(page.locator("#coord-lat")).toBeFocused();
    await assertVisibleFocus();
    await page.locator("#coord-lat").fill("140.5");

    await page.keyboard.press("Tab");
    await expect(page.locator("#coord-lon")).toBeFocused();
    await assertVisibleFocus();
    await page.locator("#coord-lon").fill("-20.7");

    await page.keyboard.press("Tab");
    await assertVisibleFocus();
    await page.keyboard.press("Enter");

    await expect(page.getByText(/Coordinates look swapped/i).first()).toBeVisible();

    // Enter valid coordinates via keyboard
    await page.locator("#coord-lat").focus();
    await page.locator("#coord-lat").fill("-20.70");
    await page.keyboard.press("Tab");
    await page.locator("#coord-lon").fill("140.50");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");

    await expect(page.locator(".score-num")).toBeVisible();

    // Activate Targets tab and press Enter on first target
    const targetsTab = page.getByRole("tab", { name: "Targets" });
    await targetsTab.focus();
    await assertVisibleFocus();
    await page.keyboard.press("Enter");

    const firstTarget = page.locator(".target-btn").first();
    await expect(firstTarget).toBeVisible();
    await firstTarget.focus();
    await assertVisibleFocus();
    await page.keyboard.press("Enter");

    await expect(page.locator(".map-coord-pill")).not.toContainText("Click map");
  });

  test("e. targets panel: n=5, min_km_from_known=10 shows 5 items with district and reason", async ({
    page,
  }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Targets" }).click();

    await page.fill("#targets-n", "5");
    await page.fill("#targets-min-km", "10");
    await page.click('button:has-text("Update Targets")');

    const items = page.locator(".target-btn");
    await expect(items).toHaveCount(5);
    await expect(items.first()).toContainText("#1");

    await maybeScreenshot(page, "targets_panel.png");
  });

  test("f. validation drawer: headline + pooled/buffered/LODO tables + banner", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Validation & Limitations/i }).click();

    const modal = page.getByRole("dialog");
    await expect(modal).toBeVisible();
    await expect(modal).toContainText(/Pooled Spatial Block CV/i);
    await expect(modal).toContainText(/Buffered/i);
    await expect(modal).toContainText(/Leave-One-District-Out/i);
    await expect(modal.locator("table").first()).toBeVisible();

    await maybeScreenshot(page, "validation_drawer.png");
  });

  test("g. phone viewport 390x844: bottom-sheet tabs visible and working", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");

    const mobileNav = page.getByRole("navigation", { name: "Mobile navigation" });
    await expect(mobileNav).toBeVisible();

    await mobileNav.getByRole("button", { name: "Targets" }).click();
    await expect(page.locator(".target-btn").first()).toBeVisible();

    await mobileNav.getByRole("button", { name: "Explain" }).click();
    await expect(page.getByRole("heading", { name: "Cell Explanation" })).toBeVisible();

    await mobileNav.getByRole("button", { name: "Map" }).click();
    await expect(page.locator("img.leaflet-image-layer")).toBeVisible();

    await maybeScreenshot(page, "mobile.png");
  });

  test("h. API-down: /health and /explain fail shows banner and Retry without crashing", async ({
    page,
  }) => {
    await page.route("**/health", (route) => route.abort("failed"));
    await page.route("**/explain*", (route) => route.abort("failed"));

    await page.goto("/");
    const banner = page.locator(".api-down-banner");
    await expect(banner).toBeVisible();
    await expect(banner.getByRole("button", { name: "Retry" })).toBeVisible();

    await page.click('button:has-text("Inspect Cell")');
    await expect(page.getByRole("alert").first()).toBeVisible();

    await maybeScreenshot(page, "api_down.png");
  });

  test("i. analyst panel: /ask 503, 429, verified success, and unverified warning", async ({
    page,
  }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Ask" }).click();

    // 1. 503 unavailable state
    await page.route("**/ask", (route) =>
      route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({
          error: { code: "analyst_unavailable", message: "Not configured", hint: "No LLM" },
        }),
      })
    );
    await page.fill("#analyst-question", "Why does Tennant Creek rank high?");
    await page.click('button:has-text("Ask Analyst")');
    await expect(
      page.getByText("The AI analyst is not available right now. The map and explanations still work.")
    ).toBeVisible();
    await expect(page.locator("img.leaflet-image-layer")).toBeVisible();
    await maybeScreenshot(page, "analyst_unavailable.png");

    // 2. 429 rate-limit state
    await page.unroute("**/ask");
    await page.route("**/ask", (route) =>
      route.fulfill({
        status: 429,
        contentType: "application/json",
        body: JSON.stringify({
          error: { code: "rate_limited", message: "Too many AI analyst requests from this IP." },
        }),
      })
    );
    await page.click('button:has-text("Retry")');
    await expect(page.getByText(/Too many AI analyst requests/i)).toBeVisible();

    // 3. Verified success + collapsible tool calls
    await page.unroute("**/ask");
    await page.route("**/ask", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          conversation_id: "e2e-conv-1",
          answer: "Near Cloncurry (-20.70, 140.50), the baseline score is 15.3 (76.1st percentile).",
          tool_calls: [
            {
              name: "explain_location",
              arguments: { lat: -20.7, lon: 140.5, model: "baseline" },
              endpoint: "GET /explain",
              status: 200,
              duration_ms: 14.2,
            },
          ],
          groundedness: {
            checked: true,
            passed: true,
            n_numbers: 4,
            ungrounded_numbers: [],
            notes: "All figures verified against tool outputs.",
          },
          model: "mock-llm",
          timings: { llm_ms: 21.0, tools_ms: 14.2, total_ms: 35.2 },
        }),
      })
    );
    await page.click('button:has-text("Retry")');
    await expect(page.getByText("All 4 figures verified against tool results")).toBeVisible();
    await page.locator("details.chat-tool-card summary").click();
    await expect(page.locator("details.chat-tool-card")).toContainText("explain_location");
    await maybeScreenshot(page, "analyst_verified.png");

    // 4. Unverified figures warning
    await page.unroute("**/ask");
    await page.route("**/ask", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          conversation_id: "e2e-conv-1",
          answer: "I could not verify every figure in my draft, so here are the verified values:",
          tool_calls: [],
          groundedness: {
            checked: true,
            passed: false,
            n_numbers: 1,
            ungrounded_numbers: ["99.9"],
            notes: "Repair failed; fallback used.",
          },
          model: "mock-llm",
          timings: { llm_ms: 12.0, tools_ms: 0.0, total_ms: 12.0 },
        }),
      })
    );
    await page.fill("#analyst-question", "Give me an unverified figure");
    await page.click('button:has-text("Ask Analyst")');
    await expect(page.getByText(/Unverified figures: 99.9/i)).toBeVisible();
    await maybeScreenshot(page, "analyst_unverified.png");
  });
});
