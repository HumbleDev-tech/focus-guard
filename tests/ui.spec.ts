import { test, expect } from "@playwright/test";
for (const width of [360, 960])
  test("Cabo " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 780 });
    await page.goto("/");
    await expect(page.getByText("25:00")).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Settings");
    await click("True Black");
    await click("Blocks");
    await click("Add site");
    await page
      .getByLabel("Search or enter domain")
      .fill("https://www.example.com/a");
    await click("Add domain");
    await click("Home");
    await click("Start session");
    await click("End session");
    await click("Strict");
    page.once("dialog", (dialog) => dialog.accept());
    await click("Start session");
    await page.reload();
    await expect(page.getByText("Strict session")).toBeVisible();
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      "rgb(0, 0, 0)",
    );
    await click("Blocks");
    await expect(page.getByLabel("Remove example.com")).toHaveCount(0);
  });
for (const width of [360, 960])
  test("Overnight schedule " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 780 });
    await page.goto("/");
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Schedule");
    await page.getByLabel("Enable schedule").check();
    await click("Sunday");
    await page.getByLabel("From").fill("23:00");
    await page.getByLabel("Until").fill("23:00");
    await expect(page.getByText("Save schedule")).toBeDisabled();
    await page.getByLabel("Until").fill("06:00");
    await expect(page.getByText("Ends the next day.")).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
    await click("Save schedule");
    await page.reload();
    await click("Schedule");
    await expect(page.getByLabel("Enable schedule")).toBeChecked();
    await expect(page.getByLabel("From")).toHaveValue("23:00");
    await expect(page.getByRole("button", { name: "Sunday" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
test("Accents and contextual controls", async ({ page }) => {
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Schedule");
  await expect(page.getByLabel("From")).toBeHidden();
  await click("Settings");
  await click("Blue");
  await click("True Black");
  await page.reload();
  await click("Settings");
  await expect(page.getByRole("button", { name: "Blue" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await click("Home");
  for (const [width, height] of [
    [320, 640],
    [844, 390],
    [1280, 800],
    [2560, 1440],
    [1920, 1080],
  ]) {
    await page.setViewportSize({ width, height });
    await expect(page.getByText("Start session")).toBeInViewport();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
  }
});
for (const width of [360, 960])
  test("Catalog and always-on blocking " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 780 });
    await page.goto("/");
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Blocks");
    await click("Always");
    await click("Add site");
    await page.getByLabel("Search or enter domain").fill("youtu");
    await click("youtube.com");
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(page.getByLabel("Remove youtube.com")).toBeVisible();
    await click("In session");
    await expect(page.getByLabel("Remove youtube.com")).toHaveCount(0);
    await click("Home");
    await click("Start session");
    await click("End session");
    await page.reload();
    await click("Blocks");
    await click("Always");
    await click("Pause 30 min youtube.com");
    await page.reload();
    await click("Blocks");
    await click("Always");
    await expect(page.getByText(/Paused ·/)).toBeVisible();
    await click("Resume youtube.com");
    await expect(page.getByLabel("Pause 30 min youtube.com")).toBeVisible();
    await click("Remove youtube.com");
    await expect(page.getByText("No sites on this list yet.")).toBeVisible();
    await click("Add site");
    await page
      .getByLabel("Search or enter domain")
      .fill("https://www.example.org/test");
    await click("Add domain");
    await expect(page.getByLabel("Remove example.org")).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
  });
test("Floating horizontal navigation is centered without overlap", async ({
  page,
}) => {
  await page.goto("/");
  for (const [width, height] of [
    [320, 640],
    [390, 844],
    [620, 720],
    [621, 650],
    [844, 390],
    [960, 760],
    [1440, 900],
  ]) {
    await page.setViewportSize({ width, height });
    const nav = page.locator("nav");
    const box = (await nav.boundingBox())!;
    expect(Math.abs(box.x + box.width / 2 - width / 2)).toBeLessThan(1);
    expect(box.y + box.height).toBeLessThan(height);
    expect(box.x).toBeGreaterThan(0);
    const buttons = await nav
      .locator("button")
      .evaluateAll((bs) => bs.map((b) => b.getBoundingClientRect().top));
    expect(new Set(buttons).size).toBe(1);
    const start = (await page.getByText("Start session").boundingBox())!;
    expect(start.y + start.height).toBeLessThan(box.y);
  }
});
test("At 1440p the dial scales up and controls occupy the second column", async ({
  page,
}) => {
  await page.goto("/");
  for (const [width, height] of [
    [1280, 720],
    [1920, 1080],
    [2560, 1440],
  ]) {
    await page.setViewportSize({ width, height });
    const dial = (await page.locator(".dial").boundingBox())!;
    const controls = (await page.locator(".controls").boundingBox())!;
    expect(dial.width).toBeGreaterThan(height * 0.5);
    expect(dial.x + dial.width).toBeLessThan(controls.x);
    expect(
      await page.evaluate(() => document.documentElement.scrollHeight),
    ).toBe(height);
  }
  await page.getByText("Start session").click();
  const active = (await page.locator(".dial").boundingBox())!;
  expect(Math.abs(active.x + active.width / 2 - 1280)).toBeLessThan(1);
});
test("Cabo and its four tones keep contrast, theme, and selection", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await expect(page.locator(".beacon")).toBeVisible();
  await click("Settings");
  const lighthouse = page
    .getByRole("button", { name: "Cabo", exact: true })
    .locator("img");
  await lighthouse.evaluate((img: HTMLImageElement) => img.decode());
  await expect(lighthouse).toHaveJSProperty("naturalWidth", 512);
  for (const theme of ["Light", "Dark", "True Black"]) {
    await click(theme);
    for (const name of ["Cabo", "Navy", "Ivory", "Terracotta", "Sea green"]) {
      await click(name);
      if (theme === "True Black")
        await expect(page.locator("body")).toHaveCSS(
          "background-color",
          "rgb(0, 0, 0)",
        );
      expect(await page.evaluate(() => document.body.scrollWidth)).toBe(320);
      await click("Home");
      const ratio = await page
        .getByRole("button", { name: "Start session" })
        .evaluate((el) => {
          const style = getComputedStyle(el);
          const lum = (color: string) => {
            const [r, g, b] = color
              .match(/\d+/g)!
              .map((n) => Number(n) / 255)
              .map((x) =>
                x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4,
              );
            return 0.2126 * r + 0.7152 * g + 0.0722 * b;
          };
          const a = lum(style.color),
            b = lum(style.backgroundColor);
          return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        });
      expect(ratio).toBeGreaterThanOrEqual(4.5);
      await click("Settings");
    }
  }
  await page.reload();
  await click("Settings");
  await expect(page.getByRole("button", { name: "Sea green" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});
test("Switching languages preserves the session and saved preferences", async ({
  page,
}) => {
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await click("Settings");
  await click("Blue");
  await click("Home");
  await click("Start session");
  await click("Settings");
  await click("Español");
  await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  await click("Finalizar sesión");
  await click("Ajustes");
  await expect(page.getByRole("button", { name: "Azul" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await click("English");
  await click("Blocks");
  await click("Add site");
  await page.getByLabel("Search or enter domain").fill("social media");
  await expect(
    page.getByRole("button", { name: "instagram.com" }),
  ).toBeVisible();
});
