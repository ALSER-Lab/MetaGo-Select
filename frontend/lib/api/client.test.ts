import { describe, expect, it } from "vitest"

import { parseApiResponse } from "./client"

describe("parseApiResponse", () => {
  it("returns data from a successful API envelope", async () => {
    const response = new Response(
      JSON.stringify({ success: true, data: { id: 42 }, error: null }),
      { status: 200 }
    )

    await expect(parseApiResponse<{ id: number }>(response)).resolves.toEqual({
      id: 42
    })
  })

  it("preserves the backend error message and code", async () => {
    const response = new Response(
      JSON.stringify({
        success: false,
        data: null,
        error: { code: "NOT_CONFIGURED", message: "Add an API key" }
      }),
      { status: 503 }
    )

    await expect(parseApiResponse(response)).rejects.toEqual(
      expect.objectContaining({
        message: "Add an API key",
        status: 503,
        code: "NOT_CONFIGURED"
      })
    )
  })

  it("provides a useful fallback for non-JSON failures", async () => {
    const response = new Response("Service unavailable", { status: 502 })

    await expect(parseApiResponse(response)).rejects.toThrow(
      "Request failed (502)"
    )
  })
})
