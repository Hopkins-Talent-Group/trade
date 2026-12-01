import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  const directory = process.env.MARKET_DATA_DIR || path.resolve(process.cwd(), "../data/market");
  const headers = { "Cache-Control": "no-store" };
  try {
    const snapshot = JSON.parse(await readFile(path.join(directory, "latest.json"), "utf8"));
    return NextResponse.json(snapshot, { headers });
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") {
      return NextResponse.json({ currency: "USD", series: [] }, { headers });
    }
    return NextResponse.json({ error: "Collection storage unavailable" }, { status: 503, headers });
  }
}
