import { test, expect } from "@playwright/test";
for (const width of [360, 960])
  test("Focus Guard " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 780 });
    await page.goto("/");
    await expect(page.getByText("25:00")).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Ajustes");
    await click("True Black");
    await click("Bloqueos");
    await click("Añadir sitio");
    await page
      .getByLabel("Buscar o escribir dominio")
      .fill("https://www.example.com/a");
    await click("Añadir dominio");
    await click("Inicio");
    await click("Iniciar sesión");
    await click("Finalizar sesión");
    await click("Estricto");
    page.once("dialog", (dialog) => dialog.accept());
    await click("Iniciar sesión");
    await page.reload();
    await expect(page.getByText("Sesión estricta")).toBeVisible();
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      "rgb(0, 0, 0)",
    );
    await click("Bloqueos");
    await expect(page.getByLabel("Quitar example.com")).toHaveCount(0);
  });
for (const width of [360, 960])
  test("Horario nocturno " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 780 });
    await page.goto("/");
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Horarios");
    await page.getByLabel("Activar horario").check();
    await click("Domingo");
    await page.getByLabel("Desde").fill("23:00");
    await page.getByLabel("Hasta").fill("23:00");
    await expect(page.getByText("Guardar horario")).toBeDisabled();
    await page.getByLabel("Hasta").fill("06:00");
    await expect(page.getByText("Termina al día siguiente.")).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
    await click("Guardar horario");
    await page.reload();
    await click("Horarios");
    await expect(page.getByLabel("Activar horario")).toBeChecked();
    await expect(page.getByLabel("Desde")).toHaveValue("23:00");
    await expect(page.getByRole("button", { name: "Domingo" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
test("Acentos y controles contextuales", async ({ page }) => {
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Horarios");
  await expect(page.getByLabel("Desde")).toBeHidden();
  await click("Ajustes");
  await click("Azul");
  await click("True Black");
  await page.reload();
  await click("Ajustes");
  await expect(page.getByRole("button", { name: "Azul" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await click("Inicio");
  for (const [width, height] of [
    [320, 640],
    [844, 390],
    [1280, 800],
    [2560, 1440],
    [1920, 1080],
  ]) {
    await page.setViewportSize({ width, height });
    await expect(page.getByText("Iniciar sesión")).toBeInViewport();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
  }
});
for (const width of [360, 960])
  test("Catálogo y bloqueo indefinido " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 780 });
    await page.goto("/");
    const click = (name: string) =>
      page.getByRole("button", { name, exact: true }).click();
    await click("Bloqueos");
    await click("Siempre");
    await click("Añadir sitio");
    await page.getByLabel("Buscar o escribir dominio").fill("youtu");
    await click("youtube.com");
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(page.getByLabel("Quitar youtube.com")).toBeVisible();
    await click("Por sesión");
    await expect(page.getByLabel("Quitar youtube.com")).toHaveCount(0);
    await click("Inicio");
    await click("Iniciar sesión");
    await click("Finalizar sesión");
    await page.reload();
    await click("Bloqueos");
    await click("Siempre");
    await click("Quitar youtube.com");
    await expect(
      page.getByText("Aún no hay sitios en esta lista."),
    ).toBeVisible();
    await click("Añadir sitio");
    await page
      .getByLabel("Buscar o escribir dominio")
      .fill("https://www.example.org/test");
    await click("Añadir dominio");
    await expect(page.getByLabel("Quitar example.org")).toBeVisible();
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(width);
  });
test("Menú flotante horizontal centrado y sin solapamiento", async ({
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
    const start = (await page.getByText("Iniciar sesión").boundingBox())!;
    expect(start.y + start.height).toBeLessThan(box.y);
  }
});
test("En 1440p el reloj crece y los controles ocupan la segunda columna", async ({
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
  await page.getByText("Iniciar sesión").click();
  const active = (await page.locator(".dial").boundingBox())!;
  expect(Math.abs(active.x + active.width / 2 - 1280)).toBeLessThan(1);
});
test("Cabo y sus cuatro tonos conservan contraste, tema y selección", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await expect(page.locator(".beacon")).toBeVisible();
  await click("Ajustes");
  const lighthouse = page
    .getByRole("button", { name: "Cabo", exact: true })
    .locator("img");
  await lighthouse.evaluate((img: HTMLImageElement) => img.decode());
  await expect(lighthouse).toHaveJSProperty("naturalWidth", 512);
  for (const theme of ["Claro", "Oscuro", "True Black"]) {
    await click(theme);
    for (const name of ["Cabo", "Marino", "Marfil", "Teja", "Verde mar"]) {
      await click(name);
      if (theme === "True Black")
        await expect(page.locator("body")).toHaveCSS(
          "background-color",
          "rgb(0, 0, 0)",
        );
      expect(await page.evaluate(() => document.body.scrollWidth)).toBe(320);
      await click("Inicio");
      const ratio = await page
        .getByRole("button", { name: "Iniciar sesión" })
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
      await click("Ajustes");
    }
  }
  await page.reload();
  await click("Ajustes");
  await expect(page.getByRole("button", { name: "Verde mar" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});
