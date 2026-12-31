import { NextRequest, NextResponse } from "next/server";
import { plannerFetch } from "@/lib/planner";

const POST_ROUTES = new Set(["plan", "downloads"]);

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const search = request.nextUrl.search;
  try {
    const data = await plannerFetch(`/${path.join("/")}${search}`);
    return NextResponse.json(data);
  } catch (error) {
    const err = error as Error & { status?: number; detail?: unknown };
    return NextResponse.json({ message: err.message, detail: err.detail }, { status: err.status || 502 });
  }
}

export async function POST(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const route = (await context.params).path.join("/");
  if (!POST_ROUTES.has(route)) {
    return NextResponse.json({ message: "Unknown planner request." }, { status: 404 });
  }
  try {
    const body = await request.json();
    const data = await plannerFetch(`/${route}`, { method: "POST", body: JSON.stringify(body) });
    return NextResponse.json(data);
  } catch (error) {
    const err = error as Error & { status?: number; detail?: unknown };
    return NextResponse.json({ message: err.message, detail: err.detail }, { status: err.status || 502 });
  }
}
