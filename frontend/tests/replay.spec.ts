import { test, expect } from "@playwright/test";

test("real backend acknowledgements, steps, isolation and reset", async ({
  page,
}) => {
  const providerCalls: string[] = [];
  page.on("request", (r) => {
    if (/\/memory\/|\/analyze/.test(r.url())) providerCalls.push(r.url());
  });
  await page.goto("/replay");
  await expect(
    page.getByRole("button", { name: "Start", exact: true }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Create session" }).click();
  await expect(page.getByText(/Backend state: ready/)).toBeVisible();
  for (const incident of ["INC-101", "INC-102", "INC-103"]) {
    await page.getByRole("button", { name: "Step", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: new RegExp(incident) }),
    ).toBeVisible();
  }
  await expect(page.getByText(/Backend state: completed/)).toBeVisible();
  await expect(page.getByText(/Historical remediation:/).first()).toContainText(
    "blocked",
  );
  await expect(
    page.getByText(/SIMULATED recommendation:/).first(),
  ).toContainText("unconfirmed");
  await expect(
    page.getByRole("button", { name: "Step", exact: true }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Reset demo" }).click();
  await expect(page.getByText(/Backend state: ready/)).toContainText(
    "generation 2",
  );
  await expect(page.getByText("No events acknowledged yet.")).toBeVisible();
  await page.reload();
  await expect(page.getByText(/Backend state: ready/)).toContainText(
    "generation 2",
  );
  expect(providerCalls).toEqual([]);
});

test("start and pause use backend clock; resume completes autonomously", async ({
  page,
}) => {
  await page.goto("/replay");
  await page.getByRole("button", { name: "Create session" }).click();
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await expect(page.getByText(/Backend state: running/)).toBeVisible();
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(page.getByText(/Backend state: paused/)).toBeVisible();
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await expect(page.getByText(/Backend state: completed/)).toBeVisible({
    timeout: 12000,
  });
});

test("loading and capability failures disable controls; refresh recovers", async ({
  page,
}) => {
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/replay/capabilities", async (route) => {
    await held;
    await route.fulfill({ status: 503 });
  });
  await page.goto("/replay");
  await expect(
    page.getByText("Waiting for backend acknowledgement…"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Start", exact: true }),
  ).toBeDisabled();
  release();
  await expect(page.getByRole("alert")).toContainText("503");
  await page.unroute("**/replay/capabilities");
  await page.getByRole("button", { name: "Refresh state" }).click();
  await expect(
    page.getByRole("button", { name: "Create session" }),
  ).toBeEnabled();
});

test("stale commands show no success and require authoritative refresh", async ({
  page,
}) => {
  await page.goto("/replay");
  await page.getByRole("button", { name: "Create session" }).click();
  await expect(page.getByText(/Backend state: ready/)).toBeVisible();
  await page.route("**/control", (r) => r.fulfill({ status: 409 }));
  await page.getByRole("button", { name: "Step", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Refresh state");
  await expect(
    page.getByRole("button", { name: "Step", exact: true }),
  ).toBeDisabled();
  await expect(page.getByText("No events acknowledged yet.")).toBeVisible();
  await page.unroute("**/control");
  await page.getByRole("button", { name: "Refresh state" }).click();
  await expect(
    page.getByRole("button", { name: "Step", exact: true }),
  ).toBeEnabled();
});

test("malformed backend acknowledgements never advance UI", async ({
  page,
}) => {
  await page.goto("/replay");
  await page.getByRole("button", { name: "Create session" }).click();
  await expect(page.getByText(/Backend state: ready/)).toBeVisible();
  await page.route("**/control", (r) =>
    r.fulfill({ json: { status: "completed" } }),
  );
  await page.getByRole("button", { name: "Step", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Inconsistent replay response",
  );
  await expect(page.getByText("No events acknowledged yet.")).toBeVisible();
});

test("lost acknowledgement recovers actual committed backend state", async ({
  page,
}) => {
  await page.goto("/replay");
  await page.getByRole("button", { name: "Create session" }).click();
  await expect(page.getByText(/Backend state: ready/)).toBeVisible();
  await page.route("**/control", async (route) => {
    await route.fetch();
    await route.fulfill({ json: { invalid: "lost acknowledgement" } });
  });
  await page.getByRole("button", { name: "Step", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Inconsistent replay response",
  );
  await page.unroute("**/control");
  await page.getByRole("button", { name: "Refresh state" }).click();
  await expect(page.getByText(/Backend state: paused/)).toContainText(
    "revision 2",
  );
  await expect(page.getByRole("heading", { name: /INC-101/ })).toBeVisible();
});

test("backend replay has accessible controls and mobile reflow", async ({
  page,
}) => {
  const { default: AxeBuilder } = await import("@axe-core/playwright");
  await page.goto("/replay");
  await page.getByRole("button", { name: "Create session" }).click();
  for (let i = 0; i < 3; i++) {
    await page.getByRole("button", { name: "Step", exact: true }).click();
    await expect(page.getByText(/Backend state:/)).toContainText(
      `${i + 1}/3 events`,
    );
  }
  expect(
    (
      await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
        .analyze()
    ).violations,
  ).toEqual([]);
  for (const width of [1366, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  }
});
