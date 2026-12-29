// FASHIONVERSE AI — Playwright E2E Smoke Test Suite
// Install Playwright when ready to execute:
//   npm install -D @playwright/test && npx playwright install chromium
// Run with both backend (:8000) and frontend (:5173) started:
//   npx playwright test tests/e2e/smoke.spec.ts

import { test, expect } from "@playwright/test";

const BASE = process.env.E2E_BASE_URL || "http://127.0.0.1:5173";

test("home renders editorial catalog with honest sample badges", async ({ page }) => {
  await page.goto(BASE);
  await expect(page.getByText("FASHIONVERSE")).toBeVisible();
  await expect(page.getByText("Shop. Create. Visualize.")).toBeVisible();
  await expect(page.getByText("Sample Seed").first()).toBeVisible();
});

test("navigation switches to AI Stylist and returns outfits", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: "AI Stylist" }).click();
  await page.getByRole("button", { name: /Get Styled/i }).click();
  await expect(page.getByText("Stylist Notes")).toBeVisible({ timeout: 10000 });
});

test("Create an Outfit generates concept and iterates slot", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: "Create an Outfit" }).click();
  await page.getByRole("button", { name: /Generate Original Concept/i }).click();
  await expect(page.getByText(/AI-Generated Concept/i)).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: /Make it darker/i }).click();
});

test("Paste URL shows CanonicalProduct JSON Schema", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: "Paste URL" }).click();
  await page.getByRole("button", { name: /View JSON Schema/i }).click();
  await expect(page.getByText("CanonicalProduct")).toBeVisible({ timeout: 10000 });
});

test("Sustainability Audit opens grounded citations modal", async ({ page }) => {
  await page.goto(BASE);
  await page.getByRole("button", { name: "Audit" }).first().click();
  await expect(page.getByText("RAG Source Citations")).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("Unknown / Undisclosed Data")).toBeVisible();
});
