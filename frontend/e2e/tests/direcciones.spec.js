// La dirección se elige de opciones oficiales y el código postal se controla.
const { test, expect } = require("@playwright/test");

test.use({ storageState: ".auth-comerciante.json" });

test.beforeEach(async ({ page }) => {
  // Las calles salen de un servicio de afuera: acá se simula.
  await page.route("**/geo/streets/**", (route) => route.fulfill({ json: { streets: ["Av Raul Scalabrini Ortiz"] } }));
  await page.goto("/direcciones.html?nueva");
  await page.fill("#addrRecipient", "Ana Prueba");
});

test("elegir el barrio completa la comuna y sugiere calles", async ({ page }) => {
  await page.selectOption("#addrState", "Ciudad Autónoma de Buenos Aires");
  await page.fill("#addrCity", "PALERMO");
  await page.locator("#addrCity").blur();
  await expect(page.locator("#addrDepartment")).toHaveValue("Comuna 14");
  await expect(page.locator("#addrCity")).toHaveValue("Palermo");
  await page.fill("#addrStreet", "scala");
  await expect(page.locator("#addrStreetList option")).toHaveCount(1);
});

test("la localidad completa su código postal y uno imposible no se guarda", async ({ page }) => {
  await page.selectOption("#addrState", "Buenos Aires");
  await page.fill("#addrCity", "mar del plata");
  await page.locator("#addrCity").blur();
  await expect(page.locator("#addrPostalCode")).toHaveValue("7600");
  await page.fill("#addrStreet", "Bolívar");
  await page.fill("#addrPostalCode", "3");
  await page.locator("#addrPostalCode").blur();
  await expect(page.locator("#addrPostalCodeHint")).toContainText("4 números");
  await page.click("#saveAddressBtn");
  await expect(page.locator("#addressMsg")).toContainText("4 números");
});

test("un código de otra provincia pregunta antes de guardar", async ({ page }) => {
  await page.selectOption("#addrState", "Mendoza");
  await page.fill("#addrCity", "Mendoza");
  await page.fill("#addrStreet", "San Martín");
  await page.fill("#addrPostalCode", "1425");
  await page.click("#saveAddressBtn");
  const dialog = page.locator("dialog[open]");
  await expect(dialog).toContainText("Ciudad Autónoma de Buenos Aires");
  await dialog.getByRole("button", { name: "Corregir" }).click();
  await page.fill("#addrPostalCode", "5500");
  await page.click("#saveAddressBtn");
  await expect(page.locator("#pageMessage")).toContainText("Dirección guardada");
});

test("otro país se escribe a mano", async ({ page }) => {
  await page.selectOption("#addrCountry", "Uruguay");
  await expect(page.locator("#addrState")).toBeHidden();
  await expect(page.locator("#addrDepartment")).toBeHidden();
  await page.fill("#addrStateText", "Maldonado");
  await page.fill("#addrCity", "Punta del Este");
  await page.fill("#addrStreet", "Gorlero");
  await page.fill("#addrPostalCode", "20100");
  await page.click("#saveAddressBtn");
  await expect(page.locator("#pageMessage")).toContainText("Dirección guardada");
});

test("corregir la dirección de un pedido que no salió", async ({ page }) => {
  await page.goto("/pedidos.html");
  const item = page.locator(".order-item", { has: page.locator("[data-fix-address]") }).first();
  await item.locator(".order-more summary").click();
  await item.locator(".order-more-menu [data-fix-address]").click();
  await expect(page.locator("#orderAddressDialog")).toBeVisible();
  await page.fill("#fixAddrStreet", "Calle Corregida");
  await page.click("#saveOrderAddressBtn");
  await expect(page.locator("#pageMessage")).toContainText("corregida");
  await expect(page.locator("#orderList")).toContainText("Calle Corregida");
});
