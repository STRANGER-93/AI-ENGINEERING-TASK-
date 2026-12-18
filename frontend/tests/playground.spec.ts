import { test, expect, type Page } from "@playwright/test";
import recordings from "../src/data/recordings.json" with { type: "json" };
const { tickets } = recordings;
const analyze = (page: Page) =>
  page.getByRole("button", { name: "Analyze ticket" }).click();
async function live(page: Page) {
  await page.goto("/");
  await page.getByText("Live API", { exact: true }).click();
}
test("recorded outputs and citations stay local", async ({ page }) => {
  let sent = 0;
  page.on("request", (r) => {
    if (r.method() === "POST") sent++;
  });
  await page.goto("/");
  await page.getByText("Policy grounding", { exact: false }).first().click();
  await expect(page.getByText("Validated citations · 1")).toBeVisible();
  await page.locator("select").selectOption("17");
  await analyze(page);
  await expect(page.getByText(/Human review required/)).toBeVisible();
  await page.getByRole("link", { name: "Evaluations" }).click();
  await expect(page.getByText("No live requests yet")).toBeVisible();
  expect(sent).toBe(0);
});
test("real API validation, human routing and rolling limit", async ({
  page,
  request,
}) => {
  const invalid = await request.post("http://127.0.0.1:18015/triage", {
    data: { body: " " },
  });
  expect(invalid.status()).toBe(422);
  expect((await invalid.json()).error.code).toBe("VALIDATION_ERROR");
  await live(page);
  await expect(page.getByText("API online")).toBeVisible();
  await page.locator("select").selectOption("19");
  await analyze(page);
  await expect(page.getByText(/human requested/)).toBeVisible();
  await expect(page.locator(".metrics b").nth(1)).toHaveText("0");
  await analyze(page);
  await expect(page.getByRole("alert")).toContainText("Retry in");
  await page.getByRole("link", { name: "Evaluations" }).click();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  await expect(page.locator("tbody")).toContainText("human requested");
  await expect(page.locator("tbody")).toContainText("HTTP 429");
  await page.reload();
  await expect(page.getByText("No live requests yet")).toBeVisible();
});
test("live form trims input, validates and handles a pending successful response safely", async ({
  page,
}) => {
  await live(page);
  await page.locator("select").selectOption("9");
  await expect(page.getByLabel(/Order ID/)).toHaveValue("A123");
  await page.getByLabel("Subject").fill("  ");
  await analyze(page);
  await expect(page.getByRole("alert")).toContainText("Enter a subject");
  await page.getByLabel("Subject").fill(" Tracking ");
  let finish!: () => void;
  const pending = new Promise<void>((resolve) => {
    finish = resolve;
  });
  await page.route("**/triage", async (route) => {
    const body = route.request().postDataJSON();
    expect(body.subject).toEqual("Tracking");
    expect(body.ticket_id).toBeTruthy();
    expect(body.order_id).toBe("A123");
    await pending;
    await route.fulfill({
      json: {
        ...tickets[9].output,
        ticket_id: body.ticket_id,
        reply: "<img src=x>",
        model_requests: 3,
        tool_rounds: 2,
      },
    });
  });
  await analyze(page);
  await expect(page.getByRole("button", { name: "Analyzing…" })).toBeDisabled();
  finish();
  await expect(page.locator(".reply")).toHaveText("<img src=x>");
  await expect(page.locator(".reply img")).toHaveCount(0);
});
for (const code of [422, 500, 502, 503, 504, 0]) {
  test("no fallback on failure " + code, async ({ page }) => {
    await live(page);
    await page.route("**/triage", (route) =>
      code
        ? route.fulfill({
            status: code,
            json: { status: "error", error: { message: "Failure " + code } },
          })
        : route.abort(),
    );
    await analyze(page);
    await expect(page.getByRole("alert")).toContainText(
      code ? "Failure " + code : "Cannot reach",
    );
    await expect(page.locator(".reply")).toHaveCount(0);
  });
}
test("client timeout", async ({ page }) => {
  await page.addInitScript(() => {
    const timeout = AbortSignal.timeout.bind(AbortSignal);
    AbortSignal.timeout = (ms) => timeout(ms === 90000 ? 5 : ms);
  });
  await live(page);
  await page.route("**/triage", async (route) => {
    await new Promise((r) => setTimeout(r, 200));
    await route.abort();
  });
  await analyze(page);
  await expect(page.getByRole("alert")).toContainText("timed out");
});
for (const width of [360, 768, 1024, 1440]) {
  test("layout and evaluation filtering " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 960 });
    await live(page);
    await page.route("**/triage", async (route) =>
      route.fulfill({
        json: {
          ...tickets[0].output,
          ticket_id: route.request().postDataJSON().ticket_id,
          model_requests: 2,
          tool_rounds: 1,
        },
      }),
    );
    await analyze(page);
    await expect(page.locator(".reply")).toBeVisible();
    for (const name of ["Playground", "Evaluations", "Architecture"]) {
      await page.getByRole("link", { name, exact: true }).click();
      await expect(page.locator("h1:visible")).toHaveCount(1);
      if (name === "Evaluations") {
        await expect(page.locator("tbody tr")).toHaveCount(1);
        await expect(page.locator("tbody")).toContainText("Completed");
        await expect(page.locator("tbody")).toContainText("7262.99 ms");
        await page.getByLabel("Filter results").selectOption("Failed");
        await expect(page.getByText("No matching requests.")).toBeVisible();
        await page.getByLabel("Filter results").selectOption("All");
      }
      await expect(page.locator("body")).not.toContainText(
        /week\s*4|Three recorded runs|159 tests passed/i,
      );
      await page.evaluate(() => document.fonts.ready);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      if (width === 1440 || width === 360)
        await page.screenshot({
          path: "test-results/" + name + width + ".png",
          fullPage: true,
        });
    }
  });
}

test("preserves live draft when switching modes", async ({ page }) => {
  await live(page);
  await page.getByLabel("Subject").fill("My custom draft");
  await page.getByRole("button", { name: "Recorded demo" }).click();
  await page.getByRole("button", { name: "Live API" }).click();
  await expect(page.getByLabel("Subject")).toHaveValue("My custom draft");
});
