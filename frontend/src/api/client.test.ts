import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "./client";

afterEach(() => vi.unstubAllGlobals());

const stub = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status })));

describe("api client errors", () => {
  it("surfaces the server's detail message", async () => {
    stub(422, { detail: "No drivable route between these places." });
    await expect(api.heatmap("x")).rejects.toThrow("No drivable route between these places.");
  });
  it("flattens field errors", async () => {
    stub(400, { destination: { lat: ["Out of range."] } });
    const err = (await api.heatmap("x").catch((e) => e)) as ApiError;
    expect(err.fields["destination.lat"]).toBe("Out of range.");
  });
});
