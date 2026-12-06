import { expect, test } from "@playwright/test";

const expectedToken = "e2e-workspace-token-with-more-than-32-characters";

test.beforeEach(async ({ page }) => {
  await page.route("http://localhost:8000/api/v1/documents", async route => {
    const token = route.request().headers()["authorization"];
    if (token === `Bearer ${expectedToken}`) {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [], total: 0 }) });
    } else {
      await route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "A valid bearer token is required" }) });
    }
  });
});

test("workspace remains locked until a valid bearer token is supplied", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Workspace access" })).toBeVisible();
  await page.getByLabel("Workspace access token").fill(expectedToken);
  await page.getByRole("button", { name: "Unlock workspace" }).click();
  await expect(page.getByRole("button", { name: "Lock workspace" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Workspace access" })).toHaveCount(0);
});

test("workspace can be locked again and rejects an invalid token", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Workspace access token").fill("incorrect-token-with-more-than-32-characters");
  await page.getByRole("button", { name: "Unlock workspace" }).click();
  await expect(page.getByRole("heading", { name: "Workspace access" })).toBeVisible();
  await page.getByLabel("Workspace access token").fill(expectedToken);
  await page.getByRole("button", { name: "Unlock workspace" }).click();
  await expect(page.getByRole("button", { name: "Lock workspace" })).toBeVisible();
  await page.getByRole("button", { name: "Lock workspace" }).click();
  await expect(page.getByRole("heading", { name: "Workspace access" })).toBeVisible();
  await expect(page.getByLabel("Workspace access token")).toHaveValue("");
});
